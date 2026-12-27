import json
from pathlib import Path
import runpy
import tempfile
import unittest


tool = runpy.run_path(str(Path(__file__).with_name("recheck-findings.py")))


class RecheckTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.paths = []
        for n in ("a", "b"):
            d = base / n
            d.mkdir()
            path = d / "review.json"
            self.paths.append(path)
            names = ["shop", "refill"]
            doc = dict(revision=n*40, states=[dict(id=x, action="tap", destination=x) for x in names],
                       profiles={"gameview-a": {}, "gameview-b": {}}, captures=[])
            for state in names:
                for profile in doc["profiles"]:
                    stem = state + profile
                    failed = n == "a" and state == "shop" and profile == "gameview-a"
                    for ext in (".png", ".txt"):
                        (d / (stem+ext)).write_text("fixture")
                    doc["captures"].append(dict(state=state, profile=profile, target="gameview",
                        revision=n*40, image=stem+".png", trace=stem+".txt", observed=state,
                        review="fail" if failed else "pass", note="UI-10. overlaps" if failed else "observed",
                        checks=dict.fromkeys(tool["ui"]["DESIGN_CHECKS"], "pass")))
            path.write_text(json.dumps(doc))
        self.doc = doc
        self.key = tool["ui"]["plan_key"](doc)

    def check(self, issue="UI-10"):
        self.paths[-1].write_text(json.dumps(self.doc))
        return tool["compare"](*self.paths, issue, self.key, "b"*40, ["refill"])

    def test_one_failure_rechecks_all_profiles_and_another_screen(self):
        report = self.check()
        self.assertEqual((report["prior"], len(report["comparisons"]), report["errors"]), (1, 4, []))
        self.doc["captures"][-1]["observed"] = "shop"
        failure, = self.check()["errors"]
        self.assertEqual((failure["state"], failure["profile"]), ("refill", "gameview-b"))
        self.assertIn("wrong destination", failure["issues"])

    def test_corrupted_new_note_does_not_confirm_a_recheck(self):
        self.doc["captures"][0]["note"] = "UI-10 ?????? ??????"
        failure, = self.check()["errors"]
        self.assertIn("review note encoding", failure["issues"][0])

    def test_missing_and_reused_evidence(self):
        c = self.doc["captures"][-1]
        c["trace"] = "absent.txt"
        c["image"] = "../a/" + c["image"]
        failure, = self.check()["errors"]
        self.assertIn("missing trace", failure["issues"])
        self.assertIn("reused image path", failure["issues"])

    def test_capture_is_not_a_trace_and_failures_outside_scope_are_visible(self):
        c = self.doc["captures"][0]
        c["trace"] = c["image"]
        self.assertIn("trace is the screenshot", self.check()["errors"][0]["issues"])
        self.doc["captures"][-1]["review"] = "fail"
        self.paths[-1].write_text(json.dumps(self.doc))
        result = tool["compare"](*self.paths, "UI-10", self.key, "b"*40)
        self.assertEqual(len(result["comparisons"]), 2)
        self.assertEqual(len(result["errors"]), 2)

    def test_rejects_partial_scope_stale_revision_and_id_prefix(self):
        with self.assertRaisesRegex(ValueError, "exact ID"):
            self.check("UI-1")
        self.doc["captures"].pop()
        with self.assertRaisesRegex(ValueError, "missing"):
            self.check()
        self.doc["revision"] = "a"*40
        with self.assertRaisesRegex(ValueError, "distinct"):
            self.check()


if __name__ == "__main__":
    unittest.main()
