"""Attribute signed APK bytes to libraries and Unity containers. No build, extraction or installation."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import zipfile
import zlib


DIR = Path(__file__).parent
apk = runpy.run_path(str(DIR / "apk-check.py"))
read = runpy.run_path(str(DIR / "parallel-production.py"))["read"]
GUID = re.compile(r"assets/bin/Data/([0-9a-f]{32})(?:\.resS|\.resource)?")
LIB = re.compile(r"lib/([^/]+)/[^/]+\.so")
TEXTURE_SCAN_BYTES = 128 * 1024**2
TEXTURE_CONTAINER_BYTES = 32 * 1024**2


def git(repo, *args, no_match=False):
    cmd = ["git", "-C", str(repo), *args]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
    if proc.returncode and not (no_match and proc.returncode == 1 and not proc.stderr):
        raise ValueError(f"cannot read committed Unity sources with git {args[0]}")
    return proc.stdout


def source_map(repo, revision, package, selected):
    """Use the exact commit even when the checkout has different local edits."""
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("expected full source SHA")
    if git(repo, "cat-file", "-t", revision).strip() != b"commit":
        raise ValueError("expected the Unity source commit, not a tree or tag")
    if git(repo, "rev-parse", "--show-prefix").strip():
        raise ValueError("provide the Unity repository root")
    settings = git(repo, "show", revision + ":ProjectSettings/ProjectSettings.asset").decode("utf-8-sig")
    ids = re.findall(r"^  applicationIdentifier:\r?\n((?:    [^\n]*\n)+)", settings, re.M)
    if len(ids) != 1 or re.findall(r"^    Android: ([\w.]+)\r?$", ids[0], re.M) != [package]:
        raise ValueError("Android package in Unity settings differs from APK receipt")
    result = {}
    if not selected:
        return result
    pattern = "^guid: (" + "|".join(sorted(selected)) + ")[[:space:]]*$"
    raw = git(repo, "grep", "-I", "-z", "-E", "-e", pattern, revision, "--", "Assets/*.meta", no_match=True)
    for line in raw.splitlines():
        path, sep, match = line.partition(b"\x00")
        prefix = (revision + ":Assets/").encode("ascii")
        if not sep or not path.startswith(prefix) or not path.endswith(b".meta"):
            raise ValueError("unrecognized metadata listing")
        guid = match.decode("ascii").split()[1]
        if guid in result or guid not in selected:
            raise ValueError(f"ambiguous asset GUID {guid}")
        result[guid] = path.decode("utf-8")[41:-5]
    # A .meta file can describe an empty directory, an Editor asset or a
    # file missing from the commit. Resolve only actual file entries.
    mapped = {}
    if result:
        regular = set()
        paths = list(result.values())
        for i in range(0, len(paths), 20):
            listing = git(repo, "--literal-pathspecs", "ls-tree", "-z", revision, "--", *paths[i:i+20])
            for line in listing.split(b"\0"):
                if line:
                    info, path = line.split(b"\t", 1)
                    if info.split()[:2] in ([b"100644", b"blob"], [b"100755", b"blob"]):
                        regular.add(path.decode("utf-8"))
        for guid, source in result.items():
            if source not in regular:
                mapped[guid] = (None, "missing-or-non-file")
            elif "editor" in source.casefold().split("/")[:-1]:
                mapped[guid] = (None, "editor-only")
            else:
                mapped[guid] = (source, "guid-match")
    return mapped


def unity_texture_reader():
    try:
        import UnityPy
        from UnityPy.enums import TextureFormat
    except ImportError as error:
        raise ValueError("--textures needs the optional UnityPy reader") from error

    def read_metadata(raw):
        environment = UnityPy.load(raw)
        textures = []
        for obj in environment.objects:
            if obj.type.name != "Texture2D":
                continue
            image = obj.read()
            code = int(image.m_TextureFormat)
            try:
                format_name = TextureFormat(code).name
            except ValueError:
                format_name = str(code)
            textures.append(dict(name=image.m_Name, format=format_name, width=image.m_Width,
                                 height=image.m_Height, payload_bytes=image.m_CompleteImageSize))
        return textures

    return read_metadata


def texture_layout(bundle, guids, read_metadata):
    results = {}
    entries = {item.filename: item for item in bundle.infolist()}
    remaining = TEXTURE_SCAN_BYTES
    for guid in guids:
        entry = entries.get("assets/bin/Data/" + guid)
        if entry is None:
            results[guid] = dict(status="no-object-container")
        elif entry.file_size > min(remaining, TEXTURE_CONTAINER_BYTES):
            results[guid] = dict(status="read-budget-exceeded")
        else:
            remaining -= entry.file_size
            payload = bundle.read(entry)
            try:
                textures = read_metadata(payload)
            except Exception:
                # UnityPy cannot decode every Unity version and object layout.
                results[guid] = dict(status="unsupported-object-container")
            else:
                results[guid] = dict(status="read", textures=textures)
    return results


def inventory(path, receipt, repo, revision, limit, *, texture_reader=None):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("expected 1 to 100 containers")
    receipt = read(receipt)
    if receipt.get("pass") is not True or receipt.get("signing") not in {"signed", "release"}:
        raise ValueError("use a passing signed apk-check receipt")
    if "revision" in receipt and receipt["revision"] != revision:
        raise ValueError("APK receipt specifies a different source revision")
    package = receipt["package"]
    if not re.fullmatch(r"[a-zA-Z]\w*(?:\.\w+)+", package, re.ASCII):
        raise ValueError("invalid package")
    before = path.stat()
    actual = apk["archive"](path)
    if (actual["sha256"] != receipt["sha256"] or actual["bytes"] != receipt["bytes"]
            or not (actual["signing_block"] or actual["jar_signature"])):
        raise ValueError("APK does not match its signed receipt")
    selected, categories, native = defaultdict(Counter), Counter(), set()
    with zipfile.ZipFile(path) as bundle:
        for entry in bundle.infolist():
            name, size = entry.filename, entry.compress_size
            if match := LIB.fullmatch(name):
                native.add(match[1])
                key = "native/" + match[1]
            elif match := GUID.fullmatch(name):
                selected[match[1]]["packed"] += size
                selected[match[1]]["raw"] += entry.file_size
                selected[match[1]]["entries"] += 1
                key = "unity/guid"
            elif name.startswith("assets/bin/Data/"):
                key = "unity/other"
            elif name.startswith("assets/"):
                key = "assets/other"
            elif re.fullmatch(r"classes\d*\.dex", name):
                key = "dex"
            else:
                key = "resources/other"
            categories[key] += size
        biggest = sorted(selected, key=lambda k: (-selected[k]["packed"], k))[:limit]
        layouts = texture_layout(bundle, biggest, texture_reader) if texture_reader is not None else {}
    after = path.stat()
    if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns):
        raise ValueError("APK changed while reading")
    abis = receipt["abis"]
    if (not isinstance(abis, list) or not abis
            or not all(isinstance(a, str) and a in {"arm64-v8a", "armeabi-v7a", "x86", "x86_64", "riscv64"}
                       for a in abis) or sorted(native) != sorted(abis)):
        raise ValueError("actual ABI inventory differs from receipt")
    overhead = actual["bytes"] - sum(categories.values())
    if overhead < 0:
        raise ValueError("inconsistent compressed byte totals")
    categories["zip_and_signing"] = overhead
    mapping = source_map(repo, revision, package, set(biggest))
    goal, ceiling = apk["SIZE_BUDGETS"]["70-100"]
    report = dict(revision=revision, package=package, abis=sorted(native),
                  bytes=actual["bytes"], sha256=actual["sha256"],
                  above_target_bytes=max(0, actual["bytes"] - goal),
                  above_ceiling=actual["bytes"] > ceiling,
                  compressed_bytes=dict(sorted(categories.items())),
                  source_binding="declared-in-receipt" if "revision" in receipt else "inferred-from-supplied-commit",
                  top_containers=[])
    for guid in biggest:
        asset, status = mapping.get(guid, (None, "unknown-guid"))
        container = dict(guid=guid, asset=asset, mapping=status, **selected[guid])
        if guid in layouts:
            container["texture_layout"] = layouts[guid]
        report["top_containers"].append(container)
    return report, selected


def compare(current, previous):
    if current["package"] != previous["package"] or current["abis"] != previous["abis"]:
        raise ValueError("compare only the same package and identical ABI sets")
    delta = current["bytes"] - previous["bytes"]
    old, new = previous["compressed_bytes"], current["compressed_bytes"]
    return dict(previous_sha256=previous["sha256"], previous_revision=previous["revision"],
                previous_bytes=previous["bytes"], delta_bytes=delta,
                delta_percent=round(100 * delta / previous["bytes"], 3),
                by_group={k: new.get(k, 0) - old.get(k, 0) for k in sorted(set(new) | set(old))})


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--top", type=int, default=12)
    parser.add_argument("--textures", action="store_true", help="inspect Texture2D metadata with optional UnityPy")
    parser.add_argument("--baseline", nargs=3, metavar=("APK", "RECEIPT", "REVISION"))
    args = parser.parse_args(argv)
    try:
        reader = unity_texture_reader() if args.textures else None
        report, current = inventory(args.apk, args.receipt, args.repo, args.revision, args.top,
                                    texture_reader=reader)
        if args.baseline:
            binary, receipt, source = args.baseline
            previous, old = inventory(Path(binary), Path(receipt), args.repo, source, args.top)
            if previous["sha256"] == report["sha256"] and previous["revision"] != report["revision"]:
                raise ValueError("one file cannot establish a comparison across revisions")
            comparison = compare(report, previous)
            comparison["previous_source_binding"] = previous["source_binding"]
            for item in report["top_containers"]:
                prior = old.get(item["guid"])
                item["delta_bytes"] = item["packed"] - prior["packed"] if prior else None
            report["comparison"] = comparison
        print(json.dumps(report, indent=2))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, zipfile.BadZipFile,
            zlib.error, RuntimeError, subprocess.TimeoutExpired) as error:
        print(f"Invalid footprint evidence: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
