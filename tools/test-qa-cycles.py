"""Regression cases for the read-only LogicAtlas QA history summary."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock


tool = runpy.run_path(str(Path(__file__).with_name("qa-cycles.py")))
summary = tool["summarize"]


def event(minute, kind="task.move", before=None, after=None, **changes):
    if after:
        changes["column"] = dict(before=before, after=after)
    return dict(type=kind, at=f"2026-12-26T08:{minute:02d}:00Z", changes=changes)


def verdict(minute, opened, checked="none", rid=None):
    raw = f"rev=abc open={opened} checked={checked} report [QA](/api/task-files/f_{'a'*32})"
    item = dict(id=rid or str(minute), status="pass" if opened == "none" else "fail", reason=raw)
    return event(minute, "task.qa_verdict", qa_review={"after":item})


class CycleTests(unittest.TestCase):
    def test_return_is_not_a_verdict_and_release_never_restarts_clock(self):
        release = event(13, "task.qa_release", "rd_qa", "rd_work", qa_review={"before":{"id":"a"}})
        events = [event(0, after="rd_work"), event(9, before="rd_work", after="rd_qa"),
                  release, release, event(14, before="rd_qa", after="rd_work"),
                  event(16, before="rd_work", after="rd_todo"),
                  event(23, before="rd_todo", after="rd_work"),
                  dict(event(31, before="rd_work", after="rd_qa"), reason="rev=abc fixed=UI-1")]
        m = summary(dict(history=events))["periods"]["all"]
        self.assertEqual(m["releases_without_verdict"], 1)
        self.assertEqual(m["returns_without_verdict"], 1)
        self.assertEqual(m["failed_reviews"], 0)
        self.assertEqual(m["deliveries"][-1]["revision"], "abc")
        self.assertEqual(m["median_elapsed_s"], 510)

    def test_split_preserves_prior_failures_and_excludes_blocked_or_unrelated(self):
        ev = [verdict(1,"A,B"), verdict(2,"a","a,b"), verdict(2,"a","a,b"),
              verdict(3,"blocked","a"), verdict(4,"none","other"), verdict(5,"B","a")]
        r = summary(dict(history=ev), "2026-12-26T09:05:00+01:00")
        a,b = r["periods"]["before"], r["periods"]["after"]
        self.assertEqual(a["failed_reviews"], 2)
        self.assertEqual(a["blocked_reviews"], 1)
        self.assertEqual(a["repeat_ids"], ["a"])
        self.assertEqual(a["rechecked_ids"], ["b"])
        self.assertEqual(b["reopened_ids"], ["b"])
        self.assertEqual(b["rechecked_ids"], ["a"])
        self.assertEqual(r["unresolved_ids"], ["b"])

    def test_unknown_start_and_missing_time_do_not_become_zero(self):
        ev = [event(4,before="rd_work",after="rd_qa")]
        self.assertIsNone(summary(dict(history=ev))["periods"]["all"]["median_elapsed_s"])
        self.assertRaises(ValueError, summary, dict(history=ev,history_summary=True))
        self.assertRaises(ValueError, summary, dict(history=ev), "2026-12-26")
        self.assertRaises(ValueError, summary, dict(history=ev+[event(1)]))

    def test_conflict_and_legacy_verdict_never_create_rechecks(self):
        m = event(1,before="rd_qa",after="rd_work")
        m["changes"]["column"]["conflict"] = True
        old = verdict(3,"none","a")
        old["changes"]["qa_review"]["after"]["reason"]="historical general pass"
        r = summary(dict(history=[m,verdict(2,"a"),old]))
        self.assertEqual(r["unresolved_ids"], ["a"])
        self.assertEqual(r["periods"]["all"]["returns_without_verdict"], 0)
        self.assertEqual(r["periods"]["all"]["legacy_passes"], 1)

    def test_work_started_before_rollout_does_not_count_as_wholly_after(self):
        events = [event(1, after="rd_work"), event(12, before="rd_work", after="rd_qa")]
        after = summary(dict(history=events), "2026-12-26T08:10:00Z")["periods"]["after"]
        self.assertEqual(after["median_elapsed_s"], 660)
        self.assertTrue(after["deliveries"][0]["crossed_rollout"])
        self.assertEqual(after["within_period_count"], 0)
        self.assertIsNone(after["within_period_median_s"])

    def test_client_only_reads_one_encoded_history(self):
        client = Mock()
        tool["read_task"](client, "one&another")
        client.request.assert_called_once_with("/api/tasks?history=one%26another")


if __name__ == "__main__":
    unittest.main()
