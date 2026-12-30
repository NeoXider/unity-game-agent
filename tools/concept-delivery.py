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


def slot(name):
    match = NAME.fullmatch(name.strip())
    return (match[1], match[2].lower()) if match else None


def visible_files(task, card):
    """Use the last stored attachment for each pair and view, as shown on the card."""
    pages = card if isinstance(card, list) else [card]
    if not task or not pages or any(page.get("id") != task for page in pages):
        raise ValueError("use the current card and the receipt for the same task")
    preflight = runpy.run_path(str(Path(__file__).with_name("evidence-preflight.py")))
    entries, _ = preflight["complete_card"](pages, task)
    current, manifest, urls = {}, None, set()
    for item in entries:
        url = item.get("url")
        if not isinstance(url, str) or not re.fullmatch(r"/api/task-files/f_[0-9a-f]{32}", url):
            continue  # The design picker does not display external links.
        name = ui["required"](item, "name")
        key = slot(name)
        if not key and name.strip().lower() != "asset-manifest.json":
            continue
        if url in urls:
            raise ValueError("ambiguous repeated concept URL")
        urls.add(url)
        if key:
            current[key] = item
        else:
            manifest = item
    return current, manifest


def compare(current, source):
    item = current.get(slot(source["name"])) or {}
    if (item.get("image") is not True or source.get("image", True) is not True
            or type(source.get("size")) is not int or source["size"] <= 0
            or type(item.get("size")) is not int
            or not re.fullmatch("[0-9a-f]{64}", source.get("sha256", ""))
            or any(item.get(field) != source.get(field) for field in ("name", "url", "size", "sha256"))):
        raise ValueError(f"missing or changed uploaded image: {source['name']}")


def delivery(files, task, receipt, card):
    if receipt.get("task") != task:
        raise ValueError("use the current card and the receipt for the same task")
    current, _ = visible_files(task, card)
    uploads = ui["unique_map"](receipt["attachments"], ["name"])
    if set(uploads) != {(name,) for name in files}:
        raise ValueError("receipt must cover the exact ten images")
    for name, local in files.items():
        upload = uploads[name,]
        if upload.get("image") is not True or any(upload.get(k) != v for k, v in local.items()):
            raise ValueError(f"missing or changed uploaded image: {name}")
        compare(current, upload)


def recheck_manifest(data, task, card):
    """Check an existing delivery without claiming a new visual or generation review."""
    current, manifest = visible_files(task, card)
    if (not manifest or manifest.get("image") is not False
            or type(manifest.get("size")) is not int or manifest["size"] != len(data)
            or manifest.get("sha256") != hashlib.sha256(data).hexdigest()):
        raise ValueError("use the current asset-manifest.json bytes from this card")
    doc = json.loads(data, object_pairs_hook=ui["distinct_keys"])
    if (not isinstance(doc, dict) or not {"task", "task_id"}.intersection(doc)
            or any(doc[k] != task for k in ("task", "task_id") if k in doc)):
        raise ValueError("manifest task differs from the current card")
    keys = {"files", "frames"}.intersection(doc)
    images = doc[keys.pop()] if len(keys) == 1 else None
    if not isinstance(images, list) or len(images) != len(SLOTS):
        raise ValueError("expected one manifest list of exactly ten frames")
    seen, hashes, sizes = set(), set(), {}
    for image in images:
        key = slot(image["name"])
        if not key or key in seen or image["sha256"] in hashes:
            raise ValueError("missing, repeated or unexpected concept frame")
        seen.add(key)
        hashes.add(image["sha256"])
        size = image["width"], image["height"]
        if not all(type(v) is int and v > 0 for v in size) or sizes.setdefault(key[0], size) != size:
            raise ValueError("invalid or mismatched pair dimensions")
        compare(current, image)
    return sum(row["size"] for row in images)


def load(path):
    data = sys.stdin.buffer.read() if str(path) == "-" else path.read_bytes()
    # Windows PowerShell redirects the CLI result as UTF-16 with a BOM.
    return json.loads(data, object_pairs_hook=ui["distinct_keys"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--manifest", type=Path, help="recheck existing delivery metadata using the original manifest bytes")
    parser.add_argument("--task")
    parser.add_argument("--receipt", type=Path, help="tasks deliver concepts result")
    parser.add_argument("--card", type=Path, help="task_work_get items object or - for stdin")
    args = parser.parse_args()
    try:
        if args.manifest is not None:
            if (args.folder or args.receipt or not args.task or not args.card or args.card == args.manifest):
                parser.error("use --manifest with --task and --card alone")
            total = recheck_manifest(args.manifest.read_bytes(), args.task, load(args.card))
            print(f"Card metadata only: 5 pairs, 10 matching file hashes, {total} bytes. "
                  "Does not verify image pixels, art quality or human approval.")
            return 0
        if not args.folder:
            parser.error("provide an exports folder or --manifest")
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
