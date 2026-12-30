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

    def test_archive_survives_unity_reusing_its_callback_path(self):
        selected = prepare(self.plan, self.tests, queue=self.tests[:2])
        xml = self.root / "callback.xml"
        target = self.root / "saved"
        evidence = self.xml.replace(b'total="2"', b'total="2" passed="2" failed="0" skipped="0" inconclusive="0"')
        xml.write_bytes(evidence)
        archive = tool["archive_playmode"]
        result = archive(xml, selected, target)
        self.assertEqual(archive(xml, selected, target), result)
        receipt = Path(result["receipt"])
        self.assertEqual(result["outcome"], "passed")
        xml.write_text('<test-run result="Passed" total="0"/>')
        with self.assertRaisesRegex(ValueError, "no Play Mode"):
            archive(xml, selected, target)
        self.assertEqual(tool["receipt_data"](receipt, selected["scope_key"]), evidence)
        self.assertEqual(prepare(self.plan, self.tests, [receipt])["status"], "nothing-to-launch")
        xml.write_bytes(evidence)
        receipt.write_text("{}")
        with self.assertRaisesRegex(ValueError, "archive collision"):
            archive(xml, selected, target)
        self.assertEqual(receipt.read_text(), "{}")

    def test_archive_does_not_rebind_or_allow_hardlinks(self):
        import os
        archive = tool["archive_playmode"]
        prod = prepare(self.plan, self.tests)
        dest = self.root / "stable"
        raw = self.root / ("PlayMode-" + self.plan["revision"] + ".xml")
        raw.write_bytes(self.xml.replace(b'total="2"', b'total="2" passed="2" failed="0" skipped="0" inconclusive="0"'))
        report = archive(raw, prod, dest)
        target = Path(report["receipt"]).parent / report["evidence"]
        for different in [dict(self.plan, role="independent"), dict(self.plan, revision="b"*40)]:
            changed = prepare(different, self.tests)
            with self.assertRaises(ValueError):
                archive(target, changed, dest)
        with self.assertRaisesRegex(ValueError, "different revision"):
            archive(raw, changed, dest)
        raw.unlink()
        os.link(target, raw)
        with self.assertRaisesRegex(ValueError, "independent of the live"):
            archive(raw, prod, dest)
        alias = self.root / "callback.xml"
        os.link(target, alias)
        with self.assertRaisesRegex(ValueError, "independent of the live"):
            archive(alias, prepare(dict(self.plan, role="independent"), self.tests), dest)

    def test_wrong_platform_mixed_xml_does_not_count(self):
        mixed = self.xml.replace(b'Passed', b'Failed', 2).replace(b'total="2"',
            b'total="2" passed="1" failed="1" skipped="0" inconclusive="0"')
        mixed = mixed.replace(b'run result="Failed"', b'run result="Failed(Child)"')
        mixed = mixed.replace(b'</test-run>', b'<property name="platform" value="EditMode"/></test-run>')
        selection = prepare(self.plan, self.tests)
        path = self.root / "editor.xml"
        path.write_bytes(mixed)
        with self.assertRaisesRegex(ValueError, "wrong test platform"):
            tool["archive_playmode"](path, selection, self.root / "saved")
        receipt = self.make_receipt(selection["scope_key"], mixed)
        with self.assertRaisesRegex(ValueError, "wrong test platform"):
            prepare(self.plan, self.tests, retry=receipt)

    def test_archive_preserves_only_exact_diagnostic_input(self):
        selected = prepare(self.plan, self.tests, queue=self.tests[:2])
        xml = self.root / "callback.xml"
        target = self.root / "saved"
        mixed = self.xml.replace(b'Passed', b'Failed', 2).replace(b'total="2"',
            b'total="2" passed="1" failed="1" skipped="0" inconclusive="0"')
        xml.write_bytes(mixed.replace(b'run result="Failed"', b'run result="Failed(Child)"'))
        result = tool["archive_playmode"](xml, selected, target)
        self.assertEqual(result["outcome"], "diagnostic")
        xml.write_text("incomplete")
        receipt = Path(result["receipt"])
        self.assertEqual(prepare(self.plan, self.tests, retry=receipt)["playmode_cases"], self.tests[:1])
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests, [receipt])
        for value in (b"broken", self.xml.replace(b"Tests.Open(2)", b"Tests.Shop"), self.xml):
            xml.write_bytes(value)
            with self.assertRaises(ValueError):
                tool["archive_playmode"](xml, selected, target)

    def test_candidate_checks_gate_gameview_without_crediting_routes(self):
        routes = ["gameview-phone/intro", "gameview-tab/intro"]
        plan = dict(self.plan, lane="gameview", select={routes[0]: "shipping candidate"},
                    ship_checks=[self.tests[0]])
        preview = prepare(plan, routes)
        self.assertEqual(preview["status"], "needs-ship-proof")
        self.assertNotIn("routes", preview)
        with self.assertRaisesRegex(ValueError, "--ship-proof"):
            prepare(plan, routes, queue=routes[:1])
        receipt, xml = self.root / "receipt.json", self.root / ("PlayMode-" + plan["revision"] + ".xml")
        evidence = self.xml.replace(b'total="2"', b'total="2" passed="2" failed="0" skipped="0" inconclusive="0"')
        xml.write_bytes(evidence)
        proof = dict(scope_key=preview["scope_key"], revision=plan["revision"], role=plan["role"],
                     lane="playmode", evidence=xml.name, sha256=hashlib.sha256(evidence).hexdigest())
        receipt.write_text(json.dumps(proof))
        result = prepare(plan, routes, queue=routes[:1], ship_proof=receipt)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["covered"], [])
        self.assertEqual(result["routes"], {"gameview-phone": ["intro"]})
        self.assertEqual(result["ship_proof"]["cases"], [self.tests[0]])
        for key, bad in (("role", "independent"), ("revision", "b"*40), ("lane", "gameview"),
                         ("evidence", "renamed.xml"), ("sha256", "f"*64), ("scope_key", "stale")):
            receipt.write_text(json.dumps(dict(proof, **{key:bad})))
            with self.subTest(key=key), self.assertRaises(ValueError):
                prepare(plan, routes, queue=routes[:1], ship_proof=receipt)
        changed = dict(plan, ship_checks=[self.tests[2]])
        self.assertNotEqual(prepare(changed, routes)["scope_key"], preview["scope_key"])
        receipt.write_text(json.dumps(dict(proof, scope_key=prepare(changed, routes)["scope_key"])))
        with self.assertRaisesRegex(ValueError, "missing Play Mode"):
            prepare(changed, routes, ship_proof=receipt)
        for data in (b'<test-run result="Passed" total="0"/>', self.xml,
                     evidence.replace(b'/>', b'><failure/></test-case>'),
                     evidence.replace(b'</test-run>', b'<failure/></test-run>'),
                     evidence.replace(b'</test-run>', b'<test-suite result="Failed" site="TearDown"><failure/></test-suite></test-run>'),
                     evidence.replace(b'</test-run>', b'<test-suite result="Skipped" total="0" passed="0"/></test-run>'),
                     evidence.replace(b'</test-run>', b'<test-suite result="Passed" total="1" passed="0"/></test-run>'),
                     evidence.replace(b'</test-run>', b'<property name="platform" value="EditMode"/></test-run>')):
            xml.write_bytes(data)
            receipt.write_text(json.dumps(dict(proof, sha256=hashlib.sha256(data).hexdigest())))
            with self.assertRaises(ValueError):
                prepare(plan, routes, ship_proof=receipt)

    def test_ship_checks_are_explicit_and_preserve_legacy_scope(self):
        baseline = prepare(self.plan, self.tests)
        self.assertEqual(baseline["status"], "ready")
        self.assertNotIn("ship_proof", baseline)
        with self.assertRaisesRegex(ValueError, "GameView"):
            prepare(dict(self.plan, ship_checks=["Tests.Ship"]), self.tests)
        with self.assertRaisesRegex(ValueError, "freeze"):
            prepare(self.plan, self.tests, ship_proof=self.root / "unused")
        for bad in ([], ["a", "a"], "a", [""]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prepare(dict(self.plan, lane="gameview", ship_checks=bad), ["gameview-phone/home"])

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

    def test_scoped_pilot_precedes_broad_work_and_keeps_scope(self):
        plan = dict(self.plan, first=self.tests[:1])
        run = prepare(plan, self.tests, queue=self.tests[:1])
        self.assertEqual(run["playmode_cases"], self.tests[:1])
        self.assertEqual(run["deferred"], self.tests[1:2])
        with self.assertRaises(ValueError):
            prepare(plan, self.tests, queue=self.tests[:2])
        receipt = self.make_receipt(run["scope_key"], (
            '<test-run result="Passed" total="1"><test-case fullname="Tests.Open(1)" result="Passed"/></test-run>'
        ).encode())
        later = prepare(plan, self.tests, [receipt])
        self.assertEqual(later["playmode_cases"], self.tests[1:2])
        self.assertNotIn("deferred", later)
        for wrong in ([], self.tests, self.tests[:2], self.tests[2:]):
            with self.assertRaises(ValueError):
                prepare(dict(self.plan, first=wrong), self.tests)
        del plan["select"]
        plan["full"] = dict(trigger="required-final", source="owner", reason="locked release")
        with self.assertRaises(ValueError):
            prepare(plan, self.tests)

    def test_gameview_pilot_is_an_exact_profile_and_route(self):
        phone, tablet = "gameview-1/win", "gameview-2/win"
        inventory = [phone, tablet, "gameview-2/store"]
        plan = dict(self.plan, lane="gameview", select={phone: "light", tablet: "scale"}, first=[tablet])
        r = prepare(plan, inventory)
        self.assertEqual(r["routes"], {"gameview-2": ["win"]})
        good = self.make_receipt(r["scope_key"], json.dumps(
            dict(scope_key=r["scope_key"], verified_routes=[tablet])).encode())
        self.assertEqual(prepare(plan, inventory, [good])["routes"], {"gameview-1": ["win"]})
        with self.assertRaises(ValueError):
            prepare(plan, inventory, retry=good)

    def test_mixed_xml_is_a_retry_filter_and_never_accepted_by_the_verdict(self):
        key = prepare(self.plan, self.tests)["scope_key"]
        mixed = (b'<test-run result="Skipped:Ignored" total="2" passed="1" skipped="1">'
                 b'<test-case result="Passed" fullname="Tests.Open(1)"/>'
                 b'<test-case result="Skipped" fullname="Tests.Open(2)"/></test-run>')
        path = self.make_receipt(key, mixed)
        result = prepare(self.plan, self.tests, retry=path, queue=self.tests[1:2])
        self.assertTrue(result["diagnostic_retry"])
        self.assertEqual(result["playmode_cases"], self.tests[1:2])
        with self.assertRaises(ValueError):
            scope["passed"](mixed, named=True)
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests, [path])
        with self.assertRaises(ValueError):
            prepare(self.plan, self.tests, retry=path, queue=self.tests[:2])
        with self.assertRaises(ValueError):
            prepare(dict(self.plan, role="independent"), self.tests, retry=path)
        with self.assertRaises(ValueError):
            prepare(dict(self.plan, revision="b"*40), self.tests, retry=path)
        full = dict(self.plan, full=dict(trigger="required-final", reason="coverage", source="owner"))
        del full["select"]
        with self.assertRaises(ValueError):
            prepare(full, self.tests, retry=path)
        failed = (mixed.replace(b"Skipped:Ignored", b"Failed(Child)").replace(b"Skipped", b"Failed")
                  .replace(b"skipped", b"failed"))
        self.assertEqual(prepare(self.plan, self.tests, retry=self.make_receipt(key, failed))["playmode_cases"],
                         self.tests[1:2])
        for bad in (failed.replace(b'failed="1"', b'failed="0"'),
                    failed.replace(b'Open(2)', b'Open(1)'), failed.replace(b'Open(1)', b'Shop'),
                    failed.replace(b'Failed(Child)', b'Failed(Parent)'),
                    failed.replace(b'<test-run ', b'<test-run site="SetUp" '),
                    failed[:-3], self.xml):
            with self.assertRaises(ValueError):
                prepare(self.plan, self.tests, retry=self.make_receipt(key, bad))

    def test_preflight_validates_only_the_current_batch_and_never_echoes_values(self):
        plan = dict(self.plan, requires_env={self.tests[1]: ["CAPTURE_PATH"]})
        from unittest.mock import patch
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaisesRegex(ValueError, "CAPTURE_PATH"):
                prepare(plan, self.tests, queue=self.tests[:2])
            take = prepare(dict(plan, first=[self.tests[0]]), self.tests, queue=self.tests[:1])
            self.assertEqual(take["playmode_cases"], self.tests[:1])
        with patch.dict("os.environ", CAPTURE_PATH="fixture-example"):
            take = prepare(plan, self.tests, queue=self.tests[:2])
            self.assertNotIn("fixture-example", json.dumps(take))
        with self.assertRaises(ValueError):
            prepare(dict(self.plan, requires_env={self.tests[2]: ["FOO"]}), self.tests)

    def test_timing_records_do_not_supply_coverage(self):
        f = self.root / "time.json"
        f.write_text(json.dumps(dict(schema=1, timings=dict(nunit={self.tests[1]: {"median_s": 111}}))))
        report = prepare(self.plan, self.tests, timings=f)
        self.assertEqual(report["estimate"]["known_median_sum_s"], 111)
        self.assertEqual(report["estimate"]["unknown"], 1)
        self.assertEqual(report["playmode_cases"], self.tests[:2])
        self.assertEqual(report["covered"], [])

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
