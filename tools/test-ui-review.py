"""Offline contract tests. Requires Pillow. Region tests also use NumPy and OpenCV."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parent


class ReviewTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.frame = self.folder / "screen A.png"
        # Synthetic geometry with an exact repeating motif for the template-match tie case.
        im = Image.new("RGB", (80, 120), "navy")
        for left in (10, 40):
            im.paste("gold", (left, 10, left + 10, 22))
        im.save(self.frame)
        self.entry = dict(state="shop", profile="phone", image=self.frame.name, revision="v2",
                          review="pass", note="Checked <price>", observed="shop", trace="tap.xml")
        self.plan = dict(revision="v2", profiles={"phone": dict(size=[80, 120], locale="en")},
                         states=[dict(id="shop", action="Top basket", destination="shop")],
                         captures=[self.entry])
        (self.folder / "tap.xml").write_text("<test/>")

    def run_tool(self, name, *args):
        return subprocess.run([sys.executable, "-X", "utf8", str(ROOT / name), *args], cwd=self.folder,
                              capture_output=True, text=True, encoding="utf-8", timeout=45)

    def verify(self, code, message):
        (self.folder / "plan.json").write_text(json.dumps(self.plan))
        result = self.run_tool("ui-review.py", "plan.json")
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertIn(message, result.stderr + result.stdout)

    def test_complete_review(self):
        self.verify(0, "1/1 complete")
        html = (self.folder / "plan.html").read_text(encoding="utf-8")
        self.assertIn("screen%20A.png", html)
        self.assertIn("&lt;price&gt;", html)

    def test_redesign_rejects_stretched_art_missing_checks_and_reduced_scope(self):
        def review(*args):
            (self.folder / "plan.json").write_text(json.dumps(self.plan))
            return self.run_tool("ui-review.py", "plan.json", "--redesign", *args)

        self.plan["states"][0]["art"] = {"lantern": [1080, 1920]}
        self.plan["states"][0]["controls"] = ["counter", "toast"]
        self.plan["profiles"]["phone"]["safeArea"] = [0, 5, 80, 120]
        self.entry["bounds"] = {"counter": [5, 10, 40, 20], "toast": [0, 2, 60, 16]}
        self.entry.update(locale="en", rendered={"lantern": [1200, 1600]},
                          checks={k: "pass" for k in ("alignment", "text", "safe_area", "overlays", "style")})
        broken = review()
        self.assertEqual(broken.returncode, 1)
        self.assertIn("non-uniform", broken.stdout)
        self.assertIn("toast overlaps counter", broken.stdout)
        self.assertIn("outside safe area", broken.stdout)
        self.entry["bounds"]["toast"] = [0, 20, 60, 32]
        self.assertNotIn("UI-Review:", broken.stdout)
        self.entry["rendered"]["lantern"] = [1200, 2133]
        clean = review()
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertIn("UI-Review: rev=v2", clean.stdout)
        key = clean.stdout.split("ui=")[1].split(":")[0]
        self.entry["checks"]["overlays"] = "fail"
        self.entry["locale"] = "fr"
        del self.entry["checks"]["text"]
        failing = review("--plan-key", key)
        self.assertEqual(failing.returncode, 1)
        for part in ("overlays", "text", "locale"):
            self.assertIn(part, failing.stdout)
        self.plan["states"][0]["art"] = {}
        self.assertEqual(review("--plan-key", key).returncode, 2)

    def test_tablet_contain_requires_a_proportional_full_bleed_layer(self):
        spec = {"art": {"background": [1080, 2400]}}
        profile = {"size": [1200, 1600]}
        frame = {"rendered":{"background":[720, 1600]}, "background_bounds":[240, 0, 960, 1600]}
        def issues():
            return list(check(frame, spec, profile))
        import runpy
        check = runpy.run_path(str(ROOT / "ui-review.py"))["backdrop_issues"]
        self.assertIn("uncovered", issues()[0])
        frame["underlay"] = {"source":[1086,1448], "bounds":[0,0,1200,1600]}
        self.assertEqual(issues(), [])
        frame["underlay"]["bounds"] = [5,0,1205,1600]
        self.assertIn("uncovered", issues()[0])
        frame["underlay"]["bounds"] = [0,0,1670,1600]
        self.assertIn("non-uniform", issues()[0])
        frame["background_bounds"] = [0,0,1200,1600]
        self.assertIn("disagree", issues()[0])
        frame["background_bounds"] = [0,-533,1200,2134]
        frame["rendered"]["background"] = [1200,2667]
        del frame["underlay"]
        self.assertEqual(issues(), [])
        del frame["background_bounds"]
        self.assertIn("missing", issues()[0])

    def test_missed_device_and_stale_capture(self):
        self.plan["profiles"]["tablet"] = dict(size=[120, 160], locale="fr")
        self.verify(1, "capture missing")
        self.entry["revision"] = "v1"
        self.verify(1, "stale")

    def test_wrong_destination_and_missing_trace(self):
        self.entry["observed"] = "profile"
        self.verify(1, "unexpected destination")
        self.entry["trace"] = self.entry["image"]
        self.verify(1, "same as frame")

    def test_named_nunit_case_must_have_run_and_passed(self):
        self.plan["states"][0]["test"] = "UITests.OpenShop"
        trace = self.folder / "tap.xml"
        for status in ("Failed", "Skipped", "Inconclusive"):
            trace.write_text(f'<test-run><test-case fullname="UITests.OpenShop" result="{status}"/></test-run>')
            self.verify(1, "expected exactly one passing test")
        trace.write_text('<test-run><test-case fullname="UITests.OpenHome" result="Passed"/></test-run>')
        self.verify(1, "expected exactly one passing test")
        trace.write_text('<test-run><test-case fullname="UITests.OpenShop" result="Passed"/></test-run>')
        self.verify(0, "1/1 complete")

    def test_invalid_images_and_wrong_capture_size(self):
        self.plan["profiles"]["phone"]["size"] = [800, 1200]
        self.verify(1, "actual [80, 120]")
        Image.new("RGBA", (80, 120), (32, 45, 54, 0)).save(self.frame)
        self.verify(1, "blank")
        self.frame.write_bytes(b"broken")
        self.verify(1, "invalid capture")
        self.frame.unlink()
        self.verify(1, "invalid capture")

    def test_duplicate_frames_need_explanation(self):
        self.plan["states"].append(dict(id="other"))
        second = dict(self.entry, state="other")
        self.plan["captures"].append(second)
        self.verify(1, "identical")
        second["duplicate_reason"] = "Identical resting state after closing dialog"
        self.verify(0, "2/2 complete")

    def test_reference_cannot_be_submitted_as_capture(self):
        self.plan["states"][0]["reference"] = self.frame.name
        self.verify(1, "matches reference pixels")
        ref = self.folder / "approved.png"
        with Image.open(self.frame) as image:
            image.save(ref, compress_level=0)
        self.plan["states"][0]["reference"] = ref.name
        self.verify(1, "matches reference pixels")
        self.plan["states"][0].pop("reference")
        self.plan["states"].append(dict(id="other", reference=ref.name))
        self.verify(1, "matches reference pixels")
        ref.write_bytes(b"broken")
        self.verify(1, "invalid reference")

    def test_no_vacuous_pass(self):
        self.entry["note"] = " "
        self.verify(1, "review failed or pending")
        self.plan["captures"].append(self.entry)
        self.verify(2, "duplicate entry")
        self.plan["states"] = []
        self.verify(2, "empty review plan")

    @unittest.skipUnless(importlib.util.find_spec("cv2") and importlib.util.find_spec("numpy"),
                         "OpenCV and NumPy required for design-diff")
    def test_region_comparison(self):
        def compare(regions, *extra, shot=None):
            (self.folder / "regions.json").write_text(json.dumps(regions))
            return self.run_tool("design-diff.py", shot or self.frame.name, "--ref", self.frame.name,
                                 "--size", "80x120", "--regions", "regions.json", "--out", "diff", *extra)
        valid = [["icon", 35, 5, 55, 30]]
        result = compare(valid)
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertIn("RESULT PASS", result.stdout)
        for args in [([],), (valid, "--skip", "icon"), (valid, "--skip", "typo"),
                     ([["offscreen", 10, 10, 81, 50]],), (valid + valid,)]:
            self.assertNotEqual(compare(*args).returncode, 0)
        Image.new("RGB", (120, 80), "green").save(self.folder / "tablet.png")
        self.assertIn("aspect", compare(valid, shot="tablet.png").stderr)
        Image.new("RGB", (80, 120), "green").save(self.folder / "wrong.png")
        self.assertIn("RESULT FAIL", compare(valid, shot="wrong.png").stdout)


if __name__ == "__main__":
    unittest.main()
