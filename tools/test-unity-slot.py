"""Exercise the slot preflight without opening or closing any editor."""
import runpy
import unittest
from pathlib import Path

probe = runpy.run_path(str(Path(__file__).with_name("unity-slot.py")))
idle = dict(unity=[], ram_mib=8192, commit_mib=4096)
busy = dict(idle, unity=[{"pid": 42, "kind": "interactive"}])


class SlotTests(unittest.TestCase):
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

    def test_release_requires_lease_recheck(self):
        waits = []
        observations = iter([busy, idle])
        result = probe["observe"](120, 4096, lambda: next(observations), lambda: sum(waits), waits.append)
        self.assertEqual((result["status"], waits), ("recheck_lease", [15]))


if __name__ == "__main__":
    unittest.main()
