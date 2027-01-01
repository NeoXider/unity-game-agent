"""Offline matrix checks with temporary Git fixtures and simulated Android output."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from PIL import Image


tool = runpy.run_path(str(Path(__file__).with_name("final-review.py")))
REV = "1a" * 20
PATH = "/data/app/~~r8h==/com.example.game-5d==/base.apk"


class FinalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.apk = self.root / "game.apk"
        with zipfile.ZipFile(self.apk, "w") as archive:
            archive.writestr("AndroidManifest.xml", b"fixture")
        digest = tool["apk"]["archive"](self.apk)["sha256"]
        self.shell = [REV, "package:" + PATH, digest + "  " + PATH, "105",
                      "  mCurrentFocus=Window{bcb022 u0 com.example.game/com.unity3d.player.UnityPlayerActivity}"]
        self.receipt = {"pass": True, "package": "com.example.game", "signing": "signed", "sha256": digest}
        self.review = dict(revision=REV, profiles={}, states=[dict(id="home", art={}, controls=[])], captures=[])
        names = [f"{target}-{i}" for i in range(4) for target in ("android", "gameview")]
        for i, profile in enumerate(names):
            target = profile.split("-")[0]
            self.review["profiles"][profile] = dict(size=[10, 10], locale="en")
            frame = Image.new("RGB", (10, 10))
            frame.putpixel((i, 1), (255, 255, 255))
            frame.save(self.root / (profile + ".png"))
            self.review["captures"].append(dict(
                state="home", profile=profile, target=target, revision=REV, apk_sha256=digest, locale="en",
                image=profile + ".png", review="pass", note="Fits", checks=dict.fromkeys(tool["ui"]["DESIGN_CHECKS"], "pass")))
        self.plan = dict(package=self.receipt["package"], ui=tool["ui"]["plan_key"](self.review) + ":8",
                         android_profiles=names[::2], levels=["A", "B"],
                         checks=[dict(area=a, id=a, expected="fixture") for a in sorted(tool["AREAS"])])
        self.key, ids = tool["freeze"](self.plan)
        (self.root / "trace.log").write_text("fixture")
        self.run_data = dict(revision=REV, apk_sha256=digest, review="review.json", apk_check="apk.json",
                             results=[dict(id=name, status="pass", revision=REV, apk_sha256=digest,
                                           evidence="trace.log", note="measured") for name in sorted(ids)])

        self.write_tests('<test-run result="Passed" total="1"><test-case fullname="Game.Open" result="Passed"/></test-run>')

    def write_tests(self, text):
        data = text.encode("utf-8")
        (self.root / "playmode.xml").write_bytes(data)
        self.run_data["playmode"] = dict(xml="playmode.xml", revision=REV, sha256=hashlib.sha256(data).hexdigest())

    def test_editor_scope_inventory_and_comparison(self):
        baseline = self.root / "approved.xml"
        fresh = self.root / "playmode.xml"
        baseline.write_bytes(fresh.read_bytes())
        cli = tool["playmode"]["main"]
        out = StringIO()
        with redirect_stdout(out):
            self.assertEqual(cli([str(baseline), "--inventory"]), 0)
        self.assertEqual(json.loads(out.getvalue()), {"playmode_cases": ["Game.Open"]})
        with redirect_stdout(out):
            self.assertEqual(cli([str(baseline), "--check", str(fresh)]), 0)
        self.write_tests('<test-run result="Passed"><test-case fullname="Game.Other" result="Passed"/></test-run>')
        with redirect_stderr(out):
            self.assertEqual(cli([str(baseline), "--check", str(fresh)]), 2)
        self.assertIn("missing Play Mode cases", out.getvalue())

    def test_partial_or_substituted_green_run_cannot_pass_frozen_suite(self):
        self.plan["playmode_cases"] = ["Game.Open", "Game.Claim(1)"]
        self.key, _ = tool["freeze"](self.plan)
        self.assertEqual(len(self.verify(2, "missing Play Mode cases")), 1)
        self.write_tests('<test-run result="Passed" total="2"><test-case fullname="Game.Open" result="Passed"/>'
                         '<test-case fullname="Game.Claim(2)" result="Passed"/></test-run>')
        self.verify(2, "Game.Claim(1)")
        self.write_tests('<test-run result="Passed" total="3"><test-case fullname="Game.New" result="Passed"/>'
                         '<test-case fullname="Game.Claim(1)" result="Passed"/>'
                         '<test-case fullname="Game.Open" result="Passed"/></test-run>')
        self.verify(0, "Final-Review:")

    def test_bad_inventory_or_duplicate_result_cannot_stand_in_for_two_cases(self):
        for names in [[], [" "], "Game.Open", ["Game.Open", "Game.Open"], [1], None]:
            self.plan["playmode_cases"] = names
            self.verify(2, "playmode_cases", freeze=True)
        self.plan["playmode_cases"] = ["Game.Open"]
        self.key, _ = tool["freeze"](self.plan)
        for tag in ['fullname="Game.Open"', 'name="Open"']:
            self.write_tests('<test-run result="Passed"><test-case fullname="Game.Open" result="Passed"/>'
                             f'<test-case {tag} result="Passed"/></test-run>')
            self.verify(2, "fullname")

    def test_test_runner_must_run_real_passing_cases_on_this_revision(self):
        self.run_data["playmode"]["revision"] = "previous"
        self.verify(2, "stale Play Mode")
        self.run_data["playmode"]["revision"] = REV
        (self.root / "playmode.xml").write_bytes(b"replaced")
        self.verify(2, "XML hash mismatch")
        self.write_tests('<test-run result="Passed" total="0"/>')
        self.verify(2, "no Play Mode tests")
        self.write_tests('<test-run result="Passed" total="3"><test-case result="Passed"/></test-run>')
        self.verify(2, "disagrees")
        for status in ("Skipped", "Failed", "Inconclusive"):
            self.write_tests(f'<test-run result="Passed"><test-case result="{status}"/></test-run>')
            self.verify(2, "incomplete or failing")

    def verify(self, code, message, freeze=False, project_error=None, extra=()):
        for name, data in [("plan", self.plan), ("run", self.run_data), ("review", self.review), ("apk", self.receipt)]:
            (self.root / (name + ".json")).write_text(json.dumps(data))
        args = [str(self.root / "plan.json")]
        args += ["--freeze"] if freeze else ["--run", str(self.root / "run.json"), "--plan-key", self.key,
                                             "--apk", str(self.apk), "--repo", str(self.root), "--serial", "test"]
        log = StringIO()
        calls = []

        def fake_run(command):
            calls.append(command)
            return 0, self.shell[len(calls) - 1] + "\n"

        with patch.dict(tool["apk"], run=fake_run), redirect_stdout(log), redirect_stderr(log), \
                patch.dict(tool["verify"].__globals__, verify_project=self.project_check):
            self.project_error = project_error
            status = tool["main"](args + list(extra))
        self.assertEqual(status, code, log.getvalue())
        self.assertIn(message, log.getvalue())
        if code or freeze:
            self.assertNotIn("Final-Review:", log.getvalue())
        return calls

    def project_check(self, repo, revision, package):
        self.assertEqual((repo, revision, package), (self.root, REV, "com.example.game"))
        if self.project_error:
            raise ValueError(self.project_error)

    def test_incomplete_project_blocks_receipt_before_device_access(self):
        calls = self.verify(2, "missing project", project_error="missing project")
        self.assertEqual(len(calls), 1)

    def motion_scope(self):
        reference = b"reviewed source clip"
        (self.root / "reference.mp4").write_bytes(reference)
        routes = {"level.chest": {"source": "Levels.Claim", "kind": "chest"},
                  "daily.tasks": {"source": "Daily.Claim", "kind": "chest"}}
        events = [dict(id=route, reward_route=route, chest_route=route, kind="effect",
                       scenario=route, expected="visible reveal and grant", reference="source clip",
                       reference_sha256=hashlib.sha256(reference).hexdigest()) for route in routes]
        plan = dict(events=events, reward_routes=routes)
        key = hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False,
                                        separators=(",", ":")).encode()).hexdigest()
        self.plan["motion"] = dict(key=key, reward_routes={name: route["kind"] for name, route in routes.items()})
        return plan

    def test_freeze_compares_motion_with_the_approved_reward_routes(self):
        self.verify(2, "requires a frozen motion scope", freeze=True, extra=("--require-motion",))
        motion = self.motion_scope()
        self.verify(2, "provide --motion-plan", freeze=True)
        path = self.root / "motion.json"
        path.write_text(json.dumps(motion), encoding="utf-8")
        routes = self.plan["motion"]["reward_routes"]
        routes["daily.free"] = "prize"
        self.verify(2, "daily.free", freeze=True, extra=("--motion-plan", str(path)))
        del routes["daily.free"]
        routes["daily.tasks"] = "prize"
        self.verify(2, "changed kinds=['daily.tasks']", freeze=True, extra=("--motion-plan", str(path)))
        routes["daily.tasks"] = "chest"
        self.verify(0, "Final plan:", freeze=True, extra=("--motion-plan", str(path), "--require-motion"))

    def test_final_review_checks_reward_motion_on_the_tested_apk(self):
        motion = self.motion_scope()
        self.key = tool["freeze"](self.plan)[0]
        self.assertEqual(len(self.verify(2, "missing motion evidence")), 1)
        (self.root / "motion.json").write_text(json.dumps(motion), encoding="utf-8")
        report_path = self.root / "motion-report.json"
        self.run_data["motion"] = dict(plan="motion.json", report=report_path.name)
        observations = []
        for event in motion["events"]:
            path = self.root / (event["id"] + ".mp4")
            path.write_bytes(event["id"].encode())
            observations.append(dict(id=event["id"], reward_route=event["id"], clip=path.name,
                                     reference_evidence="reference.mp4", observations="reviewed claim",
                                     timing="equal", readability="better", feedback="equal", comparison="equal",
                                     seconds=[0, .2, .5]))
        report = dict(plan=self.plan["motion"]["key"], revision=REV, target="android",
                      apk_sha256=self.receipt["sha256"], author="developer", reviewer="qa", events=observations)

        def save(update=None):
            report_path.write_text(json.dumps(dict(report, **(update or {}))), encoding="utf-8")

        for change in (dict(target="gameview"), dict(apk_sha256="0" * 64)):
            with self.subTest(change=change):
                save(change)
                self.assertEqual(len(self.verify(2, "motion evidence for the tested Android APK")), 1)
        save(dict(revision="0" * 40))
        self.assertEqual(len(self.verify(2, "wrong delivery revision")), 1)
        save(dict(events=observations[:1]))
        self.assertEqual(len(self.verify(2, "event inventory differs")), 1)
        save()
        with patch.dict(tool["motion"]["audit"].__globals__,
                        frame_hashes=lambda path: self.fail("decoded footage without claim traces")):
            self.assertEqual(len(self.verify(1, "missing runtime claim trace")), 1)

        def claim(event, **changes):
            route = event["reward_route"]
            trace = dict(id="run:" + route, target="android", reward_route=route,
                         source=motion["reward_routes"][route]["source"], revision=REV,
                         apk_sha256=self.receipt["sha256"],
                         clip_sha256=hashlib.sha256((self.root / event["clip"]).read_bytes()).hexdigest(),
                         claim=dict(frame=3, clip_seconds=.1, grants=1), repeat=dict(frame=18, grants=0))
            path = self.root / (route + "-claim.json")
            raw = json.dumps(dict(trace, **changes)).encode()
            path.write_bytes(raw)
            event["claim_trace"] = dict(path=path.name, sha256=hashlib.sha256(raw).hexdigest())

        for event in observations:
            claim(event)
        claim(observations[1], repeat=dict(frame=18, grants=1))
        save()
        self.assertEqual(len(self.verify(1, "one claim grant and no repeated grant")), 1)
        claim(observations[1], id="run:level.chest")
        save()
        self.assertEqual(len(self.verify(1, "claim trace is reused")), 1)
        claim(observations[1], clip_sha256="0" * 64)
        save()
        self.assertEqual(len(self.verify(1, "trace does not match the reviewed capture")), 1)
        claim(observations[1])
        save()
        with patch.dict(tool["motion"]["audit"].__globals__, frame_hashes=lambda path: ("same",) * 20):
            self.assertEqual(len(self.verify(1, "motion daily.tasks: unchanged video samples")), 1)
        def frames_with_shared_peak(path):
            return tuple("same effect peak" if i == 6 else (path.name, i) for i in range(20))

        with patch.dict(tool["motion"]["audit"].__globals__, frame_hashes=frames_with_shared_peak):
            self.verify(0, "Final-Review:", extra=("--require-motion",))

        observations[1]["clip"] = observations[0]["clip"]
        observations[1]["seconds"] = [1, 1.3, 1.6]
        claim(observations[1], claim=dict(frame=36, clip_seconds=1.2, grants=1), repeat=dict(frame=50, grants=0))
        save()
        with patch.dict(tool["motion"]["audit"].__globals__, frame_hashes=lambda path: tuple(range(60))):
            self.verify(0, "Final-Review:")
        observations[1]["seconds"] = [.02, .25, .6]
        save()
        with patch.dict(tool["motion"]["audit"].__globals__,
                        frame_hashes=lambda path: self.fail("decoded footage for the wrong claim window")):
            self.assertEqual(len(self.verify(1, "claim is outside its sampled clip window")), 1)
        observations[1]["seconds"] = [1, 1.3, 1.6]
        observations[0]["seconds"] = [0, .8, 1.4]
        save()
        self.assertEqual(len(self.verify(1, "clip window includes another recorded claim")), 1)

        self.run_data["results"][0]["status"] = "fail"
        with patch.dict(tool["motion"], audit=lambda *args: self.fail("decoded clips for an already failed review")):
            self.assertEqual(len(self.verify(1, "android: fail")), 1)

    def test_signed_size_receipt_and_frozen_scope(self):
        opts = ["--size-budget", "70-100"]
        original = self.key
        self.assertEqual(len(self.verify(2, "budget receipt", extra=opts)), 1)
        self.receipt.update(bytes=self.apk.stat().st_size, size_budget_bytes=70_000_000,
                            exception_max_bytes=100_000_000, size_exception_required=False, size_exception=None)
        self.verify(0, "Final-Review: rev=", extra=opts)
        self.plan["size_budget"] = "70-100"
        self.key = tool["freeze"](self.plan)[0]
        self.assertNotEqual(self.key, original)
        self.receipt["bytes"] += 1
        self.assertEqual(len(self.verify(2, "budget receipt")), 1)
        self.plan["size_budget"] = "unrecognized"
        self.verify(2, "invalid size budget", freeze=True)

    def test_review_rejects_bypassed_limits_and_empty_exception(self):
        check = tool["verify_size_receipt"]
        receipt = dict(bytes=80_000_000, size_budget_bytes=70_000_000,
                       exception_max_bytes=100_000_000, size_exception_required=True)
        for reason in (None, "", "   ", True):
            with self.assertRaises(ValueError):
                check(dict(receipt, size_exception=reason), 80_000_000, "70-100")
        receipt["size_exception"] = "Approved offline content"
        check(receipt, 80_000_000, "70-100")
        with self.assertRaises(ValueError):
            check(dict(receipt, bytes=100_000_001), 100_000_001, "70-100")

    def test_freeze_and_read_only_live_verification(self):
        self.assertEqual(self.verify(0, self.key, freeze=True), [])
        calls = self.verify(0, f"Final-Review: rev={REV} apk={self.receipt['sha256']} plan={self.key} "
                               f"ui={self.plan['ui']} passed=18 failed=0")
        self.assertEqual(calls[1:], [["adb", "-s", "test", "shell", *args] for args in
                                    [["pm", "path", "com.example.game"], ["sha256sum", PATH],
                                     ["pidof", "com.example.game"], ["dumpsys", "window"]]])

    def test_running_behind_an_overlay_is_not_a_playable_build(self):
        for focus in ("null", "Window{123 u0 Application Not Responding: com.example.game}",
                      "Window{123 u0 com.android.systemui/.ErrorDialog}",
                      "Window{123 u0 com.example.game.beta/.Launcher}",
                      "Window{123 u0 com.example.game/.MainActivity EXITING}"):
            self.shell[4] = "mCurrentFocus=" + focus + "\nmFocusedApp=com.example.game/.MainActivity"
            self.verify(1, "not the confirmed foreground")
        self.shell[4] = "  mCurrentFocus=Window{a7f u10 com.example.game/.MainActivity}"
        self.verify(0, "Final-Review:")

    def test_prevention_pins_evidence_and_independent_review(self):
        gate = ["--require-prevention"]
        self.verify(2, "freeze prevention", freeze=True, extra=gate)
        issue = dict(cause="draw", ticket="TEST-1", author="@owner", original="test:late",
                     repro="gameplay", control="tz", sibling="audio")
        self.plan.update(prevention=[issue], require_interactions=True)
        ui_path = ["--ui-plan", str(self.root / "review.json")]
        self.verify(2, "provide --ui-plan", freeze=True, extra=gate)
        self.verify(2, "declare interaction", freeze=True, extra=gate + ui_path)
        self.review["states"][0]["passive"] = "Automatic title screen"
        self.plan["ui"] = tool["ui"]["plan_key"](self.review) + ":8"
        self.verify(0, "Final plan:", freeze=True, extra=gate + ui_path)
        self.key, _ = tool["freeze"](self.plan)
        self.run_data["reviewer"] = "Owner"
        self.verify(2, "independent reviewer", extra=gate)
        self.run_data["reviewer"] = "@ Owner"
        self.verify(2, "single reviewer", extra=gate)
        self.run_data["reviewer"] = "qa"
        self.verify(2, "mismatched prevention evidence", extra=gate)
        for row in self.run_data["results"]:
            row.update(observation="event " + row["id"], evidence_sha256=hashlib.sha256(b"fixture").hexdigest())
        self.verify(0, "Final-Review:", extra=gate)
        for index, row in enumerate(self.run_data["results"]):
            row["observation"] = "event" + (" " * (1 + index)) + "1"
        self.verify(2, "three distinct observations", extra=gate)
        issue["control"] = "gameplay"
        self.verify(2, "three distinct planned checks", freeze=True, extra=gate + ui_path)
        issue["control"] = "not-in-plan"
        self.verify(2, "three distinct planned checks", freeze=True, extra=gate + ui_path)

    def test_scope_and_levels(self):
        self.run_data["results"] = [row for row in self.run_data["results"] if row["id"] != "level:B"]
        self.verify(1, "level:B: missing")
        self.plan["levels"].pop()
        self.verify(2, "plan changed")
        self.plan["levels"].append("A")
        self.verify(2, "duplicate level", freeze=True)
        self.plan["checks"].pop()
        self.verify(2, "missing areas", freeze=True)

    def test_wrong_game_or_build(self):
        self.shell[0] = REV[:8]
        self.verify(2, "Git HEAD")
        self.shell[0] = REV
        self.receipt["signing"] = "unsigned"
        self.verify(2, "unsigned")
        self.receipt["signing"] = "signed"
        with zipfile.ZipFile(self.apk, "a") as archive:
            archive.writestr("classes.dex", b"rebuilt")
        self.verify(2, "SHA-256 mismatch")

    def test_corrupted_summary_blocks_the_final_receipt(self):
        row = self.run_data["results"][0]
        with patch.dict(row, note="TICKETS ???? ????? 136 px"):
            self.verify(1, "review note encoding")
        with patch.dict(row, note="Проверены билет и сумма награды."):
            self.verify(0, "Final-Review:")

    def test_stale_results_blocked_duplicate_and_empty_evidence(self):
        row = self.run_data["results"][0]
        for field in ("revision", "apk_sha256"):
            with patch.dict(row, {field: "old"}):
                self.verify(1, "stale")
        with patch.dict(row, status="blocked"):
            self.verify(1, "blocked")
        (self.root / "trace.log").write_text("")
        self.verify(1, "empty evidence")
        self.run_data["results"].append(row)
        self.verify(2, "duplicate entry")

    def test_require_the_whole_paired_matrix_before_device_access(self):
        def refreeze(count):
            self.plan["ui"] = tool["ui"]["plan_key"](self.review) + ":" + str(count)
            self.key, _ = tool["freeze"](self.plan)

        self.assertEqual(self.verify(0, self.key, freeze=True, extra=["--ui-plan", str(self.root / "review.json")]), [])
        self.review["states"][0]["profiles"] = ["android-0", "gameview-0"]
        self.review["captures"] = self.review["captures"][:2]
        # An undersized plan must fail even when the submitted key matches it.
        self.plan["ui"] = tool["ui"]["plan_key"](self.review) + ":2"
        self.verify(2, "incomplete paired UI count", freeze=True)
        self.review["states"].append(dict(id="other", profiles=list(self.review["profiles"])[2:]))
        refreeze(8)
        self.assertEqual(len(self.verify(2, "every GameView and Android profile")), 1)
        self.review["profiles"]["android-1"]["locale"] = "ru"
        refreeze(8)
        self.verify(2, "paired size or locale differs")
        self.review["profiles"]["android-1"]["locale"] = "en"
        self.plan["android_profiles"][0] = "android-unknown"
        refreeze(8)
        self.verify(2, "Android profile inventory")
        self.plan["android_profiles"].pop()
        self.verify(2, "at least four", freeze=True)

    def test_supplemental_overlay_rules_check_device_and_editor_with_the_same_scope(self):
        guards = {"home": {"overlap": {"overlays": ["Toast"], "protect": ["Hint"]}}}
        path = self.root / "guards.json"
        path.write_text(json.dumps(guards))
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        args = ["--overlay-guards", str(path), "--overlay-sha256", digest]
        self.verify(2, "together", extra=args[:2])
        self.verify(2, "guard hash", extra=args[:-1] + ["f" * 64])
        self.verify(1, "missing measurements", extra=args)
        for case in self.review["captures"]:
            case["measurements"] = case["profile"] + ".json"
            (self.root / case["measurements"]).write_text(json.dumps(
                dict(size=[10, 10], Toast=dict(ink=[0, 0, 4, 4]), Hint=dict(ink=[4, 0, 8, 4]))))
        self.verify(0, "Final-Review:", extra=args)
        self.plan["overlay_sha256"] = digest
        self.key, _ = tool["freeze"](self.plan)
        self.verify(2, "pinned overlay hash")
        self.verify(2, "differs from frozen plan", extra=args[:-1] + ["f" * 64])
        self.verify(0, "Final-Review:", extra=args[:2])
        for case in self.review["captures"][:2]:
            measure = self.root / case["measurements"]
            original = measure.read_text()
            measure.write_text(original.replace("[4, 0, 8, 4]", "[3, 0, 8, 4]"))
            self.verify(1, "home " + case["profile"] + ": overlap: Toast overlaps Hint", extra=args)
            measure.write_text(original)

    def test_duplicate_json_keys_cannot_replace_an_earlier_result(self):
        path = self.root / "ambiguous.json"
        path.write_text('{"status":"fail","status":"pass"}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            tool["load"](path)

    def test_ui_rechecked_in_strict_mode(self):
        capture = self.review["captures"][0]
        capture["checks"]["text"] = "fail"
        self.verify(1, "text: failed")
        capture["checks"]["text"] = "pass"
        capture["target"] = "gameview"
        self.verify(1, "wrong target")
        capture["target"] = "android"
        capture["apk_sha256"] = "old"
        self.verify(1, "stale APK")
        self.review["states"][0]["art"] = {"hero": [3, 5]}
        self.verify(2, "UI plan changed")

    def test_pinned_cutout_remains_required_in_final_review(self):
        self.plan["cutout_profiles"] = ["no-such-profile"]
        self.verify(2, "invalid pinned cutout", freeze=True)
        self.plan["cutout_profiles"] = ["gameview-1"]
        self.key, _ = tool["freeze"](self.plan)
        self.verify(1, "invalid cutout evidence")
        for case in self.review["captures"]:
            if case["profile"] == "gameview-1":
                case["measurements"] = "gameview-1.json"
                (self.root / case["measurements"]).write_text(json.dumps(dict(
                    size=[10, 10], state=case["state"], profile=case["profile"], revision=REV,
                    safeArea=[0, 1, 10, 8], safe=[0, 1, 10, 8])))
        self.verify(0, "Final-Review:")
        self.verify(1, "android-1: invalid cutout evidence", extra=["--cutout-profile", "android-1"])

    def test_extra_simulator_evidence_is_tied_to_the_apk(self):
        name = "gameview-punch"
        case = dict(self.review["captures"][1], profile=name, measurements="punch.json", image="punch.png")
        frame = Image.new("RGB", (10, 12))
        frame.putpixel((3, 3), (255, 255, 255))
        frame.save(self.root / "punch.png")
        extra = dict(self.review, profiles={name: dict(size=[10, 12], locale="en")}, captures=[case])
        path = self.root / "extra.json"
        args = ["--cutout-review", str(path), "--cutout-key", tool["ui"]["plan_key"](extra)]
        (self.root / case["measurements"]).write_text(json.dumps(dict(
            size=[10, 12], state=case["state"], profile=name, revision=REV,
            safeArea=[0, 1, 10, 8], safe=[0, 1, 10, 8])))
        path.write_text(json.dumps(extra))
        self.verify(0, "Final-Review:", extra=args)
        case["apk_sha256"] = "0"*64
        path.write_text(json.dumps(extra))
        self.verify(2, "not paired", extra=args)
        self.verify(2, "together", extra=args[:2])

    def test_install_must_match_and_be_running(self):
        self.shell[3] = ""
        self.verify(1, "process not running")
        self.shell[2] = "0" * 64 + "  " + PATH
        self.verify(1, "hash mismatch")
        self.shell[1] += "\npackage:/other.apk"
        self.assertEqual(len(self.verify(1, "standalone APK")), 2)


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.git("init", "-q")
        self.project = dict(schema=1, slug="example", game_id="61d662ed-4160-49c7-9e45-3d804e539831", extra=True,
                            android=dict(packages=["com.example.other", "com.example.Game"]))
        for name in ("Packages/manifest.json", "ProjectSettings/ProjectVersion.txt", "Assets/Menu.unity",
                     "GDD/GDD.md", "TZ/MVP.md", "Reconstruction/README.md", "Reconstruction/src/levels.csv"):
            self.write(name, "fixture\n")
        self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.root, "-c", "user.name=Fixture",
                                        "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                                        "-c", "core.autocrlf=false", *args], text=True, timeout=30).strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self):
        self.write("Reconstruction/project.json", json.dumps(self.project))
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "Fixture")
        self.revision = self.git("rev-parse", "HEAD")

    def check(self, repo=None, package="com.example.Game"):
        tool["verify_project"](repo or self.root, self.revision, package)

    def test_preflight_is_optional_and_preserves_the_scope_key(self):
        plan = dict(package="com.example.Game", ui="ab" * 32 + ":8", android_profiles=[f"android-{i}" for i in range(4)],
                    levels=["01"], checks=[dict(area=a, id=a, expected="fixture") for a in sorted(tool["AREAS"])])
        self.write("plan.json", json.dumps(plan))
        args = [str(self.root / "plan.json"), "--freeze"]
        log = StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            self.assertEqual(tool["main"](args), 0)
            self.assertEqual(tool["main"](args + ["--repo", str(self.root)]), 0)
            self.write("TZ/MVP.md", "uncommitted")
            self.assertEqual(tool["main"](args + ["--repo", str(self.root)]), 2)
            self.assertEqual(tool["main"](args), 0)
        lines = [line for line in log.getvalue().splitlines() if line.startswith("Final plan:")]
        self.assertEqual(len(lines), 3)
        self.assertEqual(len(set(lines)), 1)

    def test_dirty_game_inputs_are_rejected_even_when_materials_match(self):
        for path in ("Assets/Menu.unity", "Assets/Extra.cs", "ProjectSettings/TagManager.asset",
                     "Packages/Custom/package.json"):
            with self.subTest(path=path):
                self.write(path, "replacement")
                with self.assertRaisesRegex(ValueError, "Unity inputs"):
                    self.check()
                self.git("add", "-f", path)
                with self.assertRaisesRegex(ValueError, "Unity inputs"):
                    self.check()
                self.commit()
                self.check()
        self.write("Logs/results.txt", "local evidence")
        self.check()

    def test_revision_and_origin_preflight(self):
        initial = self.revision
        for wrong in ("main", initial[:8], "HEAD~0", "0"*40):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "expected revision"):
                tool["verify_project"](self.root, wrong, "com.example.Game")
        self.git("remote", "add", "origin", self.root.as_posix())
        self.git("branch", "review-branch")
        check = tool["verify_project"]
        check(self.root, initial, "com.example.Game", origin_branch="review-branch")
        with self.assertRaisesRegex(ValueError, "origin branch"):
            check(self.root, initial, "com.example.Game", origin_branch="missing")
        self.write("Assets/Menu.unity", "v2")
        self.commit()
        with self.assertRaisesRegex(ValueError, "expected revision"):
            check(self.root, initial, "com.example.Game")
        with self.assertRaisesRegex(ValueError, "origin branch"):
            check(self.root, self.revision, "com.example.Game", origin_branch="review-branch")

    def test_git_and_unity_roots_must_match(self):
        self.check()
        with self.assertRaisesRegex(ValueError, "Git top level"):
            self.check(self.root / "Assets")
        (self.root / "Assets/Menu.unity").unlink()
        self.commit()
        with self.assertRaisesRegex(ValueError, "tracked Assets"):
            self.check()

    def test_documents_must_be_present_at_the_reviewed_commit(self):
        self.write("TZ/MVP.md", "changed locally")
        with self.assertRaisesRegex(ValueError, "differ"):
            self.check()
        self.write("TZ/MVP.md", " \n")
        self.commit()
        with self.assertRaisesRegex(ValueError, "TZ/MVP.md"):
            self.check()
        (self.root / "GDD/GDD.md").unlink()
        self.commit()
        self.write("GDD/GDD.md", "untracked")
        with self.assertRaisesRegex(ValueError, "GDD/GDD.md"):
            self.check()

    def test_reconstruction_needs_sources_and_excludes_caches(self):
        (self.root / "Reconstruction/src/levels.csv").unlink()
        self.commit()
        with self.assertRaisesRegex(ValueError, "sources or inventories"):
            self.check()
        self.write("Reconstruction/src/export.py", "print(1)")
        self.write("Reconstruction/Library/cache.txt", "temporary")
        self.commit()
        with self.assertRaisesRegex(ValueError, "cache or dump"):
            self.check()

    def test_exact_package_allowlist_and_schema(self):
        with self.assertRaisesRegex(ValueError, "android.packages"):
            self.check(package="com.example.game")
        self.project["android"]["packages"].append("com.example.*")
        self.commit()
        with self.assertRaisesRegex(ValueError, "android.packages"):
            self.check()
        self.project["schema"] = True
        self.commit()
        with self.assertRaisesRegex(ValueError, "schema 1"):
            self.check()


if __name__ == "__main__":
    unittest.main()
