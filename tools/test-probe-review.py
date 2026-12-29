import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

review = runpy.run_path(str(Path(__file__).with_name("probe-review.py")))["review"]


class ProbeCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.plan = Path(tmp.name) / "plan.json"
        self.trace = self.plan.with_name("audit.ndjson")
        self.rev = "a" * 40
        self.profile = "gameview-phone"
        self.steps = [
            dict(id="consume", expect=dict(live=0, disk=0)),
            dict(id="bundle", expect=dict(normal=3, cancelled=3, doubled=6)),
            dict(id="unlock", expect=dict(queued=["daily", "wheel"], left=0)),
            dict(id="unlock", expect=dict(queued=[], left=0)),
        ]
        self.rows = [dict(id=step["id"], revision=self.rev, profile=self.profile, frame=i + 10,
                          evidence=dict(step["expect"], extra=True)) for i, step in enumerate(self.steps)]
        self.pin()

    def pin(self):
        self.plan.write_bytes(json.dumps(dict(profile=self.profile, steps=self.steps)).encode())
        self.key = hashlib.sha256(self.plan.read_bytes()).hexdigest()

    def check(self, rows):
        self.trace.write_bytes(b"".join(json.dumps(row).encode() + b"\n" for row in rows))
        return review(self.plan, self.trace, self.key, self.rev, self.profile)

    def test_persistence_and_multiple_grants(self):
        self.rows[1]["frame"] = 10  # Separate clock steps can be observed in the same frame.
        good = self.check(self.rows)
        self.assertEqual((good["failed"], good["observations"]), (0, 4))
        self.rows[0]["evidence"]["disk"] = 1
        self.rows[1]["evidence"].update(normal=2, cancelled=2, doubled=5)
        bad = self.check(self.rows)
        self.assertEqual([x["fields"] for x in bad["errors"]], [["disk"], ["normal", "cancelled", "doubled"]])
        self.assertNotEqual(good["trace_sha256"], bad["trace_sha256"])

    def test_exact_types_and_queue_order(self):
        self.rows[0]["evidence"]["disk"] = False
        self.rows[2]["evidence"]["queued"] = ["wheel", "daily"]
        self.assertEqual(self.check(self.rows)["failed"], 2)

    def test_numeric_rounding_cannot_mask_a_discrepancy(self):
        self.rows[0]["evidence"]["disk"] = 0.0
        self.steps[0]["expect"]["disk"] = 0.0
        self.pin()
        self.assertEqual(self.check(self.rows)["failed"], 0)
        raw = self.trace.read_bytes()
        for token in (b"1e-500", b"1.0000000000000001", b"9007199254740993.0"):
            self.trace.write_bytes(raw.replace(b'"disk": 0.0', b'"disk": ' + token))
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, "precision"):
                review(self.plan, self.trace, self.key, self.rev, self.profile)

    def test_unexpected_recording_errors(self):
        self.rows[1]["evidence"]["error"] = "missing event"
        self.rows[2]["errors"] = ["read failed"]
        self.assertEqual(self.check(self.rows)["failed"], 2)

    def test_stale_mixed_skipped_or_extra_events(self):
        for rows in ([], self.rows[1:], self.rows[:-1], self.rows + self.rows[-1:]):
            with self.assertRaises(ValueError):
                self.check(rows)
        for patch in (dict(id="other"), dict(revision="b"*40), dict(frame=2), dict(frame=True),
                      dict(profile="gameview-other"), dict(evidence={}), dict(evidence=dict(value=float("nan")))):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.check(self.rows[:2] + [dict(self.rows[2], **patch)] + self.rows[3:])

    def test_unpinned_empty_or_ambiguous_expectations(self):
        self.plan.write_bytes(self.plan.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.check(self.rows)
        self.steps[0]["expect"] = {}
        self.pin()
        with self.assertRaisesRegex(ValueError, "expected fields"):
            self.check(self.rows)
        self.plan.write_bytes(b'{"profile":"x","profile":"gameview-phone","steps":[]}')
        self.key = hashlib.sha256(self.plan.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "duplicate key"):
            self.check(self.rows)


if __name__ == "__main__":
    unittest.main()
