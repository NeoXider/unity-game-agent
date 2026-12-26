"""Offline end-to-end contract for the final matrix. Git and ADB output are simulated."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import hashlib
import json
from pathlib import Path
import runpy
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
        for i, target in enumerate(("android", "gameview")):
            self.review["profiles"][target] = dict(size=[10, 10], locale="en")
            frame = Image.new("RGB", (10, 10))
            frame.putpixel((i, 1), (255, 255, 255))
            frame.save(self.root / (target + ".png"))
            self.review["captures"].append(dict(
                state="home", profile=target, target=target, revision=REV, apk_sha256=digest, locale="en",
                image=target + ".png", review="pass", note="Fits", checks=dict.fromkeys(tool["ui"]["DESIGN_CHECKS"], "pass")))
        self.plan = dict(package=self.receipt["package"], ui=tool["ui"]["plan_key"](self.review) + ":2",
                         android_profiles=["android"], levels=["A", "B"],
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

    def verify(self, code, message, freeze=False):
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

        with patch.dict(tool["apk"], run=fake_run), redirect_stdout(log), redirect_stderr(log):
            status = tool["main"](args)
        self.assertEqual(status, code, log.getvalue())
        self.assertIn(message, log.getvalue())
        if code or freeze:
            self.assertNotIn("Final-Review:", log.getvalue())
        return calls

    def test_freeze_and_read_only_live_verification(self):
        self.assertEqual(self.verify(0, self.key, freeze=True), [])
        calls = self.verify(0, f"Final-Review: rev={REV} apk={self.receipt['sha256']} plan={self.key} "
                               f"ui={self.plan['ui']} passed=12 failed=0")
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

    def test_install_must_match_and_be_running(self):
        self.shell[3] = ""
        self.verify(1, "process not running")
        self.shell[2] = "0" * 64 + "  " + PATH
        self.verify(1, "hash mismatch")
        self.shell[1] += "\npackage:/other.apk"
        self.assertEqual(len(self.verify(1, "standalone APK")), 2)


if __name__ == "__main__":
    unittest.main()
