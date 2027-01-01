import json
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


api = runpy.run_path(str(Path(__file__).with_name("android-qa-export.py")))
REVISION = "a" * 40
REVIEW = "unity-review"
MARKER = "logicatlas-build.json"


class AndroidQaExportTests(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.root = Path(state.name).resolve()
        self.repo = self.root / "unity"
        self.repo.mkdir()
        self.workspace = self.root / "export-attempt"
        environment = patch.dict(os.environ, {
            "LA_GAMEVIEW_REVISION": REVISION, "LA_GAMEVIEW_REVIEW": REVIEW,
        })
        self.env = environment.start()
        self.addCleanup(environment.stop)
        self.revision = REVISION
        self.studio = {
            "MARKER": MARKER, "begin": self.build_record, "stamp": self.write_stamp,
            "clean_revision": lambda repo: self.revision, "build_stamp": self.build_stamp,
        }

    @staticmethod
    def build_stamp(record):
        return {key: record[key] for key in ("build_id", "revision", "gameview_review")}

    def build_record(self, repo, output, receipt, min_sdk, offline):
        record = {"repository": str(repo), "apk": str(output), "build_id": "c" * 32,
                  "revision": self.revision, "gameview_review": REVIEW, "min_sdk": min_sdk, "offline": offline}
        receipt.write_text(json.dumps(record), encoding="utf-8")
        return record

    def write_stamp(self, record, directory):
        (directory / MARKER).write_text(json.dumps(self.build_stamp(record)), encoding="utf-8")

    def begin(self):
        return api["begin"](self.studio, self.workspace, self.repo, "demo.apk", 24, True)

    def export(self):
        export = self.workspace / "gradle"
        launcher = export / "launcher"
        main = launcher / "src" / "main"
        main.mkdir(parents=True)
        (export / "settings.gradle").write_text("include ':launcher'", encoding="utf-8")
        (launcher / "build.gradle").write_text("apply plugin: 'com.android.application'", encoding="utf-8")
        (main / "AndroidManifest.xml").write_text("<manifest/>", encoding="utf-8")
        return main / "assets" / MARKER

    def test_stage_the_exact_receipt_before_gradle_and_retry(self):
        paths = self.begin()
        self.assertFalse(Path(paths["export"]).exists())
        target = self.export()
        self.assertFalse(target.exists())
        result = api["stage"](self.studio, self.workspace)
        self.assertEqual(Path(result["marker"]), target)
        self.assertEqual(target.read_bytes(), (self.workspace / MARKER).read_bytes())
        self.assertEqual(result["logicatlas_build"]["gameview_review"], REVIEW)
        self.assertEqual(api["stage"](self.studio, self.workspace), result)
        self.assertFalse(Path(paths["apk"]).exists())

    def test_never_reuse_an_old_export_or_start_without_review(self):
        target = self.export()
        with self.assertRaises(FileExistsError):
            self.begin()
        self.assertFalse(target.exists())
        self.workspace = self.root / "another"
        self.env.pop("LA_GAMEVIEW_REVIEW")
        with self.assertRaisesRegex(ValueError, "independent Unity review"):
            self.begin()
        self.assertFalse(self.workspace.exists())

    def test_failed_preflight_releases_only_an_empty_workspace(self):
        reject = Mock(side_effect=ValueError("dirty Unity source"))
        with patch.dict(self.studio, begin=reject), self.assertRaisesRegex(ValueError, "dirty Unity source"):
            self.begin()
        self.assertFalse(self.workspace.exists())
        with patch.dict(self.studio, stamp=Mock(side_effect=OSError("write failed"))):
            with self.assertRaisesRegex(OSError, "write failed"):
                self.begin()
        self.assertTrue((self.workspace / "build.json").is_file())

    def test_reject_stale_source_or_review_before_writing(self):
        self.begin()
        target = self.export()
        self.revision = "b" * 40
        with self.assertRaisesRegex(ValueError, "source revision changed"):
            api["stage"](self.studio, self.workspace)
        self.revision = REVISION
        self.env["LA_GAMEVIEW_REVIEW"] = "new-review"
        with self.assertRaisesRegex(ValueError, "differs from the current Unity approval"):
            api["stage"](self.studio, self.workspace)
        self.assertFalse(target.exists())

    def test_reject_incomplete_export_and_duplicate_variant(self):
        self.begin()
        with self.assertRaisesRegex(ValueError, "finish the Unity Gradle export"):
            api["stage"](self.studio, self.workspace)
        target = self.export()
        variant = target.parents[2] / "debug" / "assets" / MARKER
        variant.parent.mkdir(parents=True)
        variant.write_bytes((self.workspace / MARKER).read_bytes())
        with self.assertRaisesRegex(ValueError, "another build marker"):
            api["stage"](self.studio, self.workspace)
        self.assertFalse(target.exists())

    def test_never_overwrite_another_marker(self):
        self.begin()
        target = self.export()
        target.parent.mkdir()
        target.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "different build marker"):
            api["stage"](self.studio, self.workspace)
        self.assertEqual(target.read_text(encoding="utf-8"), "{}")


class AndroidQaClearanceTests(unittest.TestCase):
    def setUp(self):
        self.parent = "parent-delivery"
        self.task = dict(id=self.parent, labels=["qa-loop", "gf:unity-first", "gf:final"])
        self.snapshot = dict(id=self.parent, rev=42, task=self.task, history=[{"changes": {}}])
        self.qa = SimpleNamespace(
            unity_first=lambda task: "gf:unity-first" in task["labels"],
            final_delivery=lambda task: "gf:final" in task["labels"],
            editor_clearance=Mock(return_value=None),
            previous_decision=lambda task: dict(unity_only=True, reason="b" * 40),
            delivery_version=lambda reason: reason,
        )

    def report(self, snapshot=None):
        return api["check_clearance"](self.qa, snapshot or self.snapshot, self.parent, REVISION)

    def test_reports_old_or_missing_parent_approval_as_distinct_from_current(self):
        self.assertEqual(self.report()["status"], "missing-current-unity-approval")
        self.assertEqual(self.report()["previous_unity_revision"], "b" * 40)
        self.qa.editor_clearance.return_value = dict(revision="b" * 40, review_id=REVIEW)
        self.assertEqual(self.report()["status"], "approval-for-different-revision")
        self.qa.editor_clearance.return_value = dict(revision=REVISION, review_id=REVIEW)
        self.assertEqual(self.report()["status"], "matches-revision")

    def test_rejects_substituted_card_and_incomplete_context(self):
        with self.assertRaisesRegex(ValueError, "requested delivery card"):
            self.report(dict(self.snapshot, id="child"))
        compact = dict(self.snapshot, history=[{"changes": {}, "fields": ["checklist"]}])
        with self.assertRaisesRegex(ValueError, "full card history"):
            self.report(compact)
        self.assertEqual(self.report(dict(self.snapshot, task=dict(self.task, labels=[])))["status"],
                         "select-final-delivery-card")
        self.qa.editor_clearance.assert_not_called()


if __name__ == "__main__":
    unittest.main()
