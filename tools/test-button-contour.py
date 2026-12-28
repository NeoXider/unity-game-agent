import runpy
import unittest
from pathlib import Path

import numpy as np


api = runpy.run_path(str(Path(__file__).with_name("button-contour.py")))


def button(w, h, radius):
    y, x = np.indices((h+8, w+8)) + .5
    def dist(a, n):
        return a - np.clip(a, radius+4, n-radius+4)
    return dist(x, w)**2 + dist(y, h)**2 <= radius**2


class Corners(unittest.TestCase):
    def test_equal_source_radius_different_heights(self):
        result = api["compare"](button(768, 150, 59), button(530, 122, 59))
        self.assertTrue(result["mismatch"])

    def test_matched_proportions_and_padding(self):
        first = button(768, 150, 54)
        for peer in (button(530, 122, 44), button(380, 150, 54), button(204, 80, 29)):
            self.assertFalse(api["compare"](first, np.pad(peer, 9))["mismatch"])

    def test_corner_on_one_side_only(self):
        first = button(768, 150, 54)
        bad = first.copy()
        bad[4:55, 4:55] = True
        self.assertTrue(api["compare"](first, bad)["mismatch"])

    def test_insufficient_evidence(self):
        for mask in (np.zeros((25, 30)), button(30, 10, 4), button(32, 90, 14)):
            with self.assertRaises(ValueError):
                api["contour"](mask)


if __name__ == "__main__":
    unittest.main()
