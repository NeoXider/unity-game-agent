import json
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch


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


if __name__ == "__main__":
    unittest.main()
