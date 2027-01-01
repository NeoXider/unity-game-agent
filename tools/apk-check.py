"""Read-only acceptance checks for a standalone Unity Android APK. Python 3.9+."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile
import zlib


SIZE_BUDGETS = {"70-100": (70_000_000, 100_000_000)}

# Decoded RGBA fingerprints of the stock icons in Unity 6 Android builds.
# Gradle can rename and recompress the same artwork.
UNITY_DEFAULT_ICONS = {
    "4d3745ed35f29c322713eaa52f5cac3e675c2e4cb3b7401015e7e8496eaed5e5",
    "f8d296f022c8f41c47145c94f82e1daf3dd17ed5c84f291de520086ffeea8d79",
}


def run(args, expect_success=True):
    result = subprocess.run([str(x) for x in args], capture_output=True,
                            encoding="utf-8", errors="replace", timeout=120)
    output = result.stdout + "\n" + result.stderr
    if expect_success and result.returncode:
        raise ValueError(f"{Path(args[0]).name} failed ({result.returncode}): {output[-500:]}")
    return result.returncode, output


def digest_file(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
        digest.update(chunk)
    return digest.hexdigest()


def archive(path):
    if path.suffix.lower() != ".apk":
        raise ValueError("expected a standalone .apk file")
    with path.open("rb") as stream:
        digest = digest_file(stream)
    with zipfile.ZipFile(path) as apk:
        names = apk.namelist()
        if "BundleConfig.pb" in names or "base/manifest/AndroidManifest.xml" in names:
            raise ValueError("Android App Bundles are not standalone APKs")
        if len(set(names)) != len(names):
            raise ValueError("duplicate APK entries")
        if "AndroidManifest.xml" not in names:
            raise ValueError("missing AndroidManifest.xml")
        bad = apk.testzip()
        if bad:
            raise ValueError(f"CRC failure in {bad}")
        # A failed apksigner invocation alone cannot establish absence of signing data.
        with path.open("rb") as stream:
            stream.seek(max(0, apk.start_dir - 16))
            signing_block = stream.read(16) == b"APK Sig Block 42"
        jar_signature = any(re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC)", n, re.I)
                            for n in names)
        return dict(bytes=path.stat().st_size, sha256=digest, entries=len(names),
                    signing_block=signing_block, jar_signature=jar_signature)


def signing(info, code, output, expected, fingerprint):
    signers = re.findall(r"^Signer #\d+ certificate SHA-256 digest:\s*([0-9a-fA-F]{64})\s*$",
                         output, re.M)
    info["signers_sha256"] = [s.lower() for s in signers]
    info["android_debug_dn"] = bool(re.search(r"certificate DN:.*CN\s*=\s*Android Debug\b", output, re.I))
    if expected == "unsigned":
        absent = (code == 1 and "DOES NOT VERIFY" in output and
                  "Missing META-INF/MANIFEST.MF" in output and not signers and
                  not info["signing_block"] and not info["jar_signature"])
        if not absent:
            raise ValueError("unsigned output not confirmed by apksigner and archive inspection")
    else:
        if code or not signers:
            raise ValueError("no verified signer: " + output[-350:])
        if expected == "release":
            if info["signers_sha256"] != [fingerprint]:
                raise ValueError("release signer does not match the expected public fingerprint")
            if info["android_debug_dn"]:
                raise ValueError("Android Debug signer on a release candidate")
    info["signing"] = expected


DENSITIES = {"ldpi": 36, "mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
LAYERS = ("ic_launcher_background", "ic_launcher_foreground")


def resource_table(resources):
    files = {}
    current = None
    for line in resources.splitlines():
        match = re.match(r"\s*resource (0x[\da-fA-F]+) ", line)
        if match:
            current = files.setdefault(match[1].lower(), [])
        elif current is not None and line.lstrip().startswith("("):
            item = re.search(r"\(file\) (res/\S+) type=", line)
            # Keep unresolved aliases visible even when another density has
            # a valid raster. The selected resource must be fully auditable.
            variant = line.lstrip().partition(")")[0][1:]
            current.append((variant, item[1] if item else None))
    return files


def launcher_pixels(package, name):
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError("launcher inspection requires Pillow") from exc

    if not name.lower().endswith((".png", ".webp")):
        raise ValueError(f"unverified launcher raster: {name}")
    try:
        entry = package.getinfo(name)
    except KeyError as exc:
        raise ValueError(f"unverified launcher raster: {name}") from exc
    if entry.file_size > 16 * 1024 * 1024:
        raise ValueError("launcher image too large to inspect")
    try:
        with Image.open(io.BytesIO(package.read(name)), formats=["PNG", "WEBP"]) as image:
            if image.width != image.height or not 1 <= image.width <= 4096 or getattr(image, "is_animated", False):
                raise ValueError(f"expected a square, static launcher image: {name}")
            pixels = image.convert("RGBA")
            if not pixels.getchannel("A").getbbox():
                raise ValueError(f"empty launcher image: {name}")
            digest = hashlib.sha256(pixels.tobytes()).hexdigest()
            return {"path": name, "width": image.width, "rgba_sha256": digest,
                    "stock_unity": digest in UNITY_DEFAULT_ICONS}
    except Image.DecompressionBombError as exc:
        raise ValueError(f"invalid launcher image: {name}") from exc


# Public android.R.attr identifiers from the Android SDK.
ANDROID_ATTRIBUTES = {"icon": "01010002", "roundIcon": "0101052c", "drawable": "01010199"}


def android_reference(tree, element, key, *, optional=False):
    """Find the requested Android attribute only in this element's own AAPT2 records."""
    nodes = re.findall(rf"(?m)^[ \t]*E: {element}\b[^\n]*\n((?:[ \t]+A: [^\n]*(?:\n|$))*)", tree)
    if len(nodes) != 1:
        raise ValueError(f"unverified {element} element")
    attrs = re.findall(rf"(?m)^[ \t]*A: http://schemas\.android\.com/apk/res/android:{key}\b([^\n]*)", nodes[0])
    if not attrs and optional:
        return None
    match = (re.fullmatch(rf"\(0x{ANDROID_ATTRIBUTES[key]}\)=@(0x[\da-fA-F]+)\s*", attrs[0])
             if len(attrs) == 1 else None)
    if not match:
        raise ValueError(f"unverified Android {element} {key} reference")
    return match[1].lower()


def launcher_slots(proof, package, table, icon_id, trees):
    """Resolve the six assigned legacy icons and both adaptive layers at each density."""
    if proof.stat().st_size > 1024 * 1024:
        raise ValueError("oversized launcher preflight")
    raw = proof.read_bytes()
    report = json.loads(raw, object_pairs_hook=unique_fields)
    if (not isinstance(report, dict) or report.get("pass") is not True or report.get("source_checked") is not True
            or not package or report.get("package") != package or not isinstance(report.get("densities"), list)):
        raise ValueError("need a passing source-checked launcher preflight for this package")
    expected = {}
    for row in report["densities"]:
        density = row.get("density") if isinstance(row, dict) else None
        if (not isinstance(density, str) or density not in DENSITIES or density in expected
                or row.get("status") != "ok" or row.get("expected_px") != DENSITIES[density]
                or not isinstance(row.get("adaptive_rgba_sha256"), dict)
                or set(row["adaptive_rgba_sha256"]) != set(LAYERS)):
            raise ValueError("invalid or repeated launcher preflight density")
        expected[density] = {"legacy": row.get("rgba_sha256"), **row["adaptive_rgba_sha256"]}
    if set(expected) != set(DENSITIES):
        raise ValueError("incomplete launcher preflight")

    def variants(resource_id, qualifiers):
        rows = table.get(resource_id, [])
        if (len(rows) != len(qualifiers) or {d for d, _ in rows} != qualifiers
                or any(not path for _, path in rows)):
            raise ValueError("incomplete, duplicate or ambiguous launcher density map")
        return dict(rows)

    legacy = variants(icon_id, set(DENSITIES) | {"anydpi-v26"})
    xml = legacy.pop("anydpi-v26")
    tree = trees.get(xml, "")
    resources = {"legacy": legacy}
    for role, tag in zip(LAYERS, ("background", "foreground")):
        ref = android_reference(tree, tag, "drawable")
        resources[role] = variants(ref, set(DENSITIES))
    slots = []
    for density, px in DENSITIES.items():
        for role, paths in resources.items():
            size = px if role == "legacy" else px * 9 // 4
            slots.append((density, role, size, paths[density], expected[density][role]))
    return hashlib.sha256(raw).hexdigest(), slots


def launcher_check(apk_path, aapt2, badging, expected, info, proof=None):
    """Trace the Unity app's actual launcher resources through packaged resource IDs."""
    label = re.search(r"^application-label:'(.*)'$", badging, re.M)
    activities = re.findall(r"^launchable-activity: (.*)$", badging, re.M)
    if not label or len(activities) != 1:
        raise ValueError("require one Unity launchable activity and a launcher label")
    activity = re.search(r"label='(.*?)'\s+icon='([^']*)'", activities[0])
    if not activity or activity[2]:
        raise ValueError("cannot verify launcher label or activity icon override")
    actual = activity[1] or label[1]
    info["launcher_label"] = actual
    _, manifest = run([aapt2, "dump", "xmltree", apk_path, "--file", "AndroidManifest.xml"])
    icon = android_reference(manifest, "application", "icon")
    rounded = android_reference(manifest, "application", "roundIcon", optional=True)
    if proof is not None and rounded and rounded != icon:
        raise ValueError("separate roundIcon needs its own source comparison")
    _, resources = run([aapt2, "dump", "resources", apk_path])
    table = resource_table(resources)
    files = {key: {name for _, name in values} for key, values in table.items()}
    entries = files.get(icon, set()).copy()
    if not entries or None in entries:
        raise ValueError("unverified launcher resource or density alias")
    if not any(path.endswith(".xml") for path in entries) or not any(
            not path.endswith(".xml") for path in entries):
        raise ValueError("require both legacy and adaptive launcher icons")
    if rounded:
        variants = files.get(rounded)
        if not variants or None in variants:
            raise ValueError("unverified round launcher icon")
        entries.update(variants)
    legacy = {name for name in entries if not name.endswith(".xml")}
    layers, trees = set(), {}
    for path in sorted(entries - legacy):
        _, tree = run([aapt2, "dump", "xmltree", apk_path, "--file", path])
        if not all(node in tree for node in ("E: adaptive-icon", "E: background", "E: foreground")):
            raise ValueError(f"unverified adaptive icon: {path}")
        foreground = android_reference(tree, "foreground", "drawable")
        if not files.get(foreground) or None in files[foreground]:
            raise ValueError(f"unverified adaptive icon: {path}")
        trees[path] = tree
        layers.update(files[foreground])
    if proof is not None:
        proof_sha, slots = launcher_slots(proof, info.get("package"), table, icon, trees)
        layers.update(slot[3] for slot in slots)
    with zipfile.ZipFile(apk_path) as package:
        images = [launcher_pixels(package, name) for name in sorted(legacy | layers)]
    info["launcher_images"] = images
    issues = []
    if proof is not None:
        by_path = {row["path"]: row for row in images}
        for density, role, size, name, sha in slots:
            item = by_path[name]
            if item["width"] != size or item["rgba_sha256"] != sha:
                issues.append(f"launcher mismatch at {density} {role}")
        if not issues:
            info["launcher_proof_sha256"] = proof_sha
            info["launcher_slots_checked"] = len(slots)
    if not expected.strip() or actual != expected:
        issues.append(f"expected launcher label {expected!r}, got {actual!r}")
    if any(item["stock_unity"] for item in images):
        issues.append("default Unity launcher artwork")
    if issues:
        raise ValueError(", ".join(issues))


def handoff_flags(apk_path, aapt2, info):
    """Check packaged switches. In-game actions still need independent runtime evidence."""
    _, tree = run([aapt2, "dump", "xmltree", apk_path, "--file", "AndroidManifest.xml"])
    if (len(re.findall(r"(?m)^\s*E: manifest\b", tree)) != 1
            or len(re.findall(r"(?m)^\s*E: application\b", tree)) != 1):
        raise ValueError("unreadable application manifest for handoff")
    checks = info["handoff_flags"] = {}
    for key in ("debuggable", "testOnly"):
        entries = [line for line in tree.splitlines()
                   if re.search(rf"^\s*A: (?:\S+:)?{key}\b", line)]
        if len(entries) > 1:
            raise ValueError(f"ambiguous android:{key}")
        if entries:
            value = entries[0].partition("=")[2].strip().lower()
            if not re.fullmatch(r"(?:false|0|(?:\(type 0x12\))?0x0+)", value):
                raise ValueError(f"android:{key} enabled or unresolved in handoff APK")
        checks[key] = False

    config = "assets/bin/Data/boot.config"
    with zipfile.ZipFile(apk_path) as package:
        if config not in package.namelist():
            checks["unity_boot"] = "absent"
            return
        if package.getinfo(config).file_size > 1024 * 1024:
            raise ValueError("oversized Unity boot.config")
        for line in package.read(config).decode("utf-8-sig").splitlines():
            key, _, value = line.partition("=")
            if key.strip().lower() in {"wait-for-native-debugger", "wait-for-managed-debugger",
                                        "player-connection-debug", "profiler-enable",
                                        "profiler-deep-profiling-support"}:
                if value.strip().lower() not in ("0", "false"):
                    raise ValueError(f"Unity {key.strip()} enabled or unresolved in handoff APK")
        checks["unity_boot"] = "checked"


BUILD_MARKER = "assets/logicatlas-build.json"


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field in build evidence")
    return fields


def logicatlas_build(args, info):
    """Check the studio_android.py stamp before transfer, without importing the server."""
    record_path = getattr(args, "apk_build", None)
    revision = getattr(args, "revision", None)
    review = getattr(args, "gameview_review", None)
    pinned = os.getenv("LA_GAMEVIEW_REVISION"), os.getenv("LA_GAMEVIEW_REVIEW")
    paired = any(value is not None for value in pinned)
    delivery = args.signing == "signed" and (getattr(args, "handoff", False) or getattr(args, "size_budget", None))
    if record_path is None and revision is None and review is None and not (paired and delivery):
        return None
    if record_path is None:
        raise ValueError("LogicAtlas delivery requires --apk-build with the pre-build record")
    if args.signing != "signed" or not args.package:
        raise ValueError("LogicAtlas QA requires --signing signed and --package")
    if paired:
        if (revision is not None and revision != pinned[0]) or (review is not None and review != pinned[1]):
            raise ValueError("explicit GameView approval conflicts with the runner")
        revision, review = pinned
    if not re.fullmatch(r"[0-9a-f]{40}", revision or "") or not (review or "").strip():
        raise ValueError("require the full approved --revision and --gameview-review before delivery")
    if record_path.stat().st_size > 65536:
        raise ValueError("oversized LogicAtlas build record")
    record = json.loads(record_path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(record, dict) or not isinstance(record.get("build_id"), str) or not re.fullmatch(
            r"[0-9a-f]{32}", record["build_id"]):
        raise ValueError("invalid LogicAtlas build ID")
    expected = dict(revision=revision, gameview_review=review, build_id=record["build_id"])
    if any(record.get(k) != v for k, v in expected.items()):
        raise ValueError("pre-build record does not match the approved GameView revision and review")
    if not isinstance(record.get("repository"), str) or not record["repository"].strip():
        raise ValueError("missing pre-build repository")
    if (getattr(args, "apk_symlink", False) or args.apk.is_symlink() or args.apk.suffix.lower() != ".apk"
            or not args.apk.is_file()):
        raise ValueError("expected the original APK file")
    if args.apk.stat().st_size > 256 * 1024 * 1024:
        raise ValueError("LogicAtlas APK exceeds 256 MiB")
    with args.apk.open("rb") as source, zipfile.ZipFile(source) as apk:
        if apk.namelist().count(BUILD_MARKER) != 1 or apk.getinfo(BUILD_MARKER).file_size > 1024:
            raise ValueError(f"missing, repeated or oversized {BUILD_MARKER}")
        if json.loads(apk.read(BUILD_MARKER), object_pairs_hook=unique_fields) != expected:
            raise ValueError("APK marker does not match the approved GameView build")
        entries = apk.infolist()
        if any(item.flag_bits & 1 or item.filename.startswith(("/", "\\"))
               or ".." in item.filename.replace("\\", "/").split("/") for item in entries):
            raise ValueError("invalid entry in LogicAtlas APK")
        names = {item.filename for item in entries if item.file_size}
        for required in ("classes.dex", "AndroidManifest.xml"):
            if required not in names:
                raise ValueError(f"missing or empty {required}")
        # Bind the stamp to these exact bytes even if the next build replaces the output path.
        source.seek(0)
        info["sha256"] = digest_file(source)
    if not isinstance(record.get("apk"), str) or Path(record["apk"]) != args.apk.resolve():
        raise ValueError("APK path differs from the pre-build record")
    if type(record.get("offline")) is not bool or (
            record.get("min_sdk") is not None and type(record["min_sdk"]) is not int):
        raise ValueError("invalid LogicAtlas offline or min_sdk setting")
    info["logicatlas_build"] = expected
    return record


def check_build_manifest(record, text):
    minimum = re.search(r"^(?:minSdkVersion|sdkVersion):'(\d+)'", text, re.M)
    if not minimum or (record.get("min_sdk") is not None and int(minimum[1]) != record["min_sdk"]):
        raise ValueError("missing or mismatched APK minSdk")
    if record["offline"] and re.search(
            r"^uses-permission(?:-sdk-\d+)?: name='android\.permission\.INTERNET'", text, re.M):
        raise ValueError("offline APK requests INTERNET")


def check(args, info):
    record = logicatlas_build(args, info)
    contents = archive(args.apk)
    if record is not None and info["sha256"] != contents["sha256"]:
        raise ValueError("APK changed after checking its LogicAtlas marker")
    info.update(contents)
    if args.max_bytes is not None and info["bytes"] >= args.max_bytes:
        raise ValueError(f"APK must be strictly below {args.max_bytes} bytes")
    suffix = ".exe" if os.name == "nt" else ""
    tools = args.build_tools
    run([tools / ("zipalign" + suffix), "-c", "-P", "16", "4", args.apk])
    _, text = run([tools / ("aapt" + suffix), "dump", "badging", args.apk])
    if record is not None:
        check_build_manifest(record, text)
    package = re.search(r"^package: name='([^']+)' versionCode='(\d+)'", text, re.M)
    if not package:
        raise ValueError("cannot read application ID and versionCode")
    info["package"], info["version_code"] = package[1], int(package[2])
    abi_line = re.search(r"^native-code:(.*)$", text, re.M)
    info["abis"] = sorted(re.findall(r"'([^']+)'", abi_line[1])) if abi_line else []
    for key in ("package", "version_code", "abis"):
        expected = getattr(args, key)
        if expected is not None and info[key] != expected:
            raise ValueError(f"expected {key}={expected}, got {info[key]}")
    java = args.java or (Path(os.environ["JAVA_HOME"]) / "bin" / ("java" + suffix)
                         if os.environ.get("JAVA_HOME") else shutil.which("java"))
    if not java:
        raise ValueError("provide --java or set JAVA_HOME to the matching JDK")
    code, output = run([java, "-jar", tools / "lib/apksigner.jar", "verify",
                        "--verbose", "--print-certs", args.apk], expect_success=False)
    signing(info, code, output, args.signing, args.cert_sha256)
    if record is not None:
        names = re.findall(r"^Signer #\d+ certificate DN: (.+)$", output, re.M)
        if len(names) != len(info["signers_sha256"]) or any(
                not re.search(r"(?:^|,\s*)CN=Android Debug(?:,|$)", dn) for dn in names):
            raise ValueError("LogicAtlas QA requires an Android Debug signature from every signer")
    issues = []
    if getattr(args, "handoff", False):
        try:
            handoff_flags(args.apk, tools / ("aapt2" + suffix), info)
        except ValueError as exc:
            issues.append(str(exc))
    if getattr(args, "launcher_label", None) is not None:
        try:
            launcher_check(args.apk, tools / ("aapt2" + suffix), text, args.launcher_label, info,
                           getattr(args, "launcher_proof", None))
        except ValueError as exc:
            issues.append(str(exc))
    if getattr(args, "size_budget", None):
        if info["signing"] not in ("signed", "release"):
            raise ValueError("the size budget requires a verified signed APK")
        normal, ceiling = SIZE_BUDGETS[args.size_budget]
        required = info["bytes"] > normal
        reason = (getattr(args, "size_exception", None) or "").strip() if required else ""
        info.update(size_budget_bytes=normal, exception_max_bytes=ceiling,
                    size_exception_required=required, size_exception=reason or None)
        if info["bytes"] > ceiling:
            issues.append(f"signed APK exceeds the absolute limit of {ceiling} bytes")
        elif required and not reason:
            issues.append(f"signed APK exceeds {normal} bytes, document the reason with --size-exception")
    if record is not None:
        with args.apk.open("rb") as source:
            if digest_file(source) != info["sha256"]:
                issues.append("APK changed during Android SDK checks")
    if issues:
        raise ValueError(", ".join(issues))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--build-tools", type=Path, required=True, help="SDK build-tools version directory")
    parser.add_argument("--java", type=Path)
    parser.add_argument("--signing", required=True, choices=["unsigned", "signed", "release"],
                        help="signed verifies integrity only; release pins one expected public certificate")
    parser.add_argument("--cert-sha256", help="expected public release certificate SHA-256, hex")
    limits = parser.add_mutually_exclusive_group()
    limits.add_argument("--max-bytes", type=int, help="exclusive limit in bytes")
    limits.add_argument("--size-budget", choices=SIZE_BUDGETS,
                        help="signed APK budget in decimal MB, normal and exception limits inclusive")
    parser.add_argument("--size-exception", help="document why this signed APK needs the larger allowance")
    parser.add_argument("--handoff", action="store_true",
                        help="reject Android debug/test flags and Unity debug boot switches before Git delivery")
    parser.add_argument("--apk-build", type=Path, help="LogicAtlas studio_android.py QA pre-build record")
    parser.add_argument("--revision", help="independently approved full Git SHA for --apk-build")
    parser.add_argument("--gameview-review", help="independent Unity review ID for --apk-build")
    parser.add_argument("--package")
    parser.add_argument("--launcher-label", help="verify display name and packaged Unity launcher icons (Pillow)")
    parser.add_argument("--launcher-proof", type=Path, help="source-checked Unity launcher preflight JSON")
    parser.add_argument("--version-code", type=int)
    parser.add_argument("--abis", nargs="+", help="exact ABI set")
    args = parser.parse_args()
    if args.launcher_proof is not None and not args.launcher_label:
        parser.error("--launcher-proof requires --launcher-label")
    args.apk_symlink = args.apk.is_symlink()
    args.apk = args.apk.resolve()
    if args.abis:
        args.abis = sorted(set(args.abis))
    if args.cert_sha256:
        args.cert_sha256 = args.cert_sha256.replace(":", "").lower()
    if args.signing == "release" and not re.fullmatch("[0-9a-f]{64}", args.cert_sha256 or ""):
        parser.error("--signing release requires --cert-sha256")
    if args.signing != "release" and args.cert_sha256:
        parser.error("use --signing release to check a certificate")
    if args.size_budget and args.signing == "unsigned":
        parser.error("--size-budget requires --signing signed or release")
    if args.size_exception is not None and not args.size_budget:
        parser.error("--size-exception requires --size-budget")
    info = {"apk": str(args.apk), "pass": False}
    try:
        check(args, info)
        info["pass"] = True
    except (OSError, ValueError, zipfile.BadZipFile, zlib.error, subprocess.TimeoutExpired, RuntimeError) as exc:
        info["error"] = str(exc)
    print(json.dumps(info, ensure_ascii=True, sort_keys=True))
    return 0 if info["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
