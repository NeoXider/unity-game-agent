"""Verify the customer source contract without checking out a second Unity project."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest


api = runpy.run_path(str(Path(__file__).with_name("git-handoff-check.py")))
FILES = {
    "Assets/Main.unity": "scene fixture",
    "Packages/manifest.json": "{}",
    "ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.6.0f1",
    "GDD/GDD.md": "# Game design",
    "TZ/MVP.md": "# Requirements",
    "Reconstruction/README.md": "# Recovery",
    "Reconstruction/project.json": '{"schema":1}',
}


class GitHandoffTests(unittest.TestCase):
    def setUp(self):
        state = tempfile.TemporaryDirectory()
        self.addCleanup(state.cleanup)
        self.root = Path(state.name)

    def repo(self, name, files):
        root = self.root / name
        root.mkdir()
        git = ["git", "-C", str(root), "-c", "user.name=Fixture",
               "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
               "-c", "core.autocrlf=false"]
        subprocess.check_call(git + ["init", "-q"])
        for path, content in files.items():
            target = root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
        subprocess.check_call(git + ["add", "."])
        subprocess.check_call(git + ["commit", "-qm", name])
        revision = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
        return api["snapshot"](str(root), revision)

    def test_accepts_distinct_commits_with_the_complete_reviewed_runtime(self):
        reviewed = self.repo("reviewed", FILES)
        delivered = self.repo("delivery", dict(FILES, **{"README.md": "# Handoff"}))
        self.assertEqual(api["compare"](reviewed, delivered),
                         dict(passed=True, missing_reviewed=[], missing_delivery=[], changed_runtime_trees=[]))

    def test_rejects_the_source_only_snapshot_that_drops_the_materials(self):
        reviewed = self.repo("reviewed", FILES)
        delivered = self.repo("source-only", {k: v for k, v in FILES.items() if not
                                             k.startswith(("GDD/", "TZ/", "Reconstruction/"))})
        result = api["compare"](reviewed, delivered)
        self.assertFalse(result["passed"])
        self.assertEqual(result["changed_runtime_trees"], [])
        self.assertEqual(result["missing_delivery"],
                         ["GDD/", "TZ/", "Reconstruction/", "GDD/GDD.md", "TZ/MVP.md",
                          "Reconstruction/README.md", "Reconstruction/project.json"])

    def test_rejects_runtime_changes_and_placeholder_document_folders(self):
        revised = dict(FILES, **{"Assets/Main.unity": "unreviewed scene", "TZ/README.md": "# Placeholder"})
        del revised["TZ/MVP.md"]
        result = api["compare"](self.repo("reviewed", FILES), self.repo("changed", revised))
        self.assertFalse(result["passed"])
        self.assertEqual(result["changed_runtime_trees"], ["Assets"])
        self.assertEqual(result["missing_delivery"], ["TZ/MVP.md"])


if __name__ == "__main__":
    unittest.main()
