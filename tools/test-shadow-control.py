"""Regression cases for a real cut, frozen controls and unrelated pixel changes."""
from contextlib import redirect_stderr, redirect_stdout
import copy
import hashlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from PIL import Image


control = runpy.run_path(str(Path(__file__).with_name("shadow-control.py")))
TARGET = "Board/Tile/Shadow"
FX = "Board/Wave[1]/Flash"


class ControlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.plan = self.base / "probe.json"
        self.roots = [self.base, self.base / "frames/visible", self.base / "frames/without-shadow"]
        spec = dict(path=TARGET, phase="hit", overlays=["*/Wave[1]/*"])
        case = dict(state="contact", profile="phone", revision="a"*40, frame=40,
                    image="frames/contact.png", measurements="frames/contact.json")
        plan = dict(states=[dict(id="contact", frame_sync=True, shadow_probes=[spec])],
                    profiles=dict(phone=dict(size=[80, 120])), revision="a"*40, captures=[case])
        self.plan.write_text(json.dumps(plan))
        self.args = [str(self.plan), "--revision", "a"*40, "--plan-key", control["ui"]["plan_key"](plan),
                     "--state", "contact", "--profile", "phone", "--shadow", TARGET]
        layer = dict(id="tile:1", path=TARGET, rendererAlpha=1, inheritedAlpha=1, texture="tiles",
                     drawOrder=10, source=[0, 0, 32, 32], ink=[8, 30, 72, 96],
                     xyuva=[[8, 30, 0, 0, 1], [72, 30, 1, 0, 1], [72, 96, 1, 1, 1], [8, 96, 0, 1, 1]])
        bg = Image.new("RGBA", (80, 120), (80, 80, 80, 255))
        bg.putpixel((0, 0), (5, 6, 7, 0))
        self.images = [bg.copy(), bg.copy(), bg]
        self.data = []
        for i, root in enumerate(self.roots):
            (root / "frames").mkdir(parents=True)
            Image.new("RGBA", (32, 32), (0, 0, 0, 120)).save(root / "frames/tiles.png")
            row = dict(state="contact", profile="phone", revision="a"*40, size=[80, 120],
                       shadowLayers={"tiles": "frames/tiles.png"},
                       frame=40+i, gameTime=7.25, motionPhase="hit", board=dict(ink=[1, 1, 79, 119]))
            if i < 2:
                row[TARGET] = copy.deepcopy(layer)
                self.images[i].paste((50, 50, 50, 255), (8, 24, 72, 90))
                for y in range(84, 90):
                    self.images[i].paste(((y-84)*5+50,)*3 + (255,), (8, y, 72, y+1))
            self.data.append(row)
        self.data[0][FX] = dict(drawOrder=11, ink=[20, 26, 60, 60])
        self.images[0].paste((150, 145, 140, 255), (20, 60, 60, 94))

    def run_cli(self, expected):
        for root, data, rgb in zip(self.roots, self.data, self.images):
            path = root / "frames/contact.png"
            rgb.save(path)
            data.setdefault("pngSha256", hashlib.sha256(path.read_bytes()).hexdigest())
            path.with_suffix(".json").write_text(json.dumps(data))
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            code = control["main"](self.args)
        text = output.getvalue()
        self.assertEqual(code, expected, text)
        return text if code == 2 else json.loads(text)

    def test_fade_preserves_mixed_finding_and_excludes_invisible_pixels(self):
        self.images[2].putpixel((0, 0), (255, 255, 255, 0))
        result = self.run_cli(1)
        self.assertIn("mixed shadow sample", result["requires_review"][0])
        self.assertEqual(result["difference"]["delta"][-5:], [10, 5, 0, 0, 0])
        self.assertEqual(result["difference"]["isolated_contrast"], 0)
        self.assertEqual([f["frame"] for f in result["frames"]], [40, 41, 42])
        self.assertTrue(result["independent_inspection_required"])

    def test_cut_hidden_by_flash(self):
        self.images[1].paste((50,)*3+(255,), (20, 84, 60, 90))
        result = self.run_cli(1)
        self.assertIn("visible: abrupt lower shadow edge", result["requires_review"])
        self.assertEqual(result["difference"]["isolated_contrast"], 30)

    def test_cut_cancelled_by_background_is_still_visible_in_difference(self):
        self.images[2].paste((110,)*3+(255,), (8, 24, 72, 90))
        result = self.run_cli(1)
        self.assertEqual(result["frames"][1]["edge"]["spans"][0]["contrast"], 0)
        self.assertEqual(result["difference"]["isolated_contrast"], 35)
        self.assertIn("isolated difference: abrupt lower shadow edge", result["requires_review"])

    def test_no_findings_still_needs_independent_inspection(self):
        self.data[0][FX]["drawOrder"] = 9
        result = self.run_cli(0)
        self.assertTrue(result["independent_inspection_required"])
        self.assertEqual(result["requires_review"], [])

    def test_wrong_scope_and_binding(self):
        self.args[4] = "0"*64
        self.assertIn("plan key", self.run_cli(2))

    def test_wrong_png_size_with_valid_digest(self):
        self.images[1] = self.images[1].crop((0, 0, 79, 120))
        self.assertIn("PNG dimensions", self.run_cli(2))

    def test_forged_or_missing_frames(self):
        for field, value in (("revision", "b"*40), ("state", "other"), ("profile", "tablet"),
                             ("frame", 43), ("gameTime", 7.26), ("motionPhase", "settled"),
                             ("size", [120, 80]), ("pngSha256", "0"*64)):
            with self.subTest(field=field):
                original = self.data[2].copy()
                self.data[2][field] = value
                self.assertIn(field, self.run_cli(2))
                self.data[2] = original

    def test_changed_mesh_instance_and_unrelated_layer(self):
        row = self.data[1]
        row[TARGET]["id"] = "new"
        self.assertIn(".id", self.run_cli(2))
        row[TARGET]["id"] = "tile:1"
        row[TARGET]["xyuva"][0][4] = .2
        self.assertIn(".xyuva", self.run_cli(2))
        row[TARGET]["xyuva"][0][4] = 1
        self.data[2]["board"]["ink"][0] = 2
        self.assertIn("board.ink", self.run_cli(2))

    def test_effect_or_subject_remains_in_control(self):
        self.data[1][FX] = self.data[0][FX]
        self.assertIn(FX, self.run_cli(2))
        del self.data[1][FX]
        self.data[2][TARGET] = self.data[1][TARGET]
        self.assertIn(TARGET, self.run_cli(2))

    def test_malformed_mesh(self):
        self.data[0][TARGET]["xyuva"] = []
        self.assertIn("xyuva", self.run_cli(2))

    def test_wrong_bounds_or_duplicate_id(self):
        self.data[0][TARGET]["ink"][0] = 7
        self.assertIn("bounds", self.run_cli(2))
        self.data[0][TARGET]["ink"][0] = 8
        self.data[0][FX]["id"] = "tile:1"
        self.assertIn("ambiguous shadow id", self.run_cli(2))

    def test_no_visible_effect(self):
        self.images[0] = self.images[1]
        self.assertIn("no visible effect difference", self.run_cli(2))

    def test_wrong_subject_repeated_in_both_frames(self):
        self.data[0][FX]["drawOrder"] = 9
        for field, value in (("path", "Board/Other/Shadow"), ("rendererAlpha", 0),
                             ("inheritedAlpha", 0), ("source", [1, 0, 32, 32]),
                             ("source", [0, 0, 16, 16])):
            with self.subTest(field=field, value=value):
                original = self.data[0][TARGET][field]
                for row in self.data[:2]:
                    row[TARGET][field] = value
                self.assertIn(field, self.run_cli(2))
                for row in self.data[:2]:
                    row[TARGET][field] = original

    def test_missing_or_empty_alpha_atlas(self):
        self.data[0][FX]["drawOrder"] = 9
        for root in self.roots:
            Image.new("RGBA", (32, 32)).save(root / "frames/tiles.png")
        self.assertIn("fully transparent", self.run_cli(2))
        for row in self.data:
            del row["shadowLayers"]
        self.assertIn("missing shadowLayers", self.run_cli(2))

    def test_effect_behind_shadow_must_explain_visible_difference(self):
        self.data[0][FX]["drawOrder"] = 9
        for ink in (None, [1, 1, 2, 2], [20, 26, 59, 60]):
            with self.subTest(ink=ink):
                self.data[0][FX]["ink"] = ink
                self.assertIn("effect ink", self.run_cli(2))

    def test_unrelated_difference_outside_shadow(self):
        self.images[2].putpixel((79, 100), (81, 80, 80, 255))
        self.assertIn("outside shadow", self.run_cli(2))

    def test_reused_control(self):
        self.images[2] = self.images[1]
        self.assertIn("no visible shadow difference", self.run_cli(2))

    def test_change_away_from_sample_is_insufficient(self):
        self.images[2] = self.images[1].copy()
        self.images[2].putpixel((40, 40), (80, 80, 80, 255))
        self.assertIn("sampled lower edge", self.run_cli(2))


if __name__ == "__main__":
    unittest.main()
