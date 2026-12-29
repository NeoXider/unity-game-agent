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


def archive(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    with zipfile.ZipFile(path) as apk:
        names = apk.namelist()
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
        return dict(bytes=path.stat().st_size, sha256=digest.hexdigest(), entries=len(names),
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


def resource_files(resources):
    files = {}
    current = None
    for line in resources.splitlines():
        match = re.match(r"\s*resource (0x[\da-fA-F]+) ", line)
        if match:
            current = files.setdefault(match[1].lower(), set())
        elif current is not None and line.lstrip().startswith("("):
            item = re.search(r"\(file\) (res/\S+) type=", line)
            # Keep unresolved aliases visible even when another density has
            # a valid raster. The selected resource must be fully auditable.
            current.add(item[1] if item else None)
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


def launcher_check(apk_path, aapt2, badging, expected, info):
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
    app = re.search(r"^\s*E: application\b[^\n]*\n((?:[ \t]+A: [^\n]*\n)+)", manifest, re.M)
    icon = re.search(r":icon\([^)]*\)=@(0x[\da-fA-F]+)", app[1]) if app else None
    if not icon:
        raise ValueError("missing launcher icon in manifest")
    _, resources = run([aapt2, "dump", "resources", apk_path])
    files = resource_files(resources)
    entries = files.get(icon[1].lower(), set()).copy()
    if not entries or None in entries:
        raise ValueError("unverified launcher resource or density alias")
    if not any(path.endswith(".xml") for path in entries) or not any(
            not path.endswith(".xml") for path in entries):
        raise ValueError("require both legacy and adaptive launcher icons")
    if ":roundIcon(" in app[1]:
        rounded = re.search(r":roundIcon\([^)]*\)=@(0x[\da-fA-F]+)", app[1])
        variants = files.get(rounded[1].lower()) if rounded else None
        if not variants or None in variants:
            raise ValueError("unverified round launcher icon")
        entries.update(variants)
    legacy = {name for name in entries if not name.endswith(".xml")}
    layers = set()
    for path in sorted(entries - legacy):
        _, tree = run([aapt2, "dump", "xmltree", apk_path, "--file", path])
        foreground = re.search(r"E: foreground\b[^\n]*\n\s*A: [^\n]*:drawable\([^)]*\)=@(0x[\da-fA-F]+)", tree)
        if ("E: adaptive-icon" not in tree or "E: background" not in tree or not foreground
                or not files.get(foreground[1].lower()) or None in files[foreground[1].lower()]):
            raise ValueError(f"unverified adaptive icon: {path}")
        layers.update(files[foreground[1].lower()])
    with zipfile.ZipFile(apk_path) as package:
        images = [launcher_pixels(package, name) for name in sorted(legacy | layers)]
    info["launcher_images"] = images
    issues = []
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


def check(args, info):
    info.update(archive(args.apk))
    if args.max_bytes is not None and info["bytes"] >= args.max_bytes:
        raise ValueError(f"APK must be strictly below {args.max_bytes} bytes")
    suffix = ".exe" if os.name == "nt" else ""
    tools = args.build_tools
    run([tools / ("zipalign" + suffix), "-c", "-P", "16", "4", args.apk])
    _, text = run([tools / ("aapt" + suffix), "dump", "badging", args.apk])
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
    issues = []
    if getattr(args, "handoff", False):
        try:
            handoff_flags(args.apk, tools / ("aapt2" + suffix), info)
        except ValueError as exc:
            issues.append(str(exc))
    if getattr(args, "launcher_label", None) is not None:
        try:
            launcher_check(args.apk, tools / ("aapt2" + suffix), text, args.launcher_label, info)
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
    parser.add_argument("--package")
    parser.add_argument("--launcher-label", help="verify display name and packaged Unity launcher icons (Pillow)")
    parser.add_argument("--version-code", type=int)
    parser.add_argument("--abis", nargs="+", help="exact ABI set")
    args = parser.parse_args()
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
