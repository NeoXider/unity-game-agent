"""Temporary NUnit archives only. No Unity or project access."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from verified_history import resolve


KEY = "a"*64
REV = "b"*40
PLAN = dict(lane="playmode", role="author", revision=REV)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / "raw/playmode-scope.json"
        self.plan.parent.mkdir()
        self.archives = self.root / "archives"

    def save(self, cases, *, folder=None, start=None, end=None, key=KEY, role="author"):
        failed = sum(value != "Passed" for value in cases.values())
        root = ET.Element("test-run", result="Failed" if failed else "Passed", total=str(len(cases)),
                          passed=str(len(cases)-failed), failed=str(failed), skipped="0", inconclusive="0")
        for field, stamp in (("start-time", start), ("end-time", end)):
            if stamp is not None:
                root.set(field, stamp)
        for name, result in cases.items():
            ET.SubElement(root, "test-case", fullname=name, result=result)
        raw = ET.tostring(root)
        digest = hashlib.sha256(raw).hexdigest()
        record = dict(scope_key=key, revision=REV, role=role, lane="playmode", cases=len(cases),
                      evidence=f"PlayMode-{REV}.xml", sha256=digest, outcome="diagnostic" if failed else "passed")
        dest = (folder or self.archives) / key / digest
        dest.mkdir(parents=True)
        (dest / record["evidence"]).write_bytes(raw)
        path = dest / "receipt.json"
        path.write_text(json.dumps(record))
        return path

    def test_exact_key_groups_local_and_explicit_roots_only(self):
        local = self.plan.parent / "archives"
        ext = self.root / "extra"
        expected = [self.save({"A": "Passed"}, folder=self.archives / "raw"),
                    self.save({"B": "Passed"}, folder=self.archives / "single"),
                    self.save({"C": "Passed"}, folder=local),
                    self.save({"D": "Passed"}, folder=ext / "pilot")]
        self.save({"E": "Passed"}, folder=self.archives / "nested/deeper")
        self.save({"F": "Passed"}, key="c"*64, role="independent").write_text("unrelated")
        paths, blocked = resolve(self.plan, PLAN, KEY, [ext, self.archives, local])
        self.assertCountEqual(paths, expected)
        self.assertEqual(blocked, set())
        self.assertEqual(resolve(self.plan, dict(PLAN, lane="editmode"), KEY), ([], set()))

    def test_mixed_diagnostic_never_credits_its_passing_sibling(self):
        passed = self.save({"A": "Passed", "B": "Passed"}, folder=self.archives / "raw")
        self.save({"A": "Failed", "C": "Passed"}, folder=self.archives / "single")
        self.assertEqual(resolve(self.plan, PLAN, KEY), ([passed], {"A"}))

    def test_only_a_proven_later_pass_resolves_a_failure(self):
        end = "2026-01-02 12:00:00Z"
        self.save({"A": "Failed", "B": "Failed", "C": "Failed"}, end=end)
        self.save({"A": "Passed"}, start="2026-01-02 11:59:58Z")
        self.save({"B": "Passed"}, start=end)
        self.save({"C": "Passed"}, start="2026-01-02T15:00:01+03:00")
        self.assertEqual(resolve(self.plan, PLAN, KEY)[1], {"A", "B"})
        self.save({"C": "Failed"}, end="unknown")
        self.assertEqual(resolve(self.plan, PLAN, KEY)[1], {"A", "B", "C"})

    def test_diagnostic_alone_invalidates_even_an_explicit_prior(self):
        self.save({"A": "Failed"})
        self.assertEqual(resolve(self.plan, PLAN, KEY), ([], {"A"}))

    def test_foreign_or_broken_receipt_in_current_scope_stops_planning(self):
        path = self.save({"A": "Passed"})
        record = json.loads(path.read_bytes())
        for field, value in (("role", "independent"), ("lane", "editmode"), ("revision", "c"*40),
                             ("scope_key", "b"*64), ("sha256", "d"*64), ("evidence", "../callback.xml"),
                             ("cases", 2), ("outcome", "diagnostic")):
            path.write_text(json.dumps(dict(record, **{field: value})))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "receipt"):
                resolve(self.plan, PLAN, KEY)
        path.write_text(json.dumps(record))
        (path.parent / record["evidence"]).write_bytes(b"unfinished")
        with self.assertRaisesRegex(ValueError, "digest"):
            resolve(self.plan, PLAN, KEY)

    def test_no_directory_redirection_or_hardlinked_evidence(self):
        external = self.root / "elsewhere"
        path = self.save({"A": "Passed"}, folder=external)
        self.archives.mkdir()
        alias = self.archives / "linked"
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(external), str(alias))
        else:
            alias.symlink_to(external, target_is_directory=True)
        self.assertEqual(resolve(self.plan, PLAN, KEY), ([], set()))
        with self.assertRaisesRegex(ValueError, "ordinary"):
            resolve(self.plan, PLAN, KEY, [alias])
        os.link(path, self.root / "copy.json")
        with self.assertRaisesRegex(ValueError, "independent"):
            resolve(self.plan, PLAN, KEY, [external])


if __name__ == "__main__":
    unittest.main()
