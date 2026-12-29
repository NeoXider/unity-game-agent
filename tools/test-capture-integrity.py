import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

try:
    from compression.zstd import compress
except ImportError:
    try:
        import zstandard
        compress = zstandard.ZstdCompressor(write_checksum=True).compress
    except ImportError:
        compress = None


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

    def clip(self, folder):
        rows = [dict(revision=REV, profile="phone", name=folder.name, file=f"{i:05}.jpg",
                     frame=20+i*3, t=i/10, game=i//2) for i in range(5)]
        self.write(folder, rows)
        return rows

    def test_clip_is_explicit_and_never_qualifies_for_action_retention(self):
        folder, _ = self.capture("menu")
        self.assertEqual(audit([folder], REV, "phone", clip_size=[32, 24])["invalid"], ["menu"])
        self.clip(folder)
        self.assertEqual(audit([folder], REV, "phone")["retake"], ["menu"])
        for size in ([], [32], [32, 0], [32, True]):
            with self.assertRaises(ValueError):
                audit([folder], REV, "phone", clip_size=size)
        args = [sys.executable, "-B", SCRIPT, folder, "--revision", REV, "--profile", "phone", "--clip-size"]
        for width, code in [(32, 0), (33, 1)]:
            proc = subprocess.run([*args, str(width), "24"], capture_output=True, text=True)
            self.assertEqual(proc.returncode, code, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report["scope"], "clip_integrity_only")
            self.assertEqual(report["invalid"], ["menu"] if code else [])
            self.assertNotIn("retain", report)
            self.assertNotIn("actions", report)

    def test_clip_requires_exact_identity_and_increasing_samples(self):
        folder, _ = self.capture("intro")
        rows = self.clip(folder)
        for change in (dict(name="menu"), dict(profile="tablet"), dict(revision=REV[:8]), dict(tag="intro"),
                       dict(file="00003.jpg"), dict(frame=23), dict(frame=22), dict(frame=True),
                       dict(t=.1), dict(t=.09), dict(t=float("nan")), dict(game=-1)):
            with self.subTest(change=change):
                edited = rows.copy()
                edited[2] = dict(rows[2], **change)
                self.write(folder, edited)
                self.assertEqual(audit([folder], REV, "phone", clip_size=(32, 24))["invalid"], ["intro"])
        rows[3]["game"] = .9
        self.write(folder, rows)
        self.assertEqual(audit([folder], REV, "phone", clip_size=(32, 24))["invalid"], ["intro"])

    def test_clip_archive_checks_each_digest_and_decoded_size(self):
        folder, meta = self.archived("calendar")
        self.clip(folder)
        report = audit([folder], REV, "phone", clip_size=[32, 24])
        self.assertEqual(report["clips"]["calendar"]["images"], 5)
        self.assertEqual(audit([folder], REV, "phone", clip_size=[32, 23])["invalid"], ["calendar"])
        meta["files"]["00004.jpg"] = "0"*64
        (folder / "frames.sha256.json").write_text(json.dumps(meta))
        self.assertEqual(audit([folder], REV, "phone", clip_size=[32, 24])["invalid"], ["calendar"])

    def archived(self, tag, ext="jpg", edit=None, truncate=False):
        if compress is None:
            self.skipTest("no zstd codec for archive fixtures")
        raw, rows = self.capture(tag, ext=ext)
        folder = self.root / "packed" / tag
        folder.mkdir(parents=True)
        self.write(folder, rows)
        members = []
        for row in rows:
            info = tarfile.TarInfo(row["file"])
            body = (raw / info.name).read_bytes()
            info.size = len(body)
            members.append((info, body))
        if edit:
            edit(members)
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            for info, body in members:
                tar.addfile(info, io.BytesIO(body))
        packed = compress(buf.getvalue())
        if truncate:
            packed = packed[:-1]
        (folder / "frames.tar.zst").write_bytes(packed)
        files = {info.name: hashlib.sha256(body).hexdigest() for info, body in members}
        meta = dict(revision=REV, files=files, archive=hashlib.sha256(packed).hexdigest(),
                    packed=len(packed), original=sum(len(body) for _, body in members))
        (folder / "frames.sha256.json").write_text(json.dumps(meta))
        return folder, meta

    def test_archive_roundtrip_no_extraction_or_mixed_fallback(self):
        for ext in ("jpg", "png"):
            folder, _ = self.archived(ext, ext=ext)
            before = set(folder.iterdir())
            result = audit([folder], REV, "phone")
            self.assertEqual(result["retain"], [ext], result)
            self.assertEqual(result["actions"][ext]["images"], 5)
            self.assertEqual(set(folder.iterdir()), before)
            for frame in (self.root / ext).glob("*." + ext):
                (folder / frame.name).write_bytes(frame.read_bytes())
            self.assertIn("mixed", self.issues(folder))
        for i, name in enumerate(("frames.tar.zst", "frames.sha256.json", "FRAMES.TAR.ZST")):
            raw, _ = self.capture(f"incomplete-{i}")
            (raw / name).write_bytes(b"")
            self.assertIn("incomplete", self.issues(raw))

    def test_archive_hashes_sizes_identity_and_inventory(self):
        folder, meta = self.archived("index")
        index = folder / "frames.sha256.json"
        files = meta["files"]
        missing = dict(files)
        missing.pop("00003.jpg")
        for changes in [dict(revision="b"*40), dict(archive="0"*64), dict(packed=meta["packed"]+1),
                        dict(original=meta["original"]+1), dict(files=missing), dict(files=None),
                        dict(files={**missing, "00005.jpg": files["00003.jpg"]}),
                        dict(files={**files, "00004.jpg": "0"*64})]:
            with self.subTest(field=next(iter(changes))):
                index.write_text(json.dumps(dict(meta, **changes)))
                report = audit([folder], REV, "phone")
                self.assertEqual(report["retake"], ["index"])
                self.assertEqual(report["actions"]["index"]["images"], 0)
        index.write_text('{"files":{},' + json.dumps(meta)[1:])
        self.assertIn("duplicate key", self.issues(folder))

    def test_archive_rejects_nonregular_duplicate_extra_and_invalid_frames(self):
        def duplicate(members):
            members.append(members[-1])

        def damaged(members):
            info, body = members[-1]
            body = body[:-10]
            info.size = len(body)
            members[-1] = info, body

        for tag, edit in [("duplicate", duplicate), ("damaged", damaged),
                          ("nested", lambda m: setattr(m[0][0], "name", "../00000.jpg")),
                          ("link", lambda m: setattr(m[0][0], "type", tarfile.SYMTYPE)),
                          ("hard", lambda m: setattr(m[0][0], "type", tarfile.LNKTYPE)),
                          ("directory", lambda m: setattr(m[0][0], "type", tarfile.DIRTYPE)),
                          ("order", lambda m: m.reverse())]:
            with self.subTest(tag=tag):
                folder, _ = self.archived(tag, edit=edit)
                issues = self.issues(folder)
                self.assertTrue(issues)
                if tag == "damaged":
                    self.assertIn("00004.jpg", issues)

    def test_archive_log_still_requires_completed_action(self):
        folder, _ = self.archived("unfinished")
        rows = [json.loads(line) for line in (folder / "times.ndjson").read_bytes().splitlines()]
        rows[-1]["Playing"] = True
        self.write(folder, rows)
        self.assertIn("idle", self.issues(folder))

    def test_archive_truncation_and_missing_codec_fail_closed(self):
        folder, _ = self.archived("truncated", truncate=True)
        self.assertTrue(self.issues(folder))
        good, _ = self.archived("complete")
        with patch.dict(sys.modules, {"compression": None, "zstandard": None}):
            self.assertIn("zstd", self.issues(good))
            self.assertFalse(self.issues(self.root / "complete"))

    def test_archive_optional_zstandard_reader(self):
        try:
            import zstandard
        except ImportError:
            self.skipTest("optional zstandard package unavailable")
        good, _ = self.archived("optional")
        broken, _ = self.archived("optional-truncated", truncate=True)
        with patch.dict(sys.modules, {"compression": None}):
            self.assertFalse(self.issues(good))
            self.assertTrue(self.issues(broken))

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
