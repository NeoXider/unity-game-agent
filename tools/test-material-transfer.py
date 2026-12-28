import base64
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest


download = runpy.run_path(str(Path(__file__).with_name("material_transfer.py")))["download"]


class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "kit.zip"
        self.data = b"abcdefghij"
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.url = "/api/task-files/f_" + "1"*32
        self.rev = 0
        self.pages = []
        self.confirmed = False
        self.conflicts = [4, 10]
        self.extra = {}

    def fetch(self, **kw):
        return download(self.call, "card", self.url, self.sha, len(self.data), self.path, **kw)

    def call(self, name, args):
        self.assertEqual(args["id"], "card")
        if args.get("view") == "items":
            row = {"index": 7 + self.rev, "name": "kit.zip", "url": self.url}
            if self.rev:
                row.update(self.extra)
            return dict(ok=True, id="card", rev=str(self.rev), attachments=[row])
        self.assertEqual((args["index"], args["rev"]), (7+self.rev, str(self.rev)))
        start = args.get("offset", 0) if name == "task_work_get" else len(self.data)
        self.assertEqual(args.get("proof"), str(start) if start else None)
        if self.conflicts and start == self.conflicts[0]:
            self.conflicts.pop(0)
            self.rev += 1
            return dict(ok=False, error={"status": 409})
        if name == "task_file_confirm":
            self.assertEqual(args["stage"], "downloaded")
            self.assertEqual(args["revision"], self.sha)
            self.assertEqual(self.path.read_bytes(), self.data)
            self.confirmed = True
            return dict(ok=True)
        self.pages.append(start)
        data = self.data[start:start+4]
        end = start + len(data)
        return dict(ok=True, id="card", name="kit.zip", size=len(self.data), offset=start,
                    next_offset=end if end < len(self.data) else None, sha256=self.sha,
                    download_proof=str(end), content_base64=base64.b64encode(data).decode())

    def test_resume_and_receipt_after_reindex(self):
        self.assertEqual(self.fetch()["refreshes"], 2)
        self.assertEqual(self.pages, [0, 4, 8])
        self.assertTrue(self.confirmed)

    def test_replacement_and_conflict_loop_stop(self):
        self.extra = {"url": self.url + "-new"}
        with self.assertRaisesRegex(ValueError, "replaced"):
            self.fetch()
        self.assertFalse(self.path.exists())
        self.extra = {}
        self.conflicts = [0, 0]
        with self.assertRaisesRegex(ValueError, "limit"):
            self.fetch(max_refresh=1)
        self.assertFalse(self.confirmed)

    def test_no_overwrite_or_false_receipt(self):
        self.data = b"corrupted!"
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.fetch()
        self.assertFalse(self.path.exists())
        self.assertFalse(self.confirmed)
        self.path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.fetch()
        self.assertEqual(self.path.read_bytes(), b"keep")

    def test_one_missing_page_proof_preserves_verified_prefix(self):
        original = self.call
        missing = [4]

        def interrupted(name, args):
            result = original(name, args)
            if missing and result.get("offset") == missing[0]:
                missing.pop()
                del result["download_proof"]
                result["content_base64"] = "discard this response"
            return result

        self.call = interrupted
        result = self.fetch()
        self.assertEqual(self.pages, [0, 4, 4, 8])
        self.assertEqual(result["page_retries"], 1)
        self.assertEqual(result["refreshes"], 2)
        self.assertTrue(self.confirmed)

    def test_permanent_missing_proof_is_bounded(self):
        original = self.call

        def missing(name, args):
            result = original(name, args)
            if result.get("offset") == 4:
                result.pop("download_proof")
            return result

        self.call = missing
        with self.assertRaisesRegex(ValueError, "at byte 4"):
            self.fetch()
        self.assertEqual(self.pages, [0, 4, 4])
        self.assertFalse(self.path.exists())
        self.assertFalse(self.confirmed)

    def test_denial_and_malformed_pages_stop(self):
        original = self.call
        for changes in (dict(ok=False, error={"status":403}), dict(download_proof=""),
                        dict(offset=8), dict(next_offset=7), dict(size=90),
                        dict(sha256="0"*64), dict(content_base64="invalid!")):
            def bad(name, args):
                result = original(name, args)
                if args.get("view") == "file":
                    result.update(changes)
                return result
            self.call = bad
            with self.assertRaises(ValueError):
                self.fetch()
            self.assertFalse(self.path.exists())
            self.assertFalse(self.confirmed)


if __name__ == "__main__":
    unittest.main()
