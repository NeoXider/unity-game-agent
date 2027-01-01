"""Regression cases for the read-only LogicAtlas QA history summary."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock


tool = runpy.run_path(str(Path(__file__).with_name("qa-cycles.py")))
summary = tool["summarize"]


class SlotSummaryTests(unittest.TestCase):
    def test_waiting_counts_once_and_excludes_launch_probes(self):
        import json
        def event(identifier, status, flags):
            sample = dict(unity=[{"pid": 42}] if "unity_present" in flags else [],
                          status=status, elapsed_s=120, reasons=flags)
            return json.dumps(dict(type="item.completed", item=dict(
                type="command_execution", id=identifier, command="python -B tools/unity-slot.py --wait 120",
                aggregated_output=json.dumps(sample) + "\n" + json.dumps({"unrelated": 5}))))
        a = event("one", "waiting", ["unity_present", "low_ram_mib"])
        b = event("two", "recheck_lease", [])
        c = event("three", "waiting", ["other"])
        result = tool["slot_summary"]([a, a, b, c, "not json", a.replace("item.completed", "item.started")])
        self.assertEqual((result["waiting_probes"], result["recheck_probes"]), (1, 1))
        self.assertEqual(result["elapsed_wait_s"], 120)
        self.assertEqual(result["reasons"]["low_ram_mib"], 1)
        self.assertEqual(result["duplicates"], 1)
        self.assertEqual(result["unmeasured_commands"], 1)
        self.assertNotIn("pid", json.dumps(result))

    def test_unknown_is_not_zero_wait(self):
        with self.assertRaises(ValueError):
            tool["slot_summary"](["missing", "{}"])


class RunWindowTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(id=362, task_id="card", job_id=1707, status="failed", ended=101)
        self.page = dict(since=100, totals={"runs": 1}, runs=[self.row])

    def delta(self):
        return tool["run_delta"](self.page, "card", 360)

    def test_chat_before_cutoff_and_previous_cursor(self):
        self.page["runs"] = [dict(self.row, id=363, ended=99, via="chat"), dict(self.row, id=360)]
        r = self.delta()
        self.assertEqual((r["last_id"], r["excluded_before_since"], r["new_runs"]), (360, 1, []))

    def test_distinct_run_ids_count_retries_but_not_duplicates(self):
        second = dict(self.row, id=364, ended=100, tokens={"input_tokens": 0, "cached_tokens": 99,
                                                        "output_tokens": 14, "reasoning_tokens": 7})
        self.page["runs"] = [second, self.row, dict(second, via="chat")]
        r = self.delta()
        self.assertEqual(r["last_id"], 364)
        a, b = r["new_runs"]
        self.assertIsNone(a["fresh"])
        self.assertEqual((b["fresh"], b["cached"], b["output"]), (0, 99, 14))

    def test_price_provenance_unknowns_and_empty_fails_stay_separate(self):
        empty = dict(self.row, duration_s=0, kind="task_assigned")
        estimated = dict(empty, id=363, price_source="estimate", api_usd=2.15, duration_s=50)
        self.page["runs"] = [estimated, dict(estimated), empty, dict(empty, id=364, tokens={"input_tokens": 0}),
                             dict(estimated, id=365, price_source="receipt", api_usd=0),
                             dict(estimated, id=366, via="chat", api_usd=9),
                             dict(estimated, id=367, api_usd=3, price_source=None),
                             dict(estimated, id=368, api_usd=0.1)]
        groups = self.delta()["by_source"]
        self.assertEqual(groups["task"]["empty_failures"], [362])
        self.assertEqual(groups["task"]["unpriced_runs"], 3)
        self.assertEqual(groups["task"]["priced"], {"estimate": dict(runs=2, api_usd=2.25),
                                                     "receipt": dict(runs=1, api_usd=0)})
        self.assertEqual(groups["chat"]["priced"]["estimate"]["api_usd"], 9)

    def test_price_errors_and_duplicate_price_disagreement(self):
        for price in (-1, float("inf"), True, "0.5"):
            self.page["runs"] = [dict(self.row, api_usd=price, price_source="estimate")]
            with self.assertRaisesRegex(ValueError, "API cost"):
                self.delta()
        self.page["runs"] = [dict(self.row, api_usd=1), dict(self.row, api_usd=2)]
        with self.assertRaisesRegex(ValueError, "conflicting metrics"):
            self.delta()

    def test_chat_costs_are_separate_from_card_work(self):
        chat = dict(self.row, id=380, job_id=1749, kind="chat_unread", via="chat", duration_s=369.758,
                    tokens=dict(input_tokens=107113, cached_tokens=3040573, output_tokens=8686))
        task = dict(self.row, id=378, kind="task_assigned", duration_s=5220.751)
        self.page["runs"] = [chat, task, dict(chat), self.row]
        result = self.delta()
        self.assertEqual(result["last_id"], 380)
        self.assertEqual([r["source"] for r in result["new_runs"]], ["unknown", "task", "chat"])
        self.assertEqual(result["new_runs"][-1]["fresh"], 107113)
        self.assertIsNone(result["new_runs"][1]["fresh"])
        self.assertEqual(result["by_source"]["task"]["duration_s"], 5220.751)
        self.assertEqual(result["by_source"]["chat"]["cached"], 3040573)
        self.assertEqual(result["by_source"]["chat"]["runs"], 1)
        self.assertIsNone(result["by_source"]["unknown"]["duration_s"])

    def test_incomplete_counters_and_duplicate_attribution_are_order_independent(self):
        rows = [self.row, dict(self.row, via="chat"),
                dict(self.row, id=381, kind="chat_unread", tokens=dict(input_tokens=10))]
        self.page["runs"] = rows
        first = self.delta()
        rows.reverse()
        self.assertEqual(first, self.delta())
        self.assertEqual(first["by_source"]["chat"]["runs"], 2)
        self.assertIsNone(first["by_source"]["chat"]["fresh"])
        self.assertNotIn("task", first["by_source"])

    def test_wrong_card_partial_and_conflicts(self):
        with self.assertRaises(ValueError):
            tool["run_delta"](self.page, "another", 360)
        self.page["totals"]["runs"] = 2
        with self.assertRaises(ValueError):
            self.delta()
        self.page["runs"].append(dict(self.row, duration_s=22))
        with self.assertRaises(ValueError):
            self.delta()


def event(minute, kind="task.move", before=None, after=None, **changes):
    if after:
        changes["column"] = dict(before=before, after=after)
    return dict(type=kind, at=f"2026-12-26T08:{minute:02d}:00Z", changes=changes)


def verdict(minute, opened, checked="none", rid=None):
    raw = f"rev=abc open={opened} checked={checked} report [QA](/api/task-files/f_{'a'*32})"
    item = dict(id=rid or str(minute), status="pass" if opened == "none" else "fail", reason=raw)
    return event(minute, "task.qa_verdict", qa_review={"after":item})


class CycleTests(unittest.TestCase):
    def test_compact_history_cannot_hide_a_verdict_or_a_transition(self):
        events = [event(1, after="rd_work"), event(5, before="rd_work", after="rd_qa"),
                  verdict(6, "hud-gap")]
        full = summary(dict(history=events))
        self.assertEqual(full["periods"]["all"]["failed_reviews"], 1)
        self.assertEqual(full["unresolved_ids"], ["hud-gap"])

        for index in (1, 2):
            rows = list(events)
            compact = dict(rows[index])
            compact["fields"] = list(compact.pop("changes"))
            rows[index] = compact
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, "compact history"):
                summary(dict(history=rows))

        without_verdict = summary(dict(history=events[:-1]))
        self.assertEqual(without_verdict["periods"]["all"]["failed_reviews"], 0)
        self.assertEqual(without_verdict["periods"]["all"]["median_elapsed_s"], 240)

    def test_complete_relevant_projection_is_usable_but_partial_page_is_not(self):
        check = verdict(3, "hud-gap")
        check["fields"] = ["qa_review", "attachments"]
        rows = [check]
        self.assertEqual(summary(dict(history=rows))["unresolved_ids"], ["hud-gap"])
        with self.assertRaisesRegex(ValueError, "full card history"):
            summary(dict(history=rows, next_offset=20, total=21))
        with self.assertRaisesRegex(ValueError, "full card history"):
            summary(dict(history=rows, next_offset=None, total=3))

    def test_verdict_without_id_or_status_cannot_be_counted_as_absent(self):
        for key in ("id", "status"):
            check = verdict(3, "hud-gap")
            check["changes"]["qa_review"]["after"].pop(key)
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "QA verdict"):
                summary(dict(history=[check]))

    def test_malformed_pass_cannot_clear_a_finding(self):
        for opened, checked in [("A", "A"), ("none", "blocked,A"), ("none,A", "A")]:
            bad = verdict(2, opened, checked)
            bad["changes"]["qa_review"]["after"]["status"] = "pass"
            with self.assertRaisesRegex(ValueError, "inconsistent QA"):
                summary(dict(history=[verdict(1, "A"), bad]))

    def test_conflicting_review_cannot_clear_a_finding(self):
        for first, last in [("none", "blocked"), ("blocked", "none")]:
            with self.assertRaisesRegex(ValueError, "conflicting duplicate"):
                summary(dict(history=[verdict(1, "id"), verdict(2, first, "id", "r"), verdict(3, last, "id", "r")]))
        result = summary(dict(history=[verdict(1, "A"), verdict(2, "blocked,B", "A")]))
        self.assertEqual(result["unresolved_ids"], ["a", "b"])
        self.assertEqual(result["periods"]["all"]["blocked_reviews"], 1)

    def test_partial_evidence_is_visible_without_granting_a_verdict(self):
        rows = [verdict(1, "fx-08"), verdict(2, "blocked", "FX-08"), verdict(2, "blocked", "FX-08")]
        result = summary(dict(history=rows))
        self.assertEqual(len(result["observations"]), 2)
        last = result["observations"][-1]
        self.assertTrue(last["blocked"])
        self.assertEqual(last["checked"], ["fx-08"])
        self.assertEqual(result["unresolved_ids"], ["fx-08"])
        self.assertEqual(result["periods"]["all"]["rechecked_ids"], [])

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
