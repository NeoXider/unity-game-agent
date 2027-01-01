"""Selection tests exercise only the offline planner. No editor or Unity process."""
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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
                proposed=prepare(plan, self.tests)
                self.assertEqual(proposed["status"],"needs-scope-decision")
                self.assertNotIn("playmode_cases", proposed)
                with self.assertRaisesRegex(ValueError,"scope decision"):
                    prepare(plan,self.tests,queue=self.tests)
                plan["full"]["selection_key"]=proposed["decision"]["selection_key"]
                extra={"significant":dict(systems=["economy","progress"]),
                       "owner":dict(request="Run every Play Mode test"),
                       "required-final":dict(stable=True,requirement="Release rule 7 requires every Play Mode test")}
                plan["full"].update(extra[trigger])
                self.assertEqual(prepare(plan, self.tests,queue=self.tests)["playmode_cases"], self.tests)
                with self.assertRaisesRegex(ValueError,"another selection"):
                    prepare(dict(plan,role="independent"),self.tests)
        plan["full"] = dict(trigger="owner", source="", reason="asked")
        with self.assertRaises(ValueError):
            prepare(plan, self.tests)

    def test_broad_selection_needs_evidence_but_a_focused_delta_is_ready(self):
        cases=[f"Game.Check{i}" for i in range(27)]
        plan=dict(self.plan,select=dict.fromkeys(cases[:21],"Final candidate"))
        proposal=prepare(plan,cases)
        self.assertEqual(proposal["decision"]["cause"],"one-reason-majority")
        self.assertNotIn("playmode_cases", proposal)
        with self.assertRaisesRegex(ValueError,"scope decision"):
            prepare(plan,cases,queue=cases[:21])
        small=dict(plan,select={cases[20]:"failed contact"})
        self.assertEqual(prepare(small,cases)["playmode_cases"],cases[20:21])
        plan["broad"]=dict(trigger="required-final",source="Release checklist 3",
                           reason="Proof for candidate",stable=True,
                           requirement="Named release scenarios on the candidate",
                           selection_key=proposal["decision"]["selection_key"])
        self.assertEqual(len(prepare(plan,cases)["playmode_cases"]),21)
        with self.assertRaisesRegex(ValueError,"another selection"):
            prepare(dict(plan,revision="c"*40),cases)
        with self.assertRaisesRegex(ValueError,"another selection"):
            prepare(dict(plan,select=dict.fromkeys(cases[:19],"Final candidate")),cases)
        with self.assertRaisesRegex(ValueError,"mandatory complete"):
            prepare(dict(plan,broad=dict(plan["broad"],stable=False)),cases)
        plan["broad"]=dict(trigger="significant",source="git diff",reason="save change",
                           systems=["Shop","shop"],selection_key=proposal["decision"]["selection_key"])
        with self.assertRaisesRegex(ValueError,"separate affected"):
            prepare(plan,cases)

    def test_automatic_history_skips_same_context_and_leaves_new_work(self):
        archive=tool["archive_playmode"]
        planfile=self.root/"raw/plan.json"
        planfile.parent.mkdir()
        choice=prepare(self.plan,self.tests)
        raw=self.xml.replace(b'total="2"', b'total="2" passed="2" failed="0" skipped="0" inconclusive="0"')
        path=self.root/"callback.xml"
        path.write_bytes(raw)
        saved=archive(path,choice,self.root/"archives/raw")
        replay=prepare(self.plan,self.tests,history_plan=planfile)
        self.assertEqual((replay["status"],replay["archive_receipts"]),("nothing-to-launch",1))
        self.assertNotIn("playmode_cases",replay)
        with self.assertRaisesRegex(ValueError,"resolved queue differs"):
            prepare(self.plan,self.tests,queue=self.tests[:2],history_plan=planfile)
        delta=dict(self.plan,select={self.tests[1]:"opened before",self.tests[2]:"new shop"})
        self.assertEqual(prepare(delta,self.tests,history_plan=planfile)["playmode_cases"],[self.tests[2]])
        for fields in (dict(role="independent"),dict(revision="b"*40),dict(context="different")):
            self.assertEqual(prepare(dict(self.plan,**fields),self.tests,history_plan=planfile)["covered"],[])
        callback=self.root/"shop.xml"
        callback.write_bytes(raw.replace(b'Tests.Open(1)',b'Tests.Shop').replace(
            b'<test-case result="Passed" fullname="Tests.Open(2)"/>',b'').replace(b'="2"',b'="1"'))
        selected=prepare(delta,self.tests,queue=[self.tests[2]],history_plan=planfile,archive_xml=callback)
        self.assertEqual(selected["playmode_cases"],[self.tests[2]])
        archive(callback,selected,self.root/"archives/raw")
        again=prepare(delta,self.tests,queue=[self.tests[2]],history_plan=planfile,archive_xml=callback)
        self.assertEqual(again["playmode_cases"],[self.tests[2]])
        self.assertEqual(prepare(delta,self.tests,history_plan=planfile)["status"],"nothing-to-launch")
        prev=Path(saved["receipt"])
        prev.with_name(saved["evidence"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"invalid archived"):
            prepare(self.plan,self.tests,history_plan=planfile)

    def test_new_failure_is_preserved_and_reopens_only_its_case(self):
        planfile=self.root/"plan.json"
        selected=prepare(self.plan,self.tests)
        raw=self.xml.replace(b'total="2"', b'total="2" passed="2" failed="0" skipped="0" inconclusive="0"')
        path=self.root/"callback.xml"
        path.write_bytes(raw)
        dest=self.root/"archives"
        tool["archive_playmode"](path,selected,dest)
        self.assertEqual(prepare(self.plan,self.tests,history_plan=planfile)["status"],"nothing-to-launch")
        path.write_text('<test-run result="Failed" total="1" failed="1" passed="0">'
                        '<test-case fullname="Tests.Open(1)" result="Failed"/></test-run>')
        attempt=prepare(self.plan,self.tests,queue=self.tests[:1],history_plan=planfile,archive_xml=path)
        self.assertEqual(attempt["status"],"archive-only")
        self.assertEqual(tool["archive_playmode"](path,attempt,dest)["outcome"],"diagnostic")
        remaining=prepare(self.plan,self.tests,history_plan=planfile)
        self.assertEqual(remaining["playmode_cases"],self.tests[:1])
        self.assertEqual(remaining["reopened"],self.tests[:1])
        self.assertEqual(remaining["covered"],self.tests[1:2])

    def test_explicit_receipt_cannot_contradict_its_key_or_group_failure(self):
        key=prepare(self.plan,self.tests)["scope_key"]
        for field, value in (("role","independent"),("revision","b"*40),("lane","editmode"),("outcome","diagnostic")):
            receipt=self.make_receipt(key,self.xml)
            record=json.loads(receipt.read_bytes())
            record[field]=value
            receipt.write_text(json.dumps(record))
            with self.subTest(field=field), self.assertRaises(ValueError):
                prepare(self.plan,self.tests,[receipt])
        failed=self.xml.replace(b'</test-run>',b'<test-suite result="Failed" site="TearDown"/></test-run>')
        with self.assertRaises(ValueError):
            prepare(self.plan,self.tests,[self.make_receipt(key,failed)])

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

    def gameview_receipt(self, label, key, *, outcome="passed", **results):
        evidence = self.root / (label + "-review.json")
        raw = json.dumps(dict(scope_key=key, **results)).encode()
        evidence.write_bytes(raw)
        receipt = self.root / (label + "-receipt.json")
        receipt.write_text(json.dumps(dict(scope_key=key, evidence=evidence.name,
                                           sha256=hashlib.sha256(raw).hexdigest(), outcome=outcome)))
        return receipt

    def test_gameview_late_failure_reopens_only_its_profile(self):
        phone = "gameview-phone/battle-ticket-count"
        tablet = "gameview-tablet/battle-ticket-count"
        inventory = [phone, tablet, "gameview-tablet/settings"]
        plan = dict(self.plan, lane="gameview", select={phone: "match HUD", tablet: "tablet clearance"})
        key = prepare(plan, inventory)["scope_key"]
        old = self.gameview_receipt("old", key, verified_routes=[phone, tablet])
        self.assertEqual(prepare(plan, inventory, [old])["status"], "nothing-to-launch")
        failed = self.gameview_receipt("failed", key, outcome="diagnostic",
                                       started_utc="2026-12-31T12:00:00Z", ended_utc="2026-12-31T12:05:00Z",
                                       verified_routes=[], failed_routes=[tablet])
        for receipts in ([old, failed], [failed, old]):
            reopened = prepare(plan, inventory, receipts, queue=[tablet])
            self.assertEqual(reopened["routes"], {"gameview-tablet": ["battle-ticket-count"]})
            self.assertEqual(reopened["covered"], [phone])
            self.assertEqual(reopened["reopened"], [tablet])
        phone_only = prepare(dict(plan, select={phone: "match HUD"}), inventory, [old, failed])
        self.assertEqual(phone_only["unresolved_routes"], [tablet])
        self.assertEqual(phone_only["status"], "nothing-to-launch")
        legacy = self.gameview_receipt("legacy", key, started_utc="2026-12-31T12:07:00Z",
                                       verified_routes=[tablet])
        self.assertEqual(prepare(plan, inventory, [old, legacy])["covered"], [phone, tablet])
        self.assertEqual(prepare(plan, inventory, [old, failed, legacy])["reopened"], [tablet])
        for start, status in (("2026-12-31T12:04:59Z", "ready"),
                              ("2026-12-31T12:05:00Z", "ready"),
                              ("2026-12-31T12:05:01Z", "nothing-to-launch")):
            newer = self.gameview_receipt("recheck", key, started_utc=start,
                                          ended_utc="2026-12-31T12:06:00Z", verified_routes=[tablet])
            resolved = prepare(plan, inventory, [newer, failed, old])
            self.assertEqual(resolved["status"], status)

    def test_gameview_diagnostic_receipts_require_consistent_results(self):
        route, phone = "gameview-tablet/chest", "gameview-phone/chest"
        inventory = [route, phone, "gameview-tablet/settings"]
        plan = dict(self.plan, lane="gameview", select={route: "tablet animation", phone: "phone animation"})
        key = prepare(plan, inventory)["scope_key"]
        valid = dict(outcome="diagnostic", verified_routes=[], failed_routes=[route],
                     started_utc="2026-12-31T12:00:00Z", ended_utc="2026-12-31T12:05:00Z")
        for change in (dict(verified_routes=[route]), dict(failed_routes=["gameview-tv/chest"]),
                       dict(ended_utc="2026-12-31T11:59:00Z"), dict(ended_utc=None),
                       dict(started_utc="2026-12-31T12:00:00"), dict(outcome="passed"),
                       dict(failed_routes=[]), dict(failed_routes=[route, route])):
            invalid = self.gameview_receipt("invalid", key, **dict(valid, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                prepare(plan, inventory, [invalid])
        mixed = self.gameview_receipt("mixed", key, **dict(valid, verified_routes=[phone]))
        resumed = prepare(plan, inventory, [mixed], queue=[route])
        self.assertEqual(resumed["reopened"], [route])
        self.assertEqual(resumed["covered"], [phone])

    def test_gameview_archive_resumes_only_incomplete_or_failed_routes(self):
        phone = "gameview-phone/chest"
        tablet = "gameview-tablet/chest"
        cutout = "gameview-cutout/chest"
        inventory = [phone, tablet, cutout, "gameview-phone/settings"]
        plan = dict(self.plan, lane="gameview", select={phone: "reward motion", tablet: "scale",
                                                        cutout: "safe area"})
        planfile = self.root / "plan.json"
        catalog = self.root / "inventory.json"
        queue = self.root / "queue.json"
        dispatch = self.root / "dispatch.json"
        manifest = self.root / "review.json"
        for path, data in ((planfile, plan), (catalog, inventory), (queue, [phone, tablet, cutout])):
            path.write_text(json.dumps(data), encoding="utf-8")
        command = [sys.executable, "-B", str(SCRIPT), str(planfile), str(catalog)]

        def cli(*args):
            return subprocess.run(command + list(map(str, args)), text=True, capture_output=True)

        def save_review(passed, failed, check, start):
            end = start + timedelta(seconds=1)
            manifest.write_text(json.dumps(dict(scope_key=key, dispatch_id=check["dispatch_id"],
                                                verified_routes=passed, failed_routes=failed,
                                                started_utc=start.isoformat(), ended_utc=end.isoformat())),
                                encoding="utf-8")
            return end

        before = cli("--check-queue", queue)
        self.assertEqual(before.returncode, 0, before.stderr)
        dispatch.write_text(before.stdout, encoding="utf-8")
        check = json.loads(before.stdout)
        key = check["scope_key"]
        start = datetime.fromisoformat(check["checked_at_utc"]) + timedelta(seconds=1)
        end = save_review([phone], [tablet], check, start)
        args = ("--archive-gameview", manifest, "--dispatch-report", dispatch,
                "--archive-dir", self.root / "archives")
        preview = cli()
        dispatch.write_text(preview.stdout, encoding="utf-8")
        self.assertIn("checked GameView dispatch", cli(*args).stderr)
        altered = dict(check, routes={"gameview-phone": ["chest"]})
        dispatch.write_text(json.dumps(altered), encoding="utf-8")
        self.assertIn("checked GameView dispatch", cli(*args).stderr)
        dispatch.write_text(before.stdout, encoding="utf-8")
        save_review([inventory[-1]], [], check, start)
        self.assertIn("outside the checked dispatch", cli(*args).stderr)
        another_check = json.loads(cli("--check-queue", queue).stdout)
        other_start = datetime.fromisoformat(another_check["checked_at_utc"]) + timedelta(seconds=1)
        save_review([phone], [], another_check, other_start)
        self.assertIn("does not match the checked dispatch", cli(*args).stderr)
        save_review([phone], [], check, start - timedelta(seconds=2))
        self.assertIn("does not match the checked dispatch", cli(*args).stderr)
        save_review([phone], [], check, start)
        without_end = json.loads(manifest.read_text(encoding="utf-8"))
        del without_end["ended_utc"]
        manifest.write_text(json.dumps(without_end), encoding="utf-8")
        self.assertIn("does not match the checked dispatch", cli(*args).stderr)
        self.assertFalse((self.root / "archives").exists())
        save_review([phone], [tablet], check, start)
        saved = cli(*args)
        self.assertEqual(saved.returncode, 1, saved.stderr)
        first = json.loads(saved.stdout)
        self.assertEqual(first["pending_routes"], [cutout, tablet])
        self.assertEqual(cli(*args).stdout, saved.stdout)
        self.assertTrue(Path(first["receipt"]).is_file())
        save_review([phone, tablet], [], check, start)
        self.assertIn("archive collision", cli(*args).stderr)
        manifest.unlink()
        resumed = cli()
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        result = json.loads(resumed.stdout)
        self.assertEqual(result["covered"], [phone])
        self.assertEqual(result["reopened"], [tablet])
        self.assertEqual(result["routes"], {"gameview-tablet": ["chest"], "gameview-cutout": ["chest"]})

        isolated = cli("--check-queue", queue)
        self.assertEqual(isolated.returncode, 2)
        self.assertIn("extra", isolated.stderr)
        queue.write_text(json.dumps([tablet, cutout]), encoding="utf-8")
        later = cli("--check-queue", queue)
        self.assertEqual(later.returncode, 0, later.stderr)
        dispatch.write_text(later.stdout, encoding="utf-8")
        retry = json.loads(later.stdout)
        retry_start = max(datetime.fromisoformat(retry["checked_at_utc"]), end) + timedelta(seconds=1)
        save_review([tablet, cutout], [], retry, retry_start)
        self.assertEqual(cli(*args).returncode, 0)
        self.assertEqual(json.loads(cli().stdout)["status"], "nothing-to-launch")

        saved_manifest = Path(first["receipt"]).with_name(first["evidence"])
        saved_manifest.write_text("{}", encoding="utf-8")
        damaged = cli()
        self.assertEqual(damaged.returncode, 2)
        self.assertIn("invalid archived GameView receipt", damaged.stderr)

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

    def test_paired_gameview_requires_an_interactive_pid_only_at_dispatch(self):
        import os
        from unittest.mock import Mock, patch
        routes = ["gameview-phone/chest", "gameview-tablet/level"]
        plan = dict(self.plan, lane="gameview", select={routes[0]: "verify reward layout"})
        dispatch = tool["check_live_queue"]
        result = prepare(plan, routes, queue=routes[:1])
        with patch.dict(os.environ, {"LA_GAMEVIEW_REVISION": "pending"}), patch.object(sys, "platform", "win32"):
            dispatch(result, None, None)
            dispatch(dict(result, status="nothing-to-launch"), [], None)
            dispatch(prepare(self.plan, self.tests), self.tests[:2], None)
            with self.assertRaisesRegex(ValueError, "--gameview-pid"):
                dispatch(result, routes[:1], None)
            with self.assertRaisesRegex(ValueError, "only for"):
                dispatch(prepare(self.plan, self.tests), self.tests[:2], 45)
            with patch.object(runpy, "run_path", return_value={"gameview_editor": lambda p, d: {"pid": p}}):
                dispatch(result, routes[:1], 45)
                self.assertEqual(result["editor"], {"pid": 45})
                self.assertEqual(result["routes"], {"gameview-phone": ["chest"]})
            with patch.object(runpy, "run_path", return_value={"gameview_editor": Mock(
                    side_effect=ValueError("GameView requires an interactive Editor"))}):
                with self.assertRaisesRegex(ValueError, "interactive"):
                    dispatch(result, routes[:1], 45)
        with patch.dict(os.environ, {"LA_GAMEVIEW_REVIEW": "active"}, clear=True), patch.object(sys, "platform", "win32"):
            with self.assertRaisesRegex(ValueError, "--gameview-pid"):
                dispatch(result, routes[:1], None)
        with patch.dict(os.environ, {}, clear=True):
            dispatch(result, routes[:1], None)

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

    @patch.dict("os.environ", {"GIT_CONFIG_COUNT": "0"})
    def test_release_gameview_checks_the_committed_source_before_using_the_editor(self):
        from unittest.mock import Mock

        git = ["git", "-C", str(self.root), "-c", "user.name=Fixture",
               "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false"]
        settings = self.root / "ProjectSettings" / "EditorSettings.asset"
        settings.parent.mkdir()
        settings.write_text("m_EnterPlayModeOptions: 0\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "ProjectSettings"], ["commit", "-qm", "Fixture"]):
            subprocess.check_output(git + args)
        revision = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
        result = dict(lane="gameview", status="ready", revision=revision, ship_proof={"cases": ["Ship"]})
        queue = ["gameview-tablet/battle"]
        editor = Mock(return_value={"pid": 45})
        dispatch = tool["check_live_queue"]
        with patch.object(Path, "cwd", return_value=self.root), patch.object(
                runpy, "run_path", return_value={"gameview_editor": editor}):
            dispatch(result, queue, 45)
            editor.assert_called_once_with(45, self.root)
            editor.reset_mock()
            with self.assertRaisesRegex(ValueError, "expected revision"):
                dispatch(dict(result, revision="b" * 40), queue, 45)
            settings.write_text("m_EnterPlayModeOptions: 1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "uncommitted Unity inputs"):
                dispatch(result, queue, 45)
            editor.assert_not_called()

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
