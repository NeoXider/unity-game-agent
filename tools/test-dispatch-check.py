"""Confirm assignment evidence under fallback, holds and incomplete snapshots."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock


tool = runpy.run_path(str(Path(__file__).with_name("dispatch-check.py")))


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.task = dict(id="card", work_type="bug", column="rd_qa", tags=["Unity"], assignee="tester")
        self.profile = dict(agent=dict(id="tester"), design_route_per_task=True,
                            design_route_id="visual", routes=dict(active_id="regular",
                                items=[dict(id="visual", engine="main", model="studio", effort="high")]),
                            queue=dict(next=[]))
        self.job = dict(kind="task_assigned", task_id="card", since="1970-01-01T00:05:00Z",
                        run=dict(id=14, started_at=600, heartbeat_at=654, expires_at=725))
        self.agent = dict(id="tester", state="working", run_state="active", engine="main", model="regular",
                          effort="max", jobs=[self.job])
        self.presence = dict(agents=[self.agent], now=660)
        self.attempt = dict(task_id="card", agent_id="tester", job_id=14, id=48, kind="task_assigned",
                            status="limited", duration_s=26, started=572, model="free")
        self.runs = dict(runs=[self.attempt])

    def inspect(self, intent="functional", job=14):
        return tool["inspect_job"](self.task, self.profile, intent, self.presence, self.runs, job)

    def test_functional_fix_cannot_inherit_design_policy_by_mistake(self):
        self.assertFalse(self.inspect()["flags"])
        for label in ("gf:design", "gf:polish", "gf:final"):
            self.task["tags"] = [label]
            self.assertTrue(self.inspect()["dedicated"])
            self.assertIn("check-design-labels-against-functional-scope", self.inspect()["flags"])
            self.assertIn("verify-design-model-and-effort", self.inspect("polish")["flags"])
        self.agent.update(model="studio", effort="high")
        self.assertFalse(self.inspect("final")["flags"])
        self.task["tags"] = []
        self.assertIn("check-missing-design-route", self.inspect("design")["flags"])

    def test_dedicated_policy_is_conditional_on_the_server(self):
        self.task["tags"] = ["gf:polish"]
        self.profile["design_route_per_task"] = False
        self.assertFalse(self.inspect()["dedicated"])
        self.assertFalse(self.inspect()["flags"])
        self.profile["design_route_per_task"] = True
        self.task["work_type"] = "project"
        self.assertFalse(self.inspect()["dedicated"])
        self.task.update(column="gf_release", work_type="bug", tags=["gf:final", "manual"])
        self.assertIn("held-or-closed", self.inspect()["flags"])

    def test_queued_limited_and_live_are_different(self):
        self.agent["jobs"] = []
        self.profile["queue"]["next"] = [dict(kind="task_assigned", task_id="card",
                                             job_id=14, created=self.job["since"])]
        self.assertEqual(self.inspect()["state"], "queued")
        self.assertEqual(self.inspect()["queue_age_s"], 360)
        self.agent["jobs"] = [self.job]
        self.profile["queue"]["next"] = []
        state = self.inspect()
        self.assertEqual((state["state"], state["model"], state["heartbeat_age_s"]), ("live", "regular", 6))
        self.assertEqual(state["observed_wait_s"], 272)
        self.assertEqual(len(state["attempts"]), 1)
        self.assertEqual(state["attempts"][0]["status"], "limited")
        self.agent["jobs"] = []
        self.assertEqual(self.inspect()["state"], "no-current-lease")

    def test_returned_provider_attempt_is_not_an_unexplained_ordinary_queue(self):
        self.profile["queue"]["next"] = [dict(kind="task_assigned", task_id="card", job_id=14,
                                             created=self.job["since"])]
        self.agent.update(jobs=[], state="waiting", retry_task_id="card", retry=dict(reason="queued"))
        self.task["checklist"] = [dict(text="verified change", done=True)]
        self.attempt.update(reason_code="route_retry", next_action="wait_for_takeover")
        self.runs["runs"].append(dict(self.attempt, job_id=19, id=90, status="done", model="reply"))
        result = self.inspect()
        self.assertEqual((result["state"], result["job_id"], result["queue_age_s"]), ("queued", 14, 360))
        self.assertEqual(result["retry"], {"reason": "queued"})
        self.assertEqual(result["attempts"][0]["next_action"], "wait_for_takeover")
        self.assertIn("queued-after-route-failure", result["flags"])
        self.assertIn("completed-checklist-on-retry", result["flags"])
        self.task["checklist"].append(dict(text="authorized build", done=False))
        self.assertNotIn("completed-checklist-on-retry", self.inspect()["flags"])

        self.agent["retry"] = dict(reason="quota", at=780)
        waiting = self.inspect()
        self.assertEqual(waiting["retry"], {"reason": "quota", "at": 780})
        self.assertNotIn("queued-after-route-failure", waiting["flags"])
        self.agent.update(retry_task_id="other", retry=dict(reason="queued"))
        unrelated = self.inspect()
        self.assertNotIn("retry", unrelated)
        self.assertNotIn("queued-after-route-failure", unrelated["flags"])

    def test_expired_future_wrong_task_and_chat_do_not_prove_start(self):
        self.assertEqual(self.inspect(job=10)["state"], "different-job")
        for t in (550, 630, 725, 726):
            self.presence["now"] = t
            self.assertEqual(self.inspect()["state"], "unconfirmed-lease")
        self.presence["now"] = 660
        self.agent["jobs"] = [dict(self.job, task_id="other"), dict(self.job, kind="dm")]
        self.assertEqual(self.inspect()["state"], "no-current-lease")
        self.agent["jobs"] = [self.job, dict(self.job, run=dict(self.job["run"], id=15))]
        self.assertEqual(self.inspect()["state"], "conflict")

    def test_external_review_owner_and_modes_remain_visible(self):
        self.task.update(external_claim={"id": "lease"}, tags=["blocked"])
        self.agent["run_state"] = "answer_only"
        self.assertEqual(set(self.inspect()["flags"]), {"held-or-closed", "external-claim-at-review",
                                                        "verify-agent-mode"})
        self.task.update(assignee="new")
        with self.assertRaisesRegex(ValueError, "assignment changed"):
            self.inspect()

    def test_active_dispatch_and_policy_are_checked_separately(self):
        self.task["tags"] = ["gf:final"]
        self.agent["active_dispatch"] = dict(engine="main", model="studio", effort="high")
        good = self.inspect("final")
        self.assertFalse(good["flags"])
        self.assertEqual((good["engine"], good["model"], good["effort"]), ("main", "studio", "high"))
        self.agent.update(model="studio", effort="high")
        for key in ("engine", "model", "effort"):
            self.agent["active_dispatch"] = dict(engine="main", model="studio", effort="high")
            self.agent["active_dispatch"][key] = "wrong"
            self.assertIn("verify-design-model-and-effort", self.inspect("final")["flags"])
        self.agent["jobs"].insert(0, dict(self.job, task_id="other"))
        self.assertEqual(self.inspect("final")["state"], "unconfirmed-route")
        self.agent["jobs"] = [dict(self.job, activity="resource_wait")]
        self.assertEqual(self.inspect("final")["state"], "resource-wait")
        self.agent["run_state"] = "stopping"
        self.assertEqual(self.inspect("final")["state"], "held")

    def test_omitted_route_switch_only_known_when_manageable(self):
        del self.profile["design_route_per_task"]
        with self.assertRaisesRegex(ValueError, "unconfirmed design route"):
            self.inspect()
        self.profile["can_manage"] = True
        self.assertFalse(self.inspect()["dedicated"])

    def test_reserved_review_belongs_to_the_reviewer_and_stays_bound(self):
        self.task["qa_review"] = dict(status="reserved", reviewer_id="qa", id="r1")
        with self.assertRaisesRegex(ValueError, "assignment changed"):
            self.inspect()
        self.profile["agent"]["id"] = "qa"
        self.agent["id"] = "qa"
        self.assertEqual(self.inspect()["state"], "unconfirmed-reservation")
        self.job["activity"] = "review"
        self.assertEqual(self.inspect()["reservation"], "r1")
        self.assertEqual(self.inspect()["state"], "live")
        card = {k:v for k,v in self.task.items() if k != "id"}
        later = dict(card, qa_review=dict(card["qa_review"], id="r2"))
        client = Mock()
        client.request.side_effect = [dict(tasks={"card": card}), self.profile, self.runs,
                                      self.presence, dict(tasks={"card": later})]
        with self.assertRaisesRegex(ValueError, "changed while sampling"):
            tool["read_assignment"](client, "card", "functional")

    def test_pending_resource_wait_must_be_this_card(self):
        self.profile["queue"]["next"] = [dict(kind="task_assigned", task_id="card", job_id=14,
                                             created=self.job["since"])]
        for reason in ("resource_wait", "unity_wait", "project_wait"):
            self.agent.update(state="waiting", pending_activity=reason, jobs=[])
            for source in (None, "other", "card"):
                self.agent["pending_task_id"] = source
                result = self.inspect()
                self.assertEqual(result["state"], "resource-wait" if source == "card" else "queued")
                self.assertEqual(result.get("reason"), reason if source == "card" else None)

    def test_machine_wait_codes_before_and_after_lease(self):
        for reason in ("unity_project_wait", "unity_slot_wait", "unity_memory_wait", "unity_check_wait"):
            self.agent.update(state="waiting", jobs=[], pending_task_id="card", pending_activity=reason)
            self.assertEqual(self.inspect()["state"], "resource-wait")
            self.agent.update(jobs=[dict(self.job, activity=reason)], pending_task_id=None)
            row = self.inspect()
            self.assertEqual((row["state"], row["reason"], row["job_id"]), ("resource-wait", reason, 14))
            self.assertEqual(self.inspect(job=16)["state"], "different-job")

    def test_assignment_without_runner_report_is_not_free_or_live(self):
        job = dict(self.job)
        del job["run"]
        self.agent["jobs"] = [job]
        self.assertEqual(self.inspect()["state"], "awaiting-heartbeat")
        job["reply_only"] = True
        self.assertEqual(self.inspect()["state"], "no-current-lease")
        self.agent["jobs"] = [self.job, dict(job, reply_only=False)]
        self.assertEqual(self.inspect()["state"], "conflict")
        self.agent["jobs"] = [self.job, job]
        self.assertEqual(self.inspect()["state"], "live")

    def test_same_card_retry_and_reservation_are_not_a_free_slot(self):
        self.agent.update(jobs=[], state="waiting", retry_task_id="card", retry=dict(reason="checking"))
        self.assertEqual(self.inspect()["state"], "runner-recheck")
        self.agent["retry_task_id"] = "other"
        self.assertEqual(self.inspect()["state"], "no-current-lease")
        self.task.update(qa_review=dict(status="reserved", reviewer_id="tester", id="r1"))
        self.assertEqual(self.inspect()["state"], "reserved")
        self.task.update(qa_review=dict(status="awaiting_reservation"))
        self.assertEqual(self.inspect()["state"], "awaiting-reviewer")
        self.task.update(column="doing", qa_review=dict(status="fail"))
        self.assertEqual(self.inspect()["state"], "no-current-lease")
        self.task["tags"] = ["blocked"]
        self.assertEqual(self.inspect()["state"], "held")

    def test_last_quarter_without_renewal_requires_reconciliation(self):
        self.job["run"].update(started_at=100, heartbeat_at=400, expires_at=700)
        row = self.inspect()
        self.assertEqual((row["state"], row["heartbeat_age_s"]), ("check-heartbeat", 260))
        self.assertNotIn("model", row)
        self.job["run"].update(heartbeat_at=659, expires_at=959)
        self.assertEqual(self.inspect()["state"], "live")

    def test_light_card_waits_for_reviewer_even_while_author_finishes(self):
        self.task.update(column="qa", tags=["ready", "qa-loop"])
        self.assertEqual(self.inspect()["state"], "awaiting-reviewer")
        self.agent["jobs"] = []
        self.assertEqual(self.inspect()["state"], "awaiting-reviewer")
        self.task["tags"].append("blocked")
        self.assertEqual(self.inspect()["state"], "held")

    def test_stale_secondary_lease_behind_reply_is_detected_without_route(self):
        self.agent["jobs"].insert(0, dict(self.job, reply_only=True, run=None))
        self.assertEqual(self.inspect()["state"], "unconfirmed-route")
        self.job["run"].update(started_at=100, heartbeat_at=400, expires_at=700)
        row = self.inspect()
        self.assertEqual(row["state"], "check-heartbeat")
        self.assertNotIn("model", row)

    def test_feature_child_without_a_reservation_reports_the_parent_review(self):
        client = Mock()
        child = dict(self.task, column="qa", parent_id="step", tags=["qa-loop"])
        tree = {"card": child, "step": dict(parent_id="feature", work_type="task"),
                "feature": dict(work_type="feature", column="doing")}
        self.agent["jobs"] = []

        def inspect(board):
            page = dict(tasks=board)
            client.request.side_effect = [page, self.profile, self.runs, self.presence, page]
            return tool["read_assignment"](client, "card", "functional")

        row = inspect(tree)
        self.assertEqual((row["state"], row["feature"]), ("feature-qa", "feature"))
        project_child = dict(tree, step=dict(tree["step"], work_type="process"))
        self.assertEqual(inspect(project_child)["state"], "no-current-lease")
        cycle = dict(tree, step=dict(tree["step"], parent_id="step"))
        self.assertEqual(inspect(cycle)["state"], "no-current-lease")
        child["qa_review"] = dict(id="r1", status="reserved", reviewer_id="tester")
        self.assertEqual(inspect(tree)["state"], "reserved")

    def test_rereads_before_returning_and_omits_prompts(self):
        client = Mock()
        item = dict(self.task)
        item.pop("id")
        first = dict(tasks={"card": item})
        last = dict(tasks={"card": dict(item, labels=["gf:polish"])})
        client.request.side_effect = [first, self.profile, self.runs, self.presence, last]
        with self.assertRaisesRegex(ValueError, "changed while sampling"):
            tool["read_assignment"](client, "card", "functional")
        client.request.side_effect = [first, dict(self.profile, prompt="private"), first]
        planned = tool["read_assignment"](client, "card", "functional", candidate="tester")
        self.assertEqual(planned["state"], "preflight")
        self.assertNotIn("private", str(planned))
        self.assertEqual(client.request.call_args.args, ("/api/tasks?summary=1",))


if __name__ == "__main__":
    unittest.main()
