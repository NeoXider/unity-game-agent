import json
from pathlib import Path
import runpy
import tempfile
import unittest

measure = runpy.run_path(str(Path(__file__).with_name("qa-timing.py")))["measure"]


class TimingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.xml = self.root / "result.xml"
        self.data = ('<test-run start-time="2026-01-03 00:00:00Z" end-time="2026-01-03 00:00:10Z" duration="10,25">'
                     '<test-case fullname="Travel" result="Passed" duration="9.543" />'
                     '<test-case fullname="Overlap" result="Skipped" duration="0.03" /></test-run>')
        self.xml.write_text(self.data)
        self.route = self.root / "main"
        self.profile = self.route / "gameview-phone"
        self.profile.mkdir(parents=True)
        for file, sec in [("started", 6), ("ended", 15)]:
            (self.route / (file + ".json")).write_text(json.dumps(
                dict(revision="a"*40, utc=f"2026-01-03T00:00:{sec:02}.0000000Z", error="cancelled")))
        events = [dict(group="reward", type="route-"+kind, utc=f"2026-01-03T00:00:{sec:02}Z")
                  for kind, sec in (("begin", 7), ("end", 12), ("begin", 13))]
        (self.profile / "events.ndjson").write_text("\n".join(map(json.dumps, events)))

    def test_intervals_count_overlapping_gameview_once(self):
        copied = self.root / "copy.xml"
        copied.write_bytes(self.xml.read_bytes())
        result = measure([self.xml, copied, self.route, self.route])
        self.assertEqual(len(result["attempts"]), 2)
        self.assertEqual(result["duplicate_inputs"], 2)
        self.assertEqual(result["covered_s"], 15)
        self.assertEqual(result["nunit_s"], 10.25)
        self.assertEqual(result["interrupted_s"], 9)
        self.assertEqual(result["overlap_s"], 4.25)
        self.assertEqual(result["outside_intervals_s"], 0)
        self.assertEqual(result["outcomes"], {"Passed": 1, "Skipped": 1})
        self.assertNotIn("Overlap", result["timings"]["nunit"])
        self.assertEqual(result["timings"]["gameview"]["gameview-phone/reward"]["median_s"], 5)

    def test_corrupt_or_unfinished_data_cannot_supply_a_duration(self):
        for attr in ("nan", "-20", "73"):
            self.xml.write_text(self.data.replace("10,25", attr))
            with self.assertRaises(ValueError):
                measure([self.xml])
        (self.route / "ended.json").write_text('{"revision":"b","error":null}')
        with self.assertRaises(ValueError):
            measure([self.route])
        (self.route / "ended.json").unlink()
        with self.assertRaises(OSError):
            measure([self.route])


if __name__ == "__main__":
    unittest.main()
