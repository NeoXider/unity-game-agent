import copy
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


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
        decode = frames if callable(frames) else lambda path, times: frames
        return tool["audit"](self.plan, self.report, self.key, self.rev, self.root, decode)

    def test_chest_opening_is_not_transferable_between_claim_routes(self):
        source = self.plan["events"][0]
        self.plan["events"] = [dict(source, id=k, kind="interface", chest_route=k)
                               for k in ("level", "daily", "event")]
        self.key = self.report["plan"] = tool["freeze"](self.plan)
        self.report["events"] = [dict(self.row, id="event")]
        with self.assertRaisesRegex(ValueError, "inventory"):
            self.verify()
        self.report["events"] = [dict(self.row, id=k) for k in ("level", "daily", "event")]
        # A renamed copy of the same recording and the same sampled peak still collide.
        (self.root / "copy.mp4").write_bytes((self.root / "clip.mp4").read_bytes())
        self.report["events"][1].update(clip="copy.mp4", seconds=[.08, .202, .49])
        reused = self.verify(("close", "open", "prize"))
        self.assertIn("peak", reused["daily"])
        self.assertIn("peak", reused["event"])
        for i, row in enumerate(self.report["events"]):
            row["seconds"] = [i, i+.2, i+.5]
        self.assertEqual(self.verify(("close", "open", "prize")), {})
        self.assertIn("daily", self.verify(("close", "close", "prize")))

    def setup_rewards(self):
        source = self.plan["events"][0]
        routes = {"level.chest": dict(source="Chest.Claim", kind="chest"),
                  "shop.free": dict(source="Shop.ClaimFreeGift", kind="prize"),
                  "daily.free": dict(source="Calendar.ClaimFree", kind="prize")}
        self.plan["reward_routes"] = routes
        self.plan["events"] = [dict(source, id=name, kind="effect", reward_route=name)
                               for name in routes]
        self.plan["events"][0]["chest_route"] = "level.chest"
        self.report["events"] = [dict(self.row, id=name, reward_route=name, seconds=[i, i+.2, i+.5])
                                 for i, name in enumerate(routes)]

    def test_reward_inventory_detects_only_one_finished_route(self):
        self.setup_rewards()
        self.plan["events"] = self.plan["events"][:1]
        with self.assertRaisesRegex(ValueError, "daily.free"):
            tool["freeze"](self.plan)

    def test_reward_inventory_rejects_unbound_routes_and_requires_chest_opening(self):
        self.setup_rewards()
        chest, _, day = self.plan["events"]
        day["reward_route"] = "unplanned"
        with self.assertRaisesRegex(ValueError, "unplanned"):
            tool["freeze"](self.plan)
        day["reward_route"] = "daily.free"
        del chest["chest_route"]
        with self.assertRaisesRegex(ValueError, "chest opening"):
            tool["freeze"](self.plan)
        chest["chest_route"] = "level.chest"
        self.key = self.report["plan"] = tool["freeze"](self.plan)
        self.assertEqual(self.verify(lambda path, times: times), {})

    def test_reward_coverage_requires_each_claim_and_a_distinct_peak(self):
        self.setup_rewards()
        self.key = self.report["plan"] = tool["freeze"](self.plan)
        chest, shop, daily = self.report["events"]
        daily["reward_route"] = "shop.free"
        self.assertIn("claim", self.verify(("start", "peak", "land"))["daily.free"])
        daily["reward_route"] = "daily.free"
        daily["seconds"] = list(shop["seconds"])
        self.assertIn("peak", self.verify(("start", "peak", "land"))["daily.free"])
        daily["seconds"] = [2, 2.2, 2.5]
        self.assertIn("distinct", self.verify(("start", "start", "land"))["shop.free"])
        self.assertEqual(self.verify(lambda path, times: times), {})

    def test_reward_coverage_rejects_repackaged_reveal_frames(self):
        self.setup_rewards()
        self.key = self.report["plan"] = tool["freeze"](self.plan)
        (self.root / "remux.mp4").write_bytes(b"other container bytes")
        self.report["events"][2]["clip"] = "remux.mp4"

        def decode(path, times):
            if times[0] == 1:
                return ("shop", "spark", "wallet")
            return ("level", "reveal", "grant")

        self.assertIn("reused", self.verify(decode)["daily.free"])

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

    def test_shared_clip_distinct_checks_and_new_audit(self):
        second = dict(self.plan["events"][0], id="owl.miss")
        self.plan["events"].append(second)
        self.report["events"].append(dict(self.row, id=second["id"], seconds=[.6, .7, .8]))
        self.key = self.report["plan"] = tool["freeze"](self.plan)
        audit = tool["audit"]
        calls = []

        def observe(path):
            calls.append(path)
            return tool["file_hash"](path)

        # First event moves, second event is static within the same recording.
        with patch.dict(audit.__globals__, file_hash=observe,
                        frame_hashes=lambda path: tuple(range(18)) + (18,)*10):
            for _ in range(2):
                issues = audit(self.plan, self.report, self.key, self.rev, self.root)
                self.assertEqual(issues, {"owl.miss": "unchanged video samples"})
        self.assertEqual(len(calls), 4)

    def test_read_once_and_refuse_changed_evidence(self):
        path = self.root / "source.json"
        calls = []
        fetch = tool["cached_file"](lambda p: calls.append(p) or p.read_bytes(), 2)
        self.assertEqual(fetch(path), fetch(path))
        self.assertEqual(calls, [path])
        path.write_bytes(b"edited source")
        with self.assertRaisesRegex(ValueError, "changed"):
            fetch(path)
        self.assertEqual(tool["cached_file"](Path.read_bytes, 2)(path), b"edited source")

    def test_framehash_reuse_and_invalid_frames(self):
        video = self.root / "clip.mp4"
        decode = tool["sample_frames"](tool["cached_file"](tool["frame_hashes"], 16))
        with patch("subprocess.run") as run:
            run.return_value.stderr = b""
            run.return_value.stdout = b"#format: frame checksums\n" + b"".join(
                f"0, {i}, {i}, 1, 76800, {i:064x}\n".encode() for i in range(30))
            self.assertEqual(decode(video, [0, .1, .2]), [f"{i:064x}" for i in (0, 3, 6)])
            with self.assertRaisesRegex(ValueError, "missing"):
                decode(video, [.4, .5, .99])
            self.assertEqual(run.call_count, 1)
            for bad in [b"", b"0,0,0,1,76800,abc", b"0,0,0,1,5," + b"a"*64]:
                run.return_value.stdout = bad
                with self.assertRaises(ValueError):
                    tool["frame_hashes"](video)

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
