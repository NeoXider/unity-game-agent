import runpy
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

api = runpy.run_path(str(Path(__file__).with_name("progress-review.py")))


class BarTests(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((24, 208))
        self.mask = (np.clip(x, 11, 196)-x)**2 + (y-11.5)**2 <= 8**2
        self.frames = {}
        for step in api["STEPS"]:
            a = np.zeros((24, 208, 3), dtype=np.uint8)
            a[self.mask & (x < 4+2*step)] = [238, 164, 52]
            self.frames[step] = a

    def issues(self):
        return list(api["inspect"](self.mask, self.frames))

    def test_fill_follows_fixed_rounded_track(self):
        self.assertEqual(self.issues(), [])

    def test_antialiasing_cannot_consume_both_edges_of_a_thin_fill(self):
        examples = (
            (3, 1, 1, True),
            (5, 1, 1, True),
            (3, 1, 0, False),
            (5, 0, 0, False),
            (10, 1, 1, False),
        )
        for height, top, bottom, underfilled in examples:
            with self.subTest(height=height, top=top, bottom=bottom):
                mask = np.zeros((height + 8, 217), dtype=bool)
                mask[4:4 + height, 8:208] = True
                frames = {}
                for step in api["STEPS"]:
                    frame = np.zeros((*mask.shape, 3), dtype=np.uint8)
                    frame[4 + top:4 + height - bottom, 8:8 + 2 * step] = [238, 164, 52]
                    frames[step] = frame
                issues = list(api["inspect"](mask, frames))
                if underfilled:
                    self.assertTrue(any("40%: incomplete fill height" in issue for issue in issues))
                    self.assertTrue(any("100%: incomplete fill height" in issue for issue in issues))
                else:
                    self.assertEqual(issues, [])

    def test_capsule_and_non_monotonic_fill(self):
        self.frames[40][7:16, 5:18] = 0
        self.assertIn("hole", str(self.issues()))
        self.assertIn("disappeared", str(self.issues()))

    def test_empty_stale_leak_and_short_full(self):
        self.frames[0][10:13, 30:40] = 255
        self.frames[25][9:13, 120:125] = 255
        self.frames[50][0, 7] = 255
        self.frames[100][:, 193:] = 0
        result = str(self.issues())
        for part in ("1%: paint", "25%: paint", "50%: paint", "100%: inset"):
            self.assertIn(part, result)

    def test_collapsed_menu_and_daily_frames(self):
        for height in (21, 29, 30, 40):
            self.assertIn("76.8", str(list(api["slice_issues"](310, height, [48]*4, 1.25))))
        self.assertEqual(list(api["slice_issues"](310, 29, [9]*4, 1)), [])
        self.assertIn("x:", str(list(api["slice_issues"](5, 29, [9]*4, 1))))

    def test_reject_incomplete_evidence(self):
        with self.assertRaises(ValueError):
            list(api["inspect"](np.zeros_like(self.mask), self.frames))
        self.frames.pop(1)
        with self.assertRaises(ValueError):
            self.issues()

    def test_actual_png_matrix_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.fromarray(self.mask.astype(np.uint8)*255).save(root/"mask.png")
            names = {}
            for step, a in self.frames.items():
                names[str(step)] = f"{step}.png"
                Image.fromarray(a).save(root/names[str(step)])
            case = dict(profile="tablet", bar="chest", mask="mask.png", frames=names, slices=[])
            plan = dict(revision="1"*40, profiles=["tablet"], bars=["chest"], cases=[case])
            self.assertEqual(api["audit"](plan, root, "1"*40), {})
            with self.assertRaisesRegex(ValueError, "revision"):
                api["audit"](plan, root, "2"*40)
            plan["bars"].append("load")
            with self.assertRaisesRegex(ValueError, "missing"):
                api["audit"](plan, root, "1"*40)


if __name__ == "__main__":
    unittest.main()
