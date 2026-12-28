"""Read-only preflight for five LogicAtlas concept pairs and their delivery receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

from PIL import Image


ui = runpy.run_path(str(Path(__file__).with_name("ui-review.py")))
NAME = re.compile(r"concept-([1-5])-(menu|gameplay)\.(png|jpe?g|webp)", re.I)
SLOTS = {(i, view) for i in "12345" for view in ("menu", "gameplay")}
FORMATS = {"png": "PNG", "webp": "WEBP", "jpg": "JPEG", "jpeg": "JPEG"}


def inventory(folder):
    files, frames, sizes = {}, set(), {}
    for path in sorted(folder.iterdir()):
        match = NAME.fullmatch(path.name)
        if not match:
            continue
        slot = match[1], match[2].lower()
        if slot in files:
            raise ValueError(f"duplicate concept slot: {path.name}")
        if path.is_symlink() or not path.is_file() or path.resolve().parent != folder.resolve():
            raise ValueError(f"expected a regular image: {path.name}")
        with Image.open(path) as im:
            if im.format != FORMATS[match[3].lower()] or getattr(im, "is_animated", False):
                raise ValueError(f"expected matching still image: {path.name}")
            im.verify()
        size, pixels = ui["inspect"](path)
        key = (*size, pixels)
        if key in frames:
            raise ValueError(f"repeated image pixels: {path.name}")
        if sizes.setdefault(slot[0], size) != size:
            raise ValueError(f"menu and gameplay dimensions differ for pair {slot[0]}")
        frames.add(key)
        files[slot] = dict(name=path.name, size=path.stat().st_size,
                           sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if set(files) != SLOTS:
        raise ValueError(f"missing slots: {sorted(SLOTS - files.keys())}")
    return {entry["name"]: entry for entry in files.values()}


def delivery(files, task, receipt, card):
    if (not task or card.get("id") != task or receipt.get("task") != task
            or card.get("ok", True) is not True or not ui["required"](card, "rev")):
        raise ValueError("use the current card and the receipt for the same task")
    active = ui["unique_map"](card["attachments"], ["url"])
    uploads = ui["unique_map"](receipt["attachments"], ["name"])
    if set(uploads) != {(name,) for name in files}:
        raise ValueError("receipt must cover the exact ten images")
    for name, local in files.items():
        upload = uploads[name,]
        url = ui["required"](upload, "url")
        row = active.get((url,), {})
        if (not re.fullmatch(r"/api/task-files/f_[0-9a-f]{32}", url)
                or row.get("name") != name or row.get("image") is not True
                or upload.get("image") is not True
                or any(upload.get(field) != value for field, value in local.items())):
            raise ValueError(f"missing or changed uploaded image: {name}")


def load(path):
    data = sys.stdin.buffer.read() if str(path) == "-" else path.read_bytes()
    # Windows PowerShell redirects the CLI result as UTF-16 with a BOM.
    return json.loads(data, object_pairs_hook=ui["distinct_keys"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--task")
    parser.add_argument("--receipt", type=Path, help="tasks deliver concepts result")
    parser.add_argument("--card", type=Path, help="task_work_get items object or - for stdin")
    args = parser.parse_args()
    try:
        files = inventory(args.folder)
        scope = "local only"
        if any(v is not None for v in (args.task, args.receipt, args.card)):
            if not (args.task and args.receipt and args.card) or args.receipt == args.card:
                raise ValueError("supply --task, --receipt and --card together with separate inputs")
            delivery(files, args.task, load(args.receipt), load(args.card))
            scope = "file hashes and card links matched"
        print(f"5 pairs / 10 distinct frames, {scope}. Visual review and human selection are separate.")
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, OSError, SyntaxError,
            Image.DecompressionBombError) as exc:
        print(f"Concept check failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
