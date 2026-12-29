import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

from PIL import Image


SCRIPT = Path(__file__).with_name("capture-integrity.py")
audit = runpy.run_path(str(SCRIPT))["audit"]
REV = "a" * 40


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def capture(self, tag, count=5, trigger=1, busy_until=2, ext="jpg"):
        folder = self.root / tag
        folder.mkdir()
        rows = []
        for i in range(count):
            name = f"{i:05}.{ext}"
            frame = Image.new("RGB", (32, 24), "white")
            frame.putpixel((i % 32, 8), (0, 0, 0))
            frame.save(folder / name)
            busy = trigger <= i < busy_until
            rows.append(dict(revision=REV, profile="phone", tag=tag, file=name, frame=41008+i,
                             t=i/10, game=i/10, width=32, height=24, input=41008+trigger if i >= trigger else -1,
                             Busy=busy, Playing=busy, active=True))
        self.write(folder, rows)
        return folder, rows

    @staticmethod
    def write(folder, rows):
        (folder / "times.ndjson").write_bytes(b"".join(json.dumps(r).encode() + b"\r\n" for r in rows))

    def test_interruption_preserves_other_actions(self):
        good, _ = self.capture("first")
        bad, rows = self.capture("second", 51, trigger=40, busy_until=51)
        self.write(bad, rows[:46])
        with (bad / "times.ndjson").open("ab") as log:
            log.write(b'{"file":"00046.jpg","extra":"'.ljust(323, b"x"))
        result = subprocess.run([sys.executable, "-B", SCRIPT, bad, good, "--revision", REV,
                                 "--profile", "phone"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["retain"], ["first"])
        self.assertEqual(report["retake"], ["second"])
        broken = report["actions"]["second"]
        self.assertEqual((broken["images"], broken["records"]), (51, 46))
        self.assertEqual(broken["last"], dict(frame=41053, input=41048, Busy=True, Playing=True))
        self.assertIn("line 47 (323 bytes)", str(broken["issues"]))
        self.assertIn("00046.jpg", str(broken["issues"]))

    def test_equal_counts_cannot_hide_a_missing_or_damaged_image(self):
        folder, _ = self.capture("swap")
        first = folder / "00000.jpg"
        first.rename(folder / "00009.jpg")
        issues = self.issues(folder)
        self.assertIn("00000.jpg", issues)
        self.assertIn("00009.jpg", issues)
        (folder / "00009.jpg").rename(first)
        first.write_bytes(first.read_bytes()[:-15])
        self.assertIn("00000.jpg", self.issues(folder))

    def test_png_needs_complete_iend_crc(self):
        folder, _ = self.capture("png", ext="png")
        self.assertFalse(self.issues(folder))
        path = folder / "00004.png"
        data = path.read_bytes()
        for damaged in (data[:-1], data[:-4], data[:-1] + b"\x00"):
            with self.subTest(tail=damaged[-4:]):
                path.write_bytes(damaged)
                self.assertIn("00004.png", self.issues(folder))

    def test_idle_deadline_uses_recorded_decimal_seconds(self):
        folder, rows = self.capture("boundary")
        rows[-1]["game"] = .35
        self.write(folder, rows)
        self.assertFalse(self.issues(folder))
        rows[-1]["game"] = .3499999999999999
        self.write(folder, rows)
        self.assertIn("idle", self.issues(folder))

    def test_wrong_identity_sequence_and_missing_completion(self):
        folder, rows = self.capture("tap")
        for index, change in [(1, dict(tag="other")), (1, dict(profile="tablet")),
                              (1, dict(revision="b"*40)), (1, dict(width=24)),
                              (1, dict(file="../00001.jpg")), (1, dict(file="00000.jpg")),
                              (1, dict(frame=41008)), (1, dict(frame=41015)), (2, dict(t=0)),
                              (1, dict(input=41008)), (2, dict(input=-1)),
                              (1, dict(Busy=False, Playing=False)), (4, dict(Playing=True)),
                              (4, dict(Busy=True)), (4, dict(Busy=0)), (4, dict(game=.31)),
                              (4, dict(active=False)), (0, dict(input=41008))]:
            with self.subTest(change=change):
                edited = rows.copy()
                edited[index] = dict(rows[index], **change)
                self.write(folder, edited)
                self.assertTrue(self.issues(folder))

    def test_trailing_records_and_interrupted_idle(self):
        folder, rows = self.capture("extra", 6)
        self.assertIn("after completion", self.issues(folder))
        rows[3]["Busy"] = True
        self.write(folder, rows)
        self.assertIn("idle", self.issues(folder))
        rows[3]["Busy"] = False
        self.write(folder, rows)
        self.assertFalse(self.issues(folder, settle=.25))

    def test_bad_rows_and_absent_action(self):
        folder, _ = self.capture("drop")
        log = folder / "times.ndjson"
        data = log.read_bytes()
        for broken in [b"", b"\n" + data, data + b"[]", data + data.splitlines()[0],
                       data.replace(b'"t": 0.1', b'"t": NaN'),
                       data.replace(b'"t": 0.1', b'"t": 1, "t": 0.1')]:
            with self.subTest(size=len(broken)):
                log.write_bytes(broken)
                self.assertTrue(self.issues(folder))
        self.assertTrue(self.issues(self.root / "missing"))

    def issues(self, folder, settle=.15):
        report = audit([folder], REV, "phone", settle)
        return " ".join(report["actions"][folder.name]["issues"])


if __name__ == "__main__":
    unittest.main()
