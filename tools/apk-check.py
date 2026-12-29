"""Read-only acceptance checks for a standalone Unity Android APK. Python 3.9+."""
import argparse
import hashlib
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
    if getattr(args, "size_budget", None):
        if info["signing"] not in ("signed", "release"):
            raise ValueError("the size budget requires a verified signed APK")
        normal, ceiling = SIZE_BUDGETS[args.size_budget]
        required = info["bytes"] > normal
        reason = (getattr(args, "size_exception", None) or "").strip() if required else ""
        info.update(size_budget_bytes=normal, exception_max_bytes=ceiling,
                    size_exception_required=required, size_exception=reason or None)
        if info["bytes"] > ceiling:
            raise ValueError(f"signed APK exceeds the absolute limit of {ceiling} bytes")
        if required and not reason:
            raise ValueError(f"signed APK exceeds {normal} bytes, document the reason with --size-exception")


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
    parser.add_argument("--package")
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
