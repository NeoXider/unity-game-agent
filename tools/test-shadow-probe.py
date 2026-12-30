"""Focused regressions for static cuts, unbound flashes and the diagnostic CLI."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr

from PIL import Image


probe = runpy.run_path(str(Path(__file__).with_name("shadow-probe.py")))
ui = probe["ui"]
SUBJECT = "Root/Board/Tile/Shadow"
EFFECT = "Root/Board/Wave[1]/Flash"


class ShadowTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pic = self.root / "combo.png"
        self.plan = self.root / "review.json"
        self.frame = Image.new("RGB", (80, 120), (80, 80, 80))
        self.frame.paste((50, 50, 50), (8, 24, 72, 90))
        self.subject = dict(ink=[8, 30, 72, 96], source=[0, 0, 32, 32], drawOrder=22)
        self.viewport = dict(size=[80, 120], locale="en")
        self.case = dict(state="combo", revision="a"*40, profile="phone", image="combo.png",
                         measurements="combo.json", frame=42)
        self.data = dict(state="combo", revision="a"*40, profile="phone", size=[80, 120],
                         frame=42, motionPhase="hit")
        self.data[SUBJECT] = self.subject
        self.spec = dict(id="combo", frame_sync=True,
                         shadow_probes=[dict(path=SUBJECT, phase="hit", overlays=["*/Wave*/Flash*"])])
        self.manifest = dict(states=[self.spec], captures=[self.case], profiles={"phone": self.viewport},
                             revision="a"*40)
        self.key = ui["plan_key"](self.manifest)
        self.store_frame()

    def store_frame(self):
        self.frame.save(self.pic)
        self.data["pngSha256"] = hashlib.sha256(self.pic.read_bytes()).hexdigest()

    def fade(self):
        for i in range(6):
            self.frame.paste((50+i*5,)*3, (8, 84+i, 72, 85+i))
        self.store_frame()

    def store_data(self):
        self.pic.with_suffix(".json").write_text(json.dumps(self.data))
        self.plan.write_text(json.dumps(self.manifest))

    def issues(self):
        self.store_data()
        return " ".join(ui["edge_issues"](self.frame, self.case, self.spec, self.viewport, self.root))

    def cli(self, exit_code, key=None):
        self.store_data()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            rc = probe["main"]([str(self.plan), "--revision", "a"*40, "--plan-key", key or self.key,
                                "--state", "combo", "--profile", "phone", "--shadow", SUBJECT])
        self.assertEqual(rc, exit_code, out.getvalue())
        return out.getvalue() if rc == 2 else json.loads(out.getvalue())

    def test_true_cut_still_detected_with_flash_and_neighbour(self):
        self.assertIn("contrast 30.0", self.issues())
        self.data[EFFECT] = dict(ink=[28, 29, 49, 80], drawOrder=23)
        issues = self.issues()
        self.assertIn("mixed shadow sample", issues)
        self.assertIn("contrast 30.0", issues)
        self.assertEqual(self.cli(1)["possible_overlays"], [EFFECT])
        self.data[EFFECT]["ink"] = [5, 37, 55, 80]
        self.assertNotIn("mixed", self.issues())
        self.assertIn("contrast 30.0", self.issues())

    def test_visible_phase_and_non_overlapping_effect(self):
        self.fade()
        self.assertEqual(self.issues(), "")
        self.assertEqual(self.cli(0)["measurements"]["spans"][0]["contrast"], 0)
        self.data[EFFECT] = dict(ink=[25, 29, 47, 42], drawOrder=15)
        self.assertEqual(self.issues(), "")
        del self.data[EFFECT]["drawOrder"]
        self.assertIn("mixed", self.issues())
        self.assertTrue(self.cli(1)["requires_review"])

    def test_never_skip_an_unobservable_target(self):
        self.fade()
        for rect in ([8, 119, 72, 137], [8, 30, 17, 96], [70, 30, 106, 96]):
            self.subject["ink"] = rect
            self.assertIn("off screen or too small", self.issues())
        self.subject["ink"] = [8, 30, 72, 96]
        self.data["Root/WindowLayer/Modal/Panel"] = dict(ink=[2, 4, 76, 80])
        self.assertIn("behind a panel", self.issues())
        del self.data[SUBJECT]
        self.assertIn("planned shadow missing", self.issues())

    def test_opaque_layer_without_visible_span_is_not_coverage(self):
        self.fade()
        self.data["shadowLayers"] = dict(mask="mask.png")
        self.data["tile"] = dict(ink=[0, 0, 80, 120], drawOrder=23, opaqueSprite=True,
                                 source=[0, 0, 80, 120], texture="mask")
        Image.new("RGBA", (80, 120), (0, 0, 0, 255)).save(self.root / "mask.png")
        self.assertIn("no continuous visible span", self.issues())
        self.data["tile"]["drawOrder"] = 20
        self.assertEqual(self.issues(), "")

    def test_scoped_inspection_never_drops_original_contrast(self):
        # The panel covers 18 pixels of a 32 px sample. The rest has no jump.
        self.data["Root/WindowLayer/Menu/Panel"] = dict(ink=[24, 21, 42, 39])
        self.frame.paste((50,)*3, (42, 90, 72, 94))
        self.store_frame()
        self.assertIn("contrast 30.0", self.issues())
        report = self.cli(1)["measurements"]
        self.assertEqual(report["original_spans"][0]["contrast"], 30)
        self.assertEqual(report["spans"][0]["contrast"], 0)

    def test_partial_panels_require_one_contiguous_clear_span(self):
        self.fade()
        panel = "Root/WindowLayer/Menu/Panel"
        self.data[panel] = dict(ink=[24, 21, 55, 39])
        self.assertIn("no continuous", self.issues())
        self.assertEqual(self.cli(1)["measurements"]["spans"], [])
        self.data[panel]["ink"] = [34, 21, 55, 39]
        self.assertEqual(self.issues(), "")
        self.assertEqual(self.cli(0)["measurements"]["spans"][0]["right"], 34)
        self.data[panel]["ink"] = [30, 21, 50, 39]
        self.assertIn("no continuous", self.issues())

    def test_opaque_without_atlas_and_invalid_projection_need_evidence(self):
        self.fade()
        self.data["front"] = dict(ink=[31, 26, 42, 42], drawOrder=23,
                                  opaqueSprite=True, texture="omitted")
        self.assertIn("unknown projection or alpha", self.issues())
        self.assertEqual(self.cli(1)["unknown_projection"], ["front"])
        self.data["front"]["drawOrder"] = 20
        self.assertEqual(self.issues(), "")
        self.data[EFFECT] = dict(ink=[42, 23, 30, 45], drawOrder=24)
        self.assertIn("unknown projection", self.issues())
        result = self.cli(1)
        self.assertEqual((result["possible_overlays"], result["unknown_projection"]), ([], [EFFECT]))

    def test_literal_and_glob_keep_duplicate_instance_suffix(self):
        self.fade()
        self.data[EFFECT] = dict(ink=[30, 25, 50, 90], drawOrder=23)
        for pattern in (EFFECT, "*/Wave[1]/*", "*/Wave*/Flash*"):
            self.spec["shadow_probes"][0]["overlays"] = [pattern]
            with self.subTest(pattern=pattern):
                self.assertIn("mixed shadow sample", self.issues())
                result = self.cli(1, ui["plan_key"](self.manifest))
                self.assertEqual(result["possible_overlays"], [EFFECT])

    def test_metadata_mismatch_cannot_prove_a_pass(self):
        self.fade()
        for field, value in (("frame", 43), ("state", "other"), ("revision", "b"*40), ("profile", "tablet"),
                             ("size", [120, 80]), ("pngSha256", "0"*64)):
            previous = self.data[field]
            self.data[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.issues()
            self.data[field] = previous
        self.data["motionPhase"] = "settled"
        self.assertIn("expected shadow phase", self.issues())
        self.data["motionPhase"] = "hit"
        self.subject.pop("drawOrder")
        self.assertIn("depth and source", self.issues())

    def test_legacy_scan_and_scoped_diagnostic_are_distinct(self):
        self.spec.pop("shadow_probes")
        self.spec.pop("frame_sync")
        self.data.pop("pngSha256")
        self.case.pop("frame")
        self.data.pop("frame")
        self.assertIn("contrast 30.0", self.issues())
        self.assertIn("unexpected UI plan", self.cli(2))
        key = ui["plan_key"](self.manifest)
        report = self.cli(1, key)
        self.assertFalse(report["frame_bound"])
        self.assertEqual(report["measurements"]["spans"][0]["contrast"], 30)
        self.fade()
        self.data.pop("pngSha256")
        self.assertEqual(self.issues(), "")
        self.assertTrue(self.cli(1, key)["requires_review"])

    def test_reject_undefined_or_duplicate_scope(self):
        with self.assertRaisesRegex(ValueError, "require --redesign"):
            ui["audit"](self.manifest, self.root)
        for change in (dict(frame_sync=False), dict(shadow_probes=[]),
                       dict(shadow_probes=self.spec["shadow_probes"] * 2),
                       dict(shadow_probes=[dict(path="*/Shadow", phase="hit", overlays=[])])):
            with self.assertRaises(ValueError):
                ui["plan_key"](dict(self.manifest, states=[dict(self.spec, **change)]))


if __name__ == "__main__":
    unittest.main()
