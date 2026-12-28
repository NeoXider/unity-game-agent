import runpy
import unittest
from pathlib import Path

import numpy as np


compare = runpy.run_path(str(Path(__file__).with_name("modal-edge.py")))["compare"]


class ModalEdge(unittest.TestCase):
    def test_inset_only_dimming(self):
        background = np.full((160, 90, 3), 110, np.uint8)
        for edge, area in (("top", np.s_[:12]), ("bottom", np.s_[-12:]),
                           ("left", np.s_[:, :12]), ("right", np.s_[:, -12:])):
            with self.subTest(edge=edge):
                opened = background // 2
                opened[area] = background[area]
                self.assertTrue(compare(background, opened, edge, 12)["mismatch"])

    def test_gradient_and_sparse_sparkles(self):
        background = np.full((160, 90, 3), 180, np.uint8)
        background[:12] = 38
        opened = background // 2
        opened[:, 30:32] = 255
        self.assertFalse(compare(background, opened, "top", 12)["mismatch"])

    def test_missing_evidence(self):
        image = np.full((160, 90, 3), 120, np.uint8)
        for pair in [(image, image), (image, image[:-1]), (image*0, image*0)]:
            with self.assertRaises(ValueError):
                compare(*pair, "top", 12)
        with self.assertRaises(ValueError):
            compare(image, image//2, "top", 0)

    def test_tinted_overlay_over_dark_art_and_light_hud(self):
        image = np.full((160, 90, 3), 165, np.uint8)
        image[:12] = (31, 13, 25)
        tint = (13, 3, 10)
        opened = np.rint(image*.28 + np.array(tint)*.72).astype(np.uint8)
        self.assertFalse(compare(image, opened, "top", 12, tint)["mismatch"])
        opened[:12] = image[:12]
        self.assertTrue(compare(image, opened, "top", 12, tint)["mismatch"])


if __name__ == "__main__":
    unittest.main()
