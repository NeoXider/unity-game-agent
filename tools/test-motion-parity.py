import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest


tool = runpy.run_path(str(Path(__file__).with_name("motion-parity.py")))


class MotionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "source.json").write_bytes(b"source")
        (self.root / "clip.mp4").write_bytes(b"test capture")
        self.plan = dict(events=[dict(id="owl.hit", kind="actor", scenario="opponent damage",
                                      reference="keyframes", expected="blink and recoil",
                                      reference_sha256=hashlib.sha256(b"source").hexdigest())])
        self.key = tool["freeze"](self.plan)
        self.rev = "a"*40
        self.pose = [[0, 0], [100, 0], [30, 80], [25, 30]]
        contact = copy.deepcopy(self.pose)
        contact[-1][0] += 14
        self.row = dict(id="owl.hit", timing="equal", readability="better", feedback="equal",
                        comparison="equal", observations="recoil settles without clipping",
                        seconds=[0, .2, .5], points=[self.pose, contact, self.pose],
                        clip="clip.mp4", reference_evidence="source.json")
        self.report = dict(events=[self.row], author="dev", reviewer="qa", revision=self.rev, plan=self.key)

    def verify(self, frames=("a", "b", "a")):
        return tool["audit"](self.plan, self.report, self.key, self.rev, self.root,
                             lambda path, times: frames)

    def test_articulation_and_whole_sprite_transforms(self):
        self.assertEqual(self.verify(), {})
        moved = [[82 - y*.95, 13 + 1.2*x] for x,y in self.pose]
        self.row["points"][1] = moved
        self.assertIn("whole-sprite", self.verify()["owl.hit"])

    def test_static_or_incomplete_captures(self):
        for frames in [(), ("a", "b"), ("x", "x", "x")]:
            self.assertIn("owl.hit", self.verify(frames))
        self.row["seconds"] = [0, .2, .2]
        self.assertIn("ordered", self.verify()["owl.hit"])

    def test_reject_worse_unknown_and_self_review(self):
        for value in ("unknown", "worse", None):
            self.row["feedback"] = value
            self.assertIn("feedback", self.verify()["owl.hit"])
        self.report["reviewer"] = "DEV"
        with self.assertRaisesRegex(ValueError, "independent"):
            self.verify()

    def test_source_mismatch_and_recycled_reference(self):
        (self.root / "clip.mp4").write_bytes(b"source")
        self.assertIn("copy", self.verify()["owl.hit"])
        (self.root / "source.json").write_bytes(b"changed")
        self.assertIn("reference", self.verify()["owl.hit"])

    def test_no_scope_reduction_or_old_revision(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            tool["freeze"](dict(events=[]))
        self.report["revision"] = "b"*40
        with self.assertRaisesRegex(ValueError, "revision"):
            self.verify()
        self.report["revision"] = self.rev
        self.row["id"] = "other"
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
