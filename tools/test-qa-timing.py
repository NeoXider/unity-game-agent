import json
from pathlib import Path
import runpy
import tempfile
import unittest

tools = runpy.run_path(str(Path(__file__).with_name("qa-timing.py")))
measure, progress = tools["measure"], tools["progress"]


class ProgressTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.queue = self.folder / "queue.json"
        self.queue.write_text(json.dumps(["gameview-a/reward", "gameview-a/home", "gameview-b/reward"]))
        self.start = self.folder / "started.json"
        self.start.write_text(json.dumps(dict(revision="a"*40,utc=self.utc(0))))
        self.log = self.folder / "gameview-a/events.ndjson"
        self.log.parent.mkdir()
        self.base = self.line(1,1,"route-begin") + self.line(3,2,"route-end")

    @staticmethod
    def utc(t):
        return f"2026-03-01T10:00:{t:02}Z"

    def line(self,t,n,kind,group="reward",**fields):
        return json.dumps(dict(utc=self.utc(t),seq=n,type=kind,group=group,**fields)) + "\n"

    def read(self):
        return progress(self.folder,self.queue,"a"*40)

    def test_null_outer_error_does_not_clear_failed_or_truncated_routes(self):
        (self.folder/"ended.json").write_text(json.dumps(dict(revision="a"*40,utc=self.utc(7),error=None)))
        self.log.write_text(self.base)
        self.assertEqual(self.read()["batch"],"ended")
        self.assertEqual(measure([self.folder])["interrupted_s"],0)
        prefix=self.base+self.line(4,3,"route-begin","home")
        for ending in ("",self.line(5,4,"route-failure","home"),
                       self.line(5,4,"console-error","home")+self.line(6,5,"route-end","home")):
            self.log.write_text(prefix+ending)
            result=measure([self.folder])
            self.assertEqual(result["interrupted_s"],7)
            self.assertEqual(list(result["timings"]["gameview"]),["gameview-a/reward"])
            self.assertEqual(self.read()["batch"],"interrupted")
            if ending:
                self.assertEqual(self.read()["faulted_routes"],["gameview-a/home"])

    def test_associate_late_failures_and_reject_errors_after_finish(self):
        (self.folder/"ended.json").write_text(json.dumps(dict(revision="a"*40,utc=self.utc(7),error=None)))
        prefix=self.base+self.line(4,3,"route-begin","home")
        self.log.write_text(prefix+self.line(5,4,"route-failure")+self.line(6,5,"route-end","home"))
        result=measure([self.folder])
        self.assertEqual(list(result["timings"]["gameview"]),["gameview-a/home"])
        self.assertEqual(result["interrupted_s"],7)
        self.log.write_text(prefix+self.line(8,4,"route-failure"))
        with self.assertRaises(ValueError):
            measure([self.folder])

    def test_conflicting_copy_of_same_batch_is_invalid(self):
        import shutil
        (self.folder/"ended.json").write_text(json.dumps(dict(revision="a"*40,utc=self.utc(7),error=None)))
        self.log.write_text(self.base)
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp)/"copy"
            shutil.copytree(self.folder,copy)
            self.assertEqual(measure([self.folder,copy])["duplicate_inputs"],1)
            (copy/"gameview-a/events.ndjson").write_text(self.base+self.line(4,3,"route-failure","home"))
            with self.assertRaisesRegex(ValueError,"different route logs"):
                measure([self.folder,copy])

    def test_partial_tail_repeats_and_inflight_do_not_count_as_verdicts(self):
        self.log.write_text(self.base+self.line(4,3,"route-begin")+self.line(5,4,"route-end")+
                            self.line(6,5,"route-begin","home")+self.line(7,6,"console-error","home")+'{"seq":')
        result=self.read()
        self.assertTrue(result["observation_only"])
        self.assertNotIn("timings",result)
        self.assertEqual((result["batch"],result["routes_with_end"],result["repeats"]),("open",1,1))
        self.assertEqual(result["open_routes"],["gameview-a/home"])
        self.assertEqual((result["partial_logs"],result["unseen"],result["fault_events"]),(1,1,1))
        self.assertEqual(result["route_union_s"],3)
        with self.assertRaises(OSError):
            measure([self.folder])

    def test_ambiguous_metadata_is_rejected(self):
        for name, bad in [
                ("started.json", '{"revision":"'+'b'*40+'","revision":"'+'a'*40+'","utc":"'+self.utc(0)+'"}'),
                ("ended.json", '{"revision":"'+'a'*40+'","error":"cancelled","error":null,"utc":"'+self.utc(4)+'"}'),
                ("gameview-a/events.ndjson", self.base.replace('"seq": 1','"seq": 0, "seq": 1'))]:
            p = self.folder / name
            before = p.read_bytes() if p.exists() else None
            p.write_text(bad)
            try:
                with self.subTest(name=name), self.assertRaisesRegex(ValueError,"duplicate timing field"):
                    self.read()
            finally:
                if before is None:
                    p.unlink()
                else:
                    p.write_bytes(before)

    def test_incomplete_repeat_counts_as_a_restart_and_stays_open(self):
        self.log.write_text(self.base+self.line(5,3,"route-begin"))
        result=self.read()
        self.assertEqual((result["routes_with_end"],result["repeats"],result["route_union_s"]),(1,1,2))
        self.assertEqual(result["open_routes"],["gameview-a/reward"])

    def test_overlapping_profiles_and_interruption(self):
        other=self.folder/"gameview-b/events.ndjson"
        other.parent.mkdir()
        self.log.write_text(self.base)
        other.write_text(self.line(2,1,"route-begin")+self.line(4,2,"route-end"))
        (self.folder/"ended.json").write_text(json.dumps(dict(revision="a"*40,utc=self.utc(4),error="stopped")))
        result=self.read()
        self.assertEqual(result["batch"],"interrupted")
        self.assertEqual(result["longest_routes_s"],{"reward":4})
        self.assertEqual(result["route_union_s"],3)

    def test_mixed_logs_unknown_groups_and_bad_boundaries(self):
        for bad in (self.line(3,3,"route-end"), self.line(1,4,"route-begin"),
                    self.line(3,2,"route-begin"), self.line(3,4,"route-begin","missing"),
                    self.line(3,4,"capture",revision="b"*40), self.line(4,4,"capture",profile="gameview-b"),
                    self.line(3,5,"route-begin") + self.line(4,6,"route-begin")):
            self.log.write_text(self.base+bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.read()
        self.log.write_text(self.base)
        with self.assertRaises(ValueError):
            progress(self.folder,self.queue,"b"*40)
        self.queue.write_text(json.dumps(["gameview-a/home"]*2))
        with self.assertRaises(ValueError):
            self.read()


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
