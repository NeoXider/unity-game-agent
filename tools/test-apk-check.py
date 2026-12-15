"""Run with python tools/test-apk-check.py. No device, SDK or signing key needed."""
import argparse
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile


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

    def test_exact_limit_is_rejected(self):
        self.verify()
        self.args.max_bytes -= 1
        with self.assertRaisesRegex(ValueError, "strictly below"):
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
