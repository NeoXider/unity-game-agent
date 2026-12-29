"""Exercise the slot preflight without opening or closing any editor."""
import runpy
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

probe = runpy.run_path(str(Path(__file__).with_name("unity-slot.py")))
idle = dict(unity=[], ram_mib=8192, commit_mib=4096)
busy = dict(idle, unity=[{"pid": 42, "kind": "interactive"}])


class SlotTests(unittest.TestCase):
    def test_disk_reserve_aggregates_same_volume_and_blocks_insufficient_space(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "new"
            disk = lambda _: SimpleNamespace(free=8192 * 1024**2)
            volumes = probe["storage_budget"]([(out, 3072), (td, 1024)], 4096, disk)
            self.assertEqual(sum(row["planned_mib"] for row in volumes), 4096)
            self.assertFalse(out.exists())
            self.assertEqual(probe["blockers"](dict(idle, volumes=volumes), 4096), [])
            full = probe["storage_budget"]([(out, 3072), (td, 1025)], 4096, disk)
            self.assertIn("low_disk_mib", probe["blockers"](dict(idle, volumes=full), 4096))
            for request in (((out, -1),), ((out, "bad"),)):
                with self.assertRaises(ValueError):
                    probe["storage_budget"](request, 4096, disk)
            with self.assertRaises(ValueError):
                probe["storage_budget"]([], 0, disk)

    def test_scoped_second_slot(self):
        import tempfile
        import os
        import json
        with tempfile.TemporaryDirectory() as tmp:
            workspace = Path(tmp)
            game, build = workspace / "game", workspace / "build"
            for project in (game, build):
                (project / "ProjectSettings").mkdir(parents=True)
                (project / "ProjectSettings" / "ProjectVersion.txt").touch()
            folder = workspace / "LogicAtlas"
            folder.mkdir()
            settings = folder / "unity-slots.json"
            with patch.dict(os.environ, LOCALAPPDATA=tmp, COMPUTERNAME="DESK"), patch.object(Path, "cwd", return_value=game):
                self.assertIsNone(probe["local_policy"]())
                for machine, target in [("OTHER", game), ("DESK", build), ("DESK", game)]:
                    settings.write_text(json.dumps(dict(computer=machine, limit=2, targets=[str(target)])))
                    self.assertEqual(probe["local_policy"](), game.resolve() if machine=="DESK" and target==game else None)
            allowed = probe["second_slot"]
            editor = dict(pid=77, project=str(build), kind="batch")
            child = dict(pid=79, parent=77, project=str(build), kind="import")
            self.assertTrue(allowed([child, editor], game))
            self.assertTrue(allowed([dict(editor, kind="interactive")], game))
            self.assertFalse(allowed([editor], None))
            self.assertFalse(allowed([editor], build))
            for bad in ([child], [editor, dict(child, parent=88)], [editor, dict(child, project=str(game))],
                        [editor, dict(editor, pid=80)], [dict(editor, kind="unknown")],
                        [dict(editor, project=None)], [dict(editor, project="relative")]):
                self.assertFalse(allowed(bad, game))

    def test_second_slot_does_not_skip_memory_or_stability(self):
        permitted = dict(busy, second_slot=True)
        self.assertIn("low_commit_mib", probe["blockers"](dict(permitted, commit_mib=42), 4096))
        waits = []
        seq = iter([permitted, busy, permitted, permitted, permitted])
        result = probe["observe"](60, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                  stable_seconds=30)
        self.assertEqual((result["status"], result["elapsed_s"]), ("recheck_lease", 60))

    def test_separate_commit_budget_for_shared_editor(self):
        blockers = probe["blockers"]
        other = dict(busy, ram_mib=6658, commit_mib=7510, second_slot=True)
        self.assertEqual(blockers(other, 4096), [])
        other["second_slot_commit_mib"] = 10240
        self.assertEqual(blockers(other, 4096), ["low_commit_mib"])
        self.assertEqual(blockers(dict(other, commit_mib=12000), 4096), [])
        self.assertEqual(blockers(dict(other, commit_mib=12000, ram_mib=3900), 4096), ["low_ram_mib"])
        self.assertEqual(blockers(dict(other, unity=[], second_slot=False), 4096), [])
        self.assertEqual(blockers(dict(other, commit_mib=2560, second_slot_commit_mib=1000), 4096), ["low_commit_mib"])

    def test_partial_or_unknown(self):
        for value in (None, {}, dict(idle, commit_mib=None), dict(idle, unity=None)):
            with self.assertRaises((ValueError, AttributeError)):
                probe["blockers"](value, 4096)
        for kind in ("batch", "interactive", "unknown", "import"):
            self.assertEqual(["unity_present"], probe["blockers"](dict(idle, unity=[{"kind": kind}]), 4096))

    def test_headroom(self):
        for field in ("ram_mib", "commit_mib"):
            self.assertEqual(["low_" + field], probe["blockers"](dict(idle, **{field: 4095}), 4096))

    def test_expiry_is_waiting_not_clear(self):
        waits = []
        result = probe["observe"](120, 4096, lambda: busy, lambda: sum(waits), waits.append)
        self.assertEqual((result["status"], sum(waits), len(waits)), ("waiting", 120, 8))
        with self.assertRaises(ValueError):
            probe["observe"](280, 4096, lambda: busy)

    def test_stability_window_restarts_after_a_memory_drop_or_editor(self):
        for transient in (busy, dict(idle, commit_mib=251)):
            waits = []
            seq = iter([idle, transient, idle, idle, idle])
            result = probe["observe"](90, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                      stable_seconds=30)
            self.assertEqual(result["elapsed_s"], 60)
            self.assertEqual(result["stable_s"], 30)
            self.assertEqual(result["status"], "recheck_lease")

    def test_last_clear_sample_is_not_a_stable_window(self):
        waits = []
        seq = iter([busy, busy, idle])
        result = probe["observe"](30, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                  stable_seconds=30)
        self.assertEqual(result["reasons"], ["stability_pending"])
        self.assertEqual(result["status"], "waiting")
        with self.assertRaises(ValueError):
            probe["observe"](10, 4096, lambda: idle, stable_seconds=30)

    def test_busy_process_avoids_repeated_full_probes_but_expiry_is_fresh(self):
        waits, reads = [], []
        def read():
            reads.append(sum(waits))
            return busy if len(reads) == 1 else dict(busy, commit_mib=251)
        result = probe["observe"](120, 4096, read, lambda: sum(waits), waits.append,
                                  still_busy=lambda entries: bool(entries))
        self.assertEqual(reads, [0, 120])
        self.assertEqual(result["reasons"], ["unity_present", "low_commit_mib"])
        self.assertEqual(result["busy_rechecks"], 7)
        self.assertEqual(result["samples"], 2)

    def test_process_disappearance_always_needs_fresh_memory_and_stability(self):
        waits = []
        seq = iter([busy, dict(idle, ram_mib=300), idle, idle, idle])
        result = probe["observe"](120, 4096, lambda: next(seq), lambda: sum(waits), waits.append,
                                  stable_seconds=30, still_busy=lambda entries: sum(waits) < 30)
        self.assertEqual((result["status"], result["elapsed_s"]), ("recheck_lease", 75))
        self.assertEqual((result["samples"], result["busy_rechecks"]), (5, 1))

    def test_fast_check_is_only_positive_evidence(self):
        check = probe["unity_still_present"]
        with patch.dict("sys.modules", {"psutil": None}):
            self.assertFalse(check(busy["unity"]))
        def process(pid):
            if pid == 42:
                raise OSError("process exited")
            return SimpleNamespace(name=lambda: "Unity.exe" if pid == 77 else "other.exe")
        fake = SimpleNamespace(Process=process, Error=OSError)
        with patch.dict("sys.modules", {"psutil": fake}):
            self.assertFalse(check([{"pid": 42}, {"pid": 73}]))
            self.assertTrue(check([{"pid": 42}, {"pid": 77}]))

    def test_release_requires_lease_recheck(self):
        waits = []
        observations = iter([busy, idle])
        result = probe["observe"](120, 4096, lambda: next(observations), lambda: sum(waits), waits.append)
        self.assertEqual((result["status"], waits), ("recheck_lease", [15]))


if __name__ == "__main__":
    unittest.main()
