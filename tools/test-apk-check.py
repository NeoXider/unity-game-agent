"""Run with python tools/test-apk-check.py. No device, SDK or signing key needed."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import importlib.util
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image


spec = importlib.util.spec_from_file_location("apk_check", Path(__file__).with_name("apk-check.py"))
apk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(apk)
CERT = "ab" * 32
SIGNED = f"Signer #1 certificate DN: CN=Publisher\nSigner #1 certificate SHA-256 digest: {CERT}\n"
UNSIGNED = "DOES NOT VERIFY\nERROR: Missing META-INF/MANIFEST.MF\n"
BADGING = "package: name='com.example.app' versionCode='2'\nnative-code: 'arm64-v8a'\n"


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name) / "game build.apk"
        with zipfile.ZipFile(self.file, "w") as archive:
            archive.writestr("AndroidManifest.xml", b"fixture-manifest")
            archive.writestr("classes.dex", b"fixture-payload")
        self.info = apk.archive(self.file)
        self.args = argparse.Namespace(apk=self.file, build_tools=Path("SDK"), java="java",
                                       max_bytes=self.file.stat().st_size + 1,
                                       package="com.example.app", version_code=2,
                                       abis=["arm64-v8a"], signing="unsigned", cert_sha256=None)

    def verify(self):
        with patch.object(apk, "run", side_effect=[(0, ""), (0, BADGING), (1, UNSIGNED)]):
            apk.check(self.args, self.info)

    def test_handoff_manifest_and_boot_flags(self):
        tree = "  E: manifest (line=2)\n      E: application (line=40)\n"

        def verify(attributes="", xml=tree):
            with patch.object(apk, "run", return_value=(0, xml + attributes)):
                apk.handoff_flags(self.file, "aapt2", self.info)

        verify()
        self.assertEqual(self.info["handoff_flags"]["unity_boot"], "absent")
        verify("        A: android:debuggable(0x0101000f)=false\n        A: android:testOnly=0x0")
        for key in ("debuggable", "testOnly"):
            for value in ("true", "0xffffffff", "(type 0x12)0xffffffff", "@0x7f0100aa", ""):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    verify(f"  A: http://schemas.android.com/apk/res/android:{key}(0x0101000f)={value}")
        with self.assertRaisesRegex(ValueError, "manifest"):
            verify(xml="E: manifest")
        with zipfile.ZipFile(self.file, "a") as package:
            package.writestr("assets/bin/Data/boot.config", "wait-for-native-debugger=0\nprofiler-enable=1\n")
        with self.assertRaisesRegex(ValueError, "profiler-enable"):
            verify()

    def test_handoff_is_explicit_and_independent_of_signing(self):
        android = SIGNED.replace("CN=Publisher", "CN=Android Debug")
        self.assertTrue(self.candidate(12, signer=(0, android))["pass"])
        with zipfile.ZipFile(self.file, "a") as package:
            package.writestr("assets/bin/Data/boot.config", "wait-for-native-debugger=0\n")
        tree = "E: manifest\n  E: application\n    A: android:debuggable(0x0101000f)="
        for value in ("true", "false"):
            argv = ["apk-check.py", str(self.file), "--build-tools", "SDK", "--java", "java",
                    "--signing", "signed", "--handoff"]
            with patch.object(sys, "argv", argv), redirect_stdout(StringIO()) as out, \
                    patch.object(apk, "run", side_effect=[(0, ""), (0, BADGING), (0, android), (0, tree + value)]):
                code = apk.main()
            receipt = json.loads(out.getvalue())
            self.assertTrue(receipt["android_debug_dn"])
            self.assertEqual(receipt["pass"], value == "false")
            self.assertEqual(code, int(value == "true"))
            if not code:
                self.assertEqual(receipt["handoff_flags"]["unity_boot"], "checked")

    def test_exact_limit_is_rejected(self):
        self.verify()
        self.args.max_bytes -= 1
        with self.assertRaisesRegex(ValueError, "strictly below"):
            self.verify()

    def test_launcher_resolves_renamed_resources_and_checks_the_actual_layers(self):
        manifest = ("  E: application (line=1)\n"
                    "    A: http://schemas.android.com/apk/res/android:icon(0x10)=@0x7f0100aa\n"
                    "    E: activity\n")
        resources = ("  resource 0x7f0100aa mipmap/app_icon\n"
                     "    (mdpi) (file) res/Ab.png type=PNG\n"
                     "    (anydpi-v26) (file) res/Cd.xml type=XML\n"
                     "  resource 0x7f0100bb mipmap/foreground\n"
                     "    (mdpi) (file) res/Ef.png type=PNG\n")
        adaptive = ("E: adaptive-icon\n  E: background\n  E: foreground (line=3)\n"
                    "    A: http://schemas.android.com/apk/res/android:drawable(0x11)=@0x7f0100bb\n")
        badging = ("application-label:'Game Name'\n"
                   "launchable-activity: name='Activity'  label='' icon=''\n")
        artwork = Image.new("RGBA", (48, 48), "navy")
        digest = hashlib.sha256(artwork.tobytes()).hexdigest()
        with zipfile.ZipFile(self.file, "a") as package:
            for name, compression in [("res/Ab.png", 1), ("res/Ef.png", 9)]:
                data = BytesIO()
                artwork.save(data, format="PNG", compress_level=compression)
                package.writestr(name, data.getvalue())

        def verify(label="Game Name", table=resources, layer=adaptive, xml=manifest, app=badging):
            with patch.object(apk, "run", side_effect=[(0, xml), (0, table), (0, layer)]):
                apk.launcher_check(self.file, "aapt2", app, label, self.info)

        verify()
        self.assertEqual(self.info["launcher_label"], "Game Name")
        self.assertEqual([x["rgba_sha256"] for x in self.info["launcher_images"]], [digest, digest])
        with patch.object(apk, "UNITY_DEFAULT_ICONS", {digest}):
            with self.assertRaisesRegex(ValueError, "default Unity"):
                verify()
        with self.assertRaisesRegex(ValueError, "expected launcher label"):
            verify("New Name")
        with self.assertRaisesRegex(ValueError, "unverified launcher raster"):
            verify(table=resources.replace("res/Ef.png", "res/Missing.png"))
        with self.assertRaisesRegex(ValueError, "adaptive icon"):
            verify(layer=adaptive.replace("foreground", "another"))
        with self.assertRaisesRegex(ValueError, "one Unity launchable activity"):
            verify(app=badging + "launchable-activity: name='Other' label='Stale' icon='a'\n")
        with self.assertRaisesRegex(ValueError, "density alias"):
            verify(table=resources.replace("(mdpi)", "(hdpi) @0x7f0100cc\n    (mdpi)", 1))
        rounded = manifest.replace("E: activity", "A: android:roundIcon(0x12)=@0x7f0100cc\n    E: activity")
        with self.assertRaisesRegex(ValueError, "round launcher"):
            verify(xml=rounded)
        round_table = resources + "  resource 0x7f0100cc mipmap/round\n    (mdpi) (file) res/Other.png type=PNG\n"
        with self.assertRaisesRegex(ValueError, "res/Other.png"):
            verify(xml=rounded, table=round_table)

    def candidate(self, size, *extra, signer=(0, SIGNED)):
        # Exercise the CLI and signing policy without writing 100 MB fixture files.
        argv = ["apk-check.py", str(self.file), "--build-tools", "SDK", "--java", "java",
                "--signing", "signed", "--size-budget", "70-100", *extra]
        with patch.object(sys, "argv", argv), redirect_stdout(StringIO()) as out, \
                patch.object(apk, "archive", return_value=dict(self.info, bytes=size)), \
                patch.object(apk, "run", side_effect=[(0, ""), (0, BADGING), signer]):
            code = apk.main()
        receipt = json.loads(out.getvalue())
        self.assertEqual(code, 0 if receipt["pass"] else 1)
        self.assertEqual(receipt["bytes"], size)
        return receipt

    def test_signed_budget_inclusive_limits(self):
        normal = self.candidate(70_000_000)
        self.assertTrue(normal["pass"])
        self.assertFalse(normal["size_exception_required"])
        reason = "Offline voice tracks required for all supported languages"
        for size in (70_000_001, 100_000_000, 100_000_001):
            with self.subTest(size=size):
                result = self.candidate(size, "--size-exception", reason)
                self.assertEqual(result["pass"], size <= 100_000_000)
                self.assertTrue(result["size_exception_required"])
                self.assertEqual(result["size_exception"], reason)
                self.assertEqual(result["signers_sha256"], [CERT])

    def test_budget_requires_reason_and_valid_signature(self):
        for extra in ([], ["--size-exception", "   "]):
            with self.subTest(extra=extra):
                result = self.candidate(70_000_001, *extra)
                self.assertFalse(result["pass"])
                self.assertTrue(result["size_exception_required"])
                self.assertIn("--size-exception", result["error"])
        result = self.candidate(80_000_000, "--size-exception", "Offline voices", signer=(1, UNSIGNED))
        self.assertFalse(result["pass"])
        self.assertIn("no verified signer", result["error"])

    def test_return_all_launcher_and_budget_failures_on_same_candidate(self):
        result = self.candidate(110_000_000, "--launcher-label", "Game")
        self.assertIn("launcher label", result["error"])
        self.assertIn("absolute limit", result["error"])
        self.assertTrue(result["size_exception_required"])

    def test_invalid_budget_options(self):
        for mode, extra in [("unsigned", ["--size-budget", "70-100"]),
                            ("signed", ["--size-budget", "70-101"]),
                            ("signed", ["--size-exception", "No budget"]),
                            ("signed", ["--size-budget", "70-100", "--max-bytes", "90000000"])]:
            argv = ["apk-check.py", str(self.file), "--build-tools", "SDK", "--signing", mode, *extra]
            with self.subTest(extra=extra), patch.object(sys, "argv", argv), redirect_stderr(StringIO()):
                with self.assertRaises(SystemExit) as exit_status:
                    apk.main()
                self.assertEqual(exit_status.exception.code, 2)

    def test_unsigned_artifact_cannot_pass_budget_in_direct_check(self):
        self.args.max_bytes = None
        self.args.size_budget = "70-100"
        with self.assertRaisesRegex(ValueError, "signed"):
            self.verify()

    def test_stale_or_wrong_build(self):
        for key, wrong in (("version_code", 1), ("package", "other"), ("abis", ["x86"])):
            with self.subTest(key=key), patch.object(self.args, key, wrong):
                with self.assertRaisesRegex(ValueError, key):
                    self.verify()

    def test_corruption(self):
        self.file.write_bytes(self.file.read_bytes().replace(b"fixture-payload", b"fixture-changed"))
        with self.assertRaisesRegex(ValueError, "CRC"):
            apk.archive(self.file)

    def test_signing_requires_positive_evidence(self):
        for code, output in [(1, "Java failed"), (0, SIGNED), (1, "DOES NOT VERIFY")]:
            with self.subTest(output=output), self.assertRaises(ValueError):
                apk.signing(self.info, code, output, "unsigned", None)
        for key in ("signing_block", "jar_signature"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                apk.signing({**self.info, key: True}, 1, UNSIGNED, "unsigned", None)

    def test_report_debug_certificate_even_when_signed_is_allowed(self):
        apk.signing(self.info, 0, SIGNED.replace("Publisher", "Android Debug"), "signed", None)
        self.assertTrue(self.info["android_debug_dn"])
        apk.signing(self.info, 0, SIGNED, "signed", None)
        self.assertFalse(self.info["android_debug_dn"])

    def test_release_identity(self):
        apk.signing(self.info, 0, SIGNED, "release", CERT)
        self.assertEqual(self.info["signers_sha256"], [CERT])
        for code, data in [(0, SIGNED.replace("Publisher", "Android Debug")),
                           (0, SIGNED.replace(CERT, "cd" * 32)), (1, SIGNED), (0, "")]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                apk.signing(self.info, code, data, "release", CERT)


if __name__ == "__main__":
    unittest.main()
