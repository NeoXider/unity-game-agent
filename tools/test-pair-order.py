import runpy
import unittest
from pathlib import Path

api = runpy.run_path(str(Path(__file__).with_name("pair-order.py")))


class OrderTests(unittest.TestCase):
    def setUp(self):
        def graphic(key, order):
            return dict(id=key, order=order, raycast=False)
        self.frames = [
            dict(frame=90+i, phase=phase, board_max=45, hud_min=62,
                 pair=[graphic("a", 46), graphic("b", 50)] if i<2 else [],
                 impact=[graphic("spark", 55)] if i==2 else [])
            for i,phase in enumerate(("lift","travel","contact","release"))]

    def test_valid(self):
        api["check"](self.frames)

    def test_lower_layer_and_hud(self):
        for layer in (17,45,62,70):
            self.frames[1]["pair"][1]["order"] = layer
            with self.assertRaisesRegex(ValueError, "foreground"):
                api["check"](self.frames)

    def test_effect_hidden_or_interactive(self):
        fx = self.frames[2]["impact"][0]
        fx["order"] = 1
        with self.assertRaisesRegex(ValueError, "foreground"):
            api["check"](self.frames)
        fx.update(order=51,raycast=True)
        with self.assertRaisesRegex(ValueError, "input"):
            api["check"](self.frames)

    def test_missing_frame_or_pair_member(self):
        with self.assertRaises(ValueError):
            api["check"](self.frames[:1]+self.frames[2:])
        with self.assertRaises(ValueError):
            api["check"](self.frames[:-1])
        self.frames[1]["pair"].pop()
        with self.assertRaisesRegex(ValueError,"two distinct"):
            api["check"](self.frames)

    def test_scope_and_revision(self):
        data = dict(revision="a"*40, profiles=["phone"], cases=["upper"],
                    traces=[dict(profile="phone", case="upper", frames=self.frames)])
        self.assertEqual(api["audit"](data, data["revision"]), [])
        with self.assertRaisesRegex(ValueError, "revision"):
            api["audit"](data, "b"*40)
        data["profiles"].append("tablet")
        with self.assertRaisesRegex(ValueError, "missing"):
            api["audit"](data, data["revision"])


if __name__ == "__main__":
    unittest.main()
