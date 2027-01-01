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

    def test_only_standalone_apk_files_are_accepted(self):
        for suffix in (".aab", ".aab.zip"):
            with self.subTest(suffix=suffix), self.assertRaisesRegex(ValueError, "standalone .apk"):
                apk.archive(self.file.with_suffix(suffix))
        for bundle_entry in ("BundleConfig.pb", "base/manifest/AndroidManifest.xml"):
            renamed_bundle = self.file.with_name("renamed.apk")
            with zipfile.ZipFile(renamed_bundle, "w") as package:
                package.writestr(bundle_entry, b"bundle-metadata")
            with self.subTest(bundle_entry=bundle_entry), self.assertRaisesRegex(ValueError, "App Bundles"):
                apk.archive(renamed_bundle)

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
                    "    A: http://schemas.android.com/apk/res/android:icon(0x01010002)=@0x7f0100aa\n"
                    "    E: activity\n")
        resources = ("  resource 0x7f0100aa mipmap/app_icon\n"
                     "    (mdpi) (file) res/Ab.png type=PNG\n"
                     "    (anydpi-v26) (file) res/Cd.xml type=XML\n"
                     "  resource 0x7f0100bb mipmap/foreground\n"
                     "    (mdpi) (file) res/Ef.png type=PNG\n")
        adaptive = ("E: adaptive-icon\n  E: background\n  E: foreground (line=3)\n"
                    "    A: http://schemas.android.com/apk/res/android:drawable(0x01010199)=@0x7f0100bb\n")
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
        rounded = manifest.replace("E: activity", "A: http://schemas.android.com/apk/res/android:roundIcon(0x0101052c)=@0x7f0100cc\n    E: activity")
        with self.assertRaisesRegex(ValueError, "round launcher"):
            verify(xml=rounded)
        round_table = resources + "  resource 0x7f0100cc mipmap/round\n    (mdpi) (file) res/Other.png type=PNG\n"
        with self.assertRaisesRegex(ValueError, "res/Other.png"):
            verify(xml=rounded, table=round_table)

    def test_launcher_proof_checks_referenced_densities_including_background(self):
        manifest = ("E: application\n"
                    "  A: http://schemas.android.com/apk/res/android:icon(0x01010002)=@0x7f000010\n")
        badging = BADGING + "application-label:'Game'\nlaunchable-activity: name='Game' label='' icon=''\n"
        tree = ("E: adaptive-icon\n E: background\n  A: http://schemas.android.com/apk/res/android:drawable(0x01010199)=@0x7f000011\n"
                " E: foreground\n  A: http://schemas.android.com/apk/res/android:drawable(0x01010199)=@0x7f000012\n")
        report = dict(package="com.example.app", source_checked=True, densities=[], **{"pass": True})
        proof = self.file.with_suffix(".json")
        self.info["package"] = report["package"]
        resources = []
        for density, size in apk.DENSITIES.items():
            report["densities"].append(dict(density=density, expected_px=size, status="ok", adaptive_rgba_sha256={}))
        with zipfile.ZipFile(self.file, "a") as package:
            for layer, role in enumerate(("legacy", *apk.LAYERS)):
                resources.append(f"resource 0x7f00001{layer} mipmap/{role}")
                for index, row in enumerate(report["densities"]):
                    side = row["expected_px"] if layer == 0 else row["expected_px"] * 9 // 4
                    pixels = Image.new("RGBA", (side, side), (index, layer, 19, 255))
                    raw = BytesIO()
                    pixels.save(raw, format="PNG")
                    name = f"res/i{index}-{layer}.png"
                    package.writestr(name, raw.getvalue())
                    resources.append(f" ({row['density']}) (file) {name} type=PNG")
                    digest = hashlib.sha256(pixels.tobytes()).hexdigest()
                    if layer == 0:
                        row["rgba_sha256"] = digest
                    else:
                        row["adaptive_rgba_sha256"][role] = digest
                if layer == 0:
                    resources.append(" (anydpi-v26) (file) res/x.xml type=XML")
        table = "\n".join(resources)

        def check(source=report, mapping=table, xml=tree, app=manifest):
            proof.write_text(json.dumps(source), encoding="utf-16")
            with patch.object(apk, "run", side_effect=[(0, app), (0, mapping), (0, xml)]):
                apk.launcher_check(self.file, "aapt2", badging, "Game", self.info, proof)

        check()
        self.assertEqual(self.info["launcher_slots_checked"], 18)
        self.assertEqual(len(self.info["launcher_images"]), 18)
        self.assertEqual(self.info["launcher_proof_sha256"], hashlib.sha256(proof.read_bytes()).hexdigest())
        for invalid in (dict(report, source_checked=False), dict(report, package="com.other"),
                        dict(report, densities=report["densities"][:-1]), dict(report, **{"pass": False})):
            with self.assertRaisesRegex(ValueError, "preflight"):
                check(invalid)
        # All original files remain in the APK even when an ID is remapped.
        for role in (0, 1, 2):
            with self.assertRaisesRegex(ValueError, "launcher mismatch"):
                check(mapping=table.replace(f"res/i0-{role}.png", f"res/i1-{role}.png"))
        with self.assertRaisesRegex(ValueError, "density map"):
            check(mapping=table.replace("(ldpi)", "(mdpi)", 1))
        with self.assertRaisesRegex(ValueError, "density map"):
            check(mapping=table.replace(" (xxxhdpi) (file) res/i5-1.png type=PNG", ""))
        with self.assertRaisesRegex(ValueError, "background drawable"):
            check(xml=tree.replace("android:drawable", "android:other", 1))
        with self.assertRaisesRegex(ValueError, "separate roundIcon"):
            check(app=manifest + "  A: http://schemas.android.com/apk/res/android:roundIcon(0x0101052c)=@0x7f000012\n")
        check(app=manifest + "  A: http://schemas.android.com/apk/res/android:roundIcon(0x0101052c)=@0x7f000010\n")
        for fake in (manifest.replace("/android:", "/other:"), manifest.replace("01010002", "11111111")):
            with self.assertRaisesRegex(ValueError, "application icon"):
                check(app=fake)
        foreign = "  A: http://example.test/other:icon(0x01010002)=@0x7f000010\n"
        with self.assertRaises(ValueError):
            check(app=manifest.replace("  A:", foreign + "  A:").replace("android:icon(0x01010002)=@0x7f000010",
                                                                        "android:icon(0x01010002)=@0x7f000011"))
        other = "  A: http://example.test/other:drawable(0x01010199)=@0x7f000011\n"
        with self.assertRaisesRegex(ValueError, "ic_launcher_background"):
            check(xml=tree.replace("@0x7f000011", "@0x7f000012").replace("  A:", other + "  A:", 1))
        with self.assertRaisesRegex(ValueError, "background drawable"):
            check(xml=tree.replace("01010199", "01010198", 1))
        with self.assertRaisesRegex(ValueError, "ic_launcher_background"):
            check(xml=tree.replace("@0x7f000011", "@0x7f000012"))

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

    def test_logicatlas_build_binds_artifact_to_review(self):
        stamp = dict(revision="c" * 40, gameview_review="review-1", build_id="a" * 32)
        record = self.file.with_suffix(".json")
        record.write_text(json.dumps(dict(stamp, apk=str(self.file), repository=str(self.file.parent), min_sdk=24, offline=True)), encoding="utf8")
        approval = {"LA_GAMEVIEW_REVISION": stamp["revision"], "LA_GAMEVIEW_REVIEW": stamp["gameview_review"]}
        android = SIGNED.replace("CN=Publisher", "CN=Android Debug")
        badging = BADGING + "sdkVersion:'24'\n"

        def verify(*extra, env=approval, manifest=badging, signer=android):
            argv = ["apk-check.py", str(self.file), "--build-tools", "SDK", "--java", "java",
                    "--package", self.args.package, "--signing", "signed", "--size-budget", "70-100", *extra]
            with patch.dict(apk.os.environ, env, clear=True), patch.object(sys, "argv", argv), \
                    redirect_stdout(StringIO()) as out, \
                    patch.object(apk, "run", side_effect=[(0, ""), (0, manifest), (0, signer)]):
                code = apk.main()
            receipt = json.loads(out.getvalue())
            self.assertEqual(code, int(not receipt["pass"]))
            return receipt

        arg = ["--apk-build", str(record)]
        self.assertIn("--apk-build", verify()["error"])
        self.assertIn(apk.BUILD_MARKER, verify(*arg)["error"])
        self.assertTrue(verify(env={})["pass"])  # Standalone SDK usage.
        with zipfile.ZipFile(self.file, "a") as package:
            package.writestr(apk.BUILD_MARKER, json.dumps(stamp))
        bound = verify(*arg)
        self.assertTrue(bound["pass"])
        self.assertEqual(bound["logicatlas_build"], stamp)
        pins = ["--revision", stamp["revision"], "--gameview-review", stamp["gameview_review"]]
        self.assertTrue(verify(*arg, *pins, env={})["pass"])
        self.assertIn("approved", verify(*arg, env={})["error"])
        self.assertIn("conflicts", verify(*arg, "--gameview-review", "wrong")["error"])
        self.assertIn("approved", verify(*arg, env=dict(approval, LA_GAMEVIEW_REVISION="pending"))["error"])
        self.assertIn("pre-build", verify(*arg, env=dict(approval, LA_GAMEVIEW_REVIEW="new"))["error"])
        self.assertIn("minSdk", verify(*arg, manifest=BADGING)["error"])
        for bad in (SIGNED, android.replace("Debug", "Debug Secondary"), android + SIGNED.replace("#1", "#2")):
            self.assertIn("Android Debug", verify(*arg, signer=bad)["error"])
        for suffix in ("", "-sdk-23"):
            requested = badging + f"uses-permission{suffix}: name='android.permission.INTERNET'\n"
            self.assertIn("INTERNET", verify(*arg, manifest=requested)["error"])

    def test_logicatlas_rejects_ambiguous_or_stale_build(self):
        stamp = dict(revision="c" * 40, gameview_review="review-1", build_id="a" * 32)
        path = self.file.with_suffix(".json")
        record = dict(stamp, apk=str(self.file), repository=str(self.file.parent), offline=False)
        path.write_text(json.dumps(record), encoding="utf8")
        args = argparse.Namespace(apk=self.file, apk_build=path, package=self.args.package, signing="signed",
                                  revision=stamp["revision"], gameview_review=stamp["gameview_review"])
        encoded = json.dumps(stamp)
        changed = [dict(stamp, **{key: "b" * 32}) for key in stamp] + [dict(stamp, extra=True)]
        for data in [json.dumps(x) for x in changed] + [encoded[:-1] + ', "revision":"b"}', encoded + " " * 1024]:
            with zipfile.ZipFile(self.file, "w") as package:
                package.writestr(apk.BUILD_MARKER, data)
            with self.subTest(marker=data[:50]), patch.dict(apk.os.environ, {}, clear=True), self.assertRaises(ValueError):
                apk.logicatlas_build(args, {})
        with zipfile.ZipFile(self.file, "w") as package:
            package.writestr(apk.BUILD_MARKER, encoded)
            with self.assertWarns(UserWarning):
                package.writestr(apk.BUILD_MARKER, encoded)
        with patch.dict(apk.os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "repeated"):
            apk.logicatlas_build(args, {})
        with zipfile.ZipFile(self.file, "w") as package:
            package.writestr(apk.BUILD_MARKER, encoded)
        with patch.dict(apk.os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "classes.dex"):
            apk.logicatlas_build(args, {})
        for empty in ("AndroidManifest.xml", "classes.dex"):
            with zipfile.ZipFile(self.file, "w") as package:
                package.writestr(apk.BUILD_MARKER, encoded)
                for name in ("AndroidManifest.xml", "classes.dex"):
                    package.writestr(name, b"" if empty == name else b"fixture")
            with patch.dict(apk.os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "empty " + empty):
                apk.logicatlas_build(args, {})
        with zipfile.ZipFile(self.file, "w") as package:
            package.writestr(apk.BUILD_MARKER, encoded)
            package.writestr("AndroidManifest.xml", b"fixture-manifest")
            package.writestr("classes.dex", b"fixture-payload")
        incomplete = record.copy()
        incomplete.pop("repository")
        path.write_text(json.dumps(incomplete), encoding="utf8")
        with patch.dict(apk.os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "repository"):
            apk.logicatlas_build(args, {})
        path.write_text(json.dumps(dict(record, apk="other.apk")), encoding="utf8")
        with patch.dict(apk.os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "path differs"):
            apk.logicatlas_build(args, {})

    def test_logicatlas_detects_output_replacement_and_size_limit(self):
        stamp = dict(revision="c" * 40, gameview_review="review-1", build_id="a" * 32)
        record = self.file.with_suffix(".json")
        record.write_text(json.dumps(dict(stamp, apk=str(self.file), repository=str(self.file.parent),
                                          offline=False)), encoding="utf8")
        args = argparse.Namespace(apk=self.file, apk_build=record, package=self.args.package, signing="signed",
                                  revision=stamp["revision"], gameview_review=stamp["gameview_review"])
        with zipfile.ZipFile(self.file, "a") as package:
            package.writestr(apk.BUILD_MARKER, json.dumps(stamp))
        original = apk.archive

        def replace(path):
            with zipfile.ZipFile(path, "a") as package:
                package.writestr("assets/other", b"changed")
            return original(path)

        with patch.dict(apk.os.environ, {}, clear=True), patch.object(apk, "archive", side_effect=replace), \
                self.assertRaisesRegex(ValueError, "APK changed"):
            apk.check(args, {})
        stat = Path.stat

        def larger(path, *args, **kwargs):
            if path == self.file:
                return argparse.Namespace(st_size=256 * 1024 * 1024 + 1, st_mode=0o100644)
            return stat(path, *args, **kwargs)

        with patch.dict(apk.os.environ, {}, clear=True), patch.object(Path, "stat", larger), \
                self.assertRaisesRegex(ValueError, "exceeds 256 MiB"):
            apk.logicatlas_build(args, {})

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
