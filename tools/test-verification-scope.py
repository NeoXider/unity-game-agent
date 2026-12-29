"""Selection tests exercise only the offline planner. No editor or Unity process."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("verification-scope.py")
tool = runpy.run_path(str(SCRIPT))
prepare = tool["prepare"]
scope = tool["scope"]


class VerificationPlan(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tests = ["Tests.Open(1)", "Tests.Open(2)", "Tests.Shop"]
        self.plan = dict(lane="playmode", role="author", revision="a"*40, context="gameA/Win/en/v2",
                         select={k: "new opening behavior" for k in self.tests[:2]})
        self.xml = (b'<test-run result="Passed" total="2">'
                    b'<test-case result="Passed" fullname="Tests.Open(1)"/>'
                    b'<test-case result="Passed" fullname="Tests.Open(2)"/></test-run>')

    def make_receipt(self, key, data):
        file = self.root / "result"
        file.write_bytes(data)
        receipt = self.root / "prior.json"
        receipt.write_text(json.dumps(dict(scope_key=key, evidence=file.name,
                                           sha256=hashlib.sha256(data).hexdigest())))
        return receipt

    def test_exact_leaf_selection_and_xml_contract(self):
        planned = prepare(self.plan, self.tests, queue=self.tests[:2])
        self.assertEqual(scope["focused"](self.xml, planned), self.tests[:2])
        for queue in [[], self.tests, self.tests[:1], self.tests[:1]*2, ["Tests.Open"]]:
            with self.subTest(queue=queue), self.assertRaises(ValueError):
                prepare(self.plan, self.tests, queue=queue)

    def test_reject_silent_expansion_and_invalid_requests(self):
        for change in (dict(select={}), dict(select={"Tests.*": "changed"}),
                       dict(select={self.tests[0]: " "}), dict(select=dict.fromkeys(self.tests, "local fix")),
                       dict(lane="bad"), dict(role="owner"), dict(context=""), dict(revision="a"*7),
                       dict(full={}), dict(all=True)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                prepare(dict(self.plan, **change), self.tests)
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests + self.tests[:1])

    def test_full_requires_separate_decision(self):
        plan = dict(self.plan)
        del plan["select"]
        for trigger in ["significant", "required-final", "owner", "new-sha", "xml-missing"]:
            plan["full"] = dict(trigger=trigger, source="approved scope A", reason="shared save migration")
            if trigger in ("new-sha", "xml-missing"):
                with self.assertRaises(ValueError):
                    prepare(plan, self.tests)
            else:
                self.assertEqual(prepare(plan, self.tests)["playmode_cases"], self.tests)
        plan["full"] = dict(trigger="owner", source="", reason="asked")
        with self.assertRaises(ValueError):
            prepare(plan, self.tests)

    def test_only_same_role_revision_scope_and_environment(self):
        key = prepare(self.plan, self.tests)["scope_key"]
        old = self.make_receipt(key, self.xml)
        report = prepare(self.plan, self.tests, [old])
        self.assertEqual(report["status"], "nothing-to-launch")
        self.assertNotIn("playmode_cases", report)
        for override in [dict(revision="b"*40), dict(context="other"), dict(role="independent"), dict(lane="editmode")]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                prepare(dict(self.plan, **override), self.tests, [old])
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests + ["New"], [old])
        (self.root / "result").write_bytes(self.xml + b" ")
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests, [old])
        bad = self.make_receipt(key, self.xml.replace(b'Passed', b'Failed'))
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests, [bad])

    def test_resume_only_missing_profile_route_pairs(self):
        routes = ["gameview-phone/chest", "gameview-tablet/chest", "gameview-phone/shop"]
        plan = dict(self.plan, lane="gameview", select=dict.fromkeys(routes[:2], "prize pulse"))
        key = prepare(plan, routes)["scope_key"]
        proof = self.make_receipt(key, json.dumps(dict(scope_key=key, verified_routes=routes[:1])).encode())
        pending = prepare(plan, routes, [proof], queue=routes[1:2])
        self.assertEqual(pending["routes"], {"gameview-tablet": ["chest"]})
        self.assertEqual(pending["covered"], routes[:1])
        with self.assertRaises(ValueError):
            prepare(plan, routes, [proof], queue=routes[:2])
        with self.assertRaises(ValueError):
            prepare(plan, routes+["tablet"])
        stale = self.make_receipt(key, json.dumps(dict(scope_key="other", verified_routes=routes[:1])).encode())
        with self.assertRaises(ValueError):
            prepare(plan, routes, [stale])

    def test_cli_stops_on_empty_reuse_ambiguous_or_expanded_queue(self):
        inv, plan, queue = [self.root / s for s in ("catalog.json", "plan.json", "queue.json")]
        inv.write_text(json.dumps(dict(playmode_cases=self.tests)))
        plan.write_text(json.dumps(self.plan))
        def launch(*args):
            return subprocess.run([sys.executable, "-B", SCRIPT, plan, inv, *args], capture_output=True)
        allowed = launch()
        self.assertEqual(allowed.returncode, 0)
        old = self.make_receipt(json.loads(allowed.stdout)["scope_key"], self.xml)
        self.assertEqual(launch("--prior", old).returncode, 3)
        for bad in (None, [], self.tests):
            queue.write_text(json.dumps(bad))
            self.assertEqual(launch("--check-queue", queue).returncode, 2)
        plan.write_text('{"select":{},"select":{}}')
        self.assertIn(b"duplicate key", launch().stderr)


if __name__ == "__main__":
    unittest.main()
