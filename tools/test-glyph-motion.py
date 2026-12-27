import runpy
import tempfile
import unittest
from pathlib import Path

from PIL import Image

scan = runpy.run_path(str(Path(__file__).with_name("glyph-motion.py")))["scan"]


class TextMotion(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.image = Image.new("RGB", (72, 60), "navy")
        self.image.paste("white", (20, 15, 50, 23))
        for n in range(10, 14):
            self.image.save(self.root / f"{n}.png")

    def check(self):
        return scan(self.root, 10, 12, 13, (10, 10, 62, 33))

    def test_single_frame_crossing_and_clear_control(self):
        self.image.paste("red", (20, 24, 50, 27))
        self.image.save(self.root / "10.png")
        self.assertTrue(self.check()["clear"])
        self.image.paste("red", (21, 17, 26, 19))
        self.image.save(self.root / "11.png")
        report = self.check()
        self.assertFalse(report["clear"])
        self.assertEqual(report["worst"], {"pixels": 10, "frame": 11, "box": [21, 17, 26, 19]})
        self.assertEqual(report["changed_frames"], 1)

    def test_unstable_or_absent_text_cannot_pass(self):
        blank = Image.new("RGB", self.image.size, "black")
        blank.save(self.root / "11.png")
        report = self.check()
        self.assertEqual(report["first_unstable"], 11)
        self.assertFalse(report["clear"])
        blank.save(self.root / "13.png")
        with self.assertRaises(ValueError):
            self.check()

    def test_repeated_still_frames_do_not_prove_a_clear_animation(self):
        for number in range(10, 13):
            self.image.save(self.root / f"{number}.png", compress_level=number - 10)
        # Changing only the reference outside the line must not count as motion.
        self.image.putpixel((0, 0), (200, 200, 200))
        self.image.save(self.root / "13.png")
        result = self.check()
        self.assertFalse(result["clear"])
        self.assertEqual(result["distinct_frames"], 1)
        self.assertEqual(result["changed_frames"], 0)
        self.assertIn("recapture", result["inconclusive"])
        self.image.save(self.root / "11.png")
        self.assertEqual(self.check()["distinct_frames"], 2)

    def test_missing_frame_or_wrong_size(self):
        (self.root / "11.png").unlink()
        with self.assertRaises(FileNotFoundError):
            self.check()
        self.image.resize((70, 60)).save(self.root / "11.png")
        with self.assertRaises(ValueError):
            self.check()


if __name__ == "__main__":
    unittest.main()
