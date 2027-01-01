"""Read-only local preflight for moving linked LogicAtlas QA screenshots. Python 3.9+, Pillow."""
import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
import re
import sys

from PIL import Image


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate inventory field {key}")
        result[key] = value
    return result


def source(root, item):
    relative = Path(item["path"])
    if relative.is_absolute() or relative.drive or ".." in relative.parts:
        raise ValueError("use relative paths inside the evidence directory")
    path = (root / relative).resolve(strict=True)
    if root not in path.parents or path.name != item["name"]:
        raise ValueError("file outside the inventory or changed filename")
    if not path.is_file() or path.stat().st_size > 5 * 1024**2:
        raise ValueError(f"invalid or oversized file {relative}")
    data = path.read_bytes()
    if not data or hashlib.sha256(data).hexdigest() != item["sha256"]:
        raise ValueError(f"source hash mismatch for {relative}")
    return data


# Manual callers from earlier installations used 100. Live cards always supply
# their project setting. Reducing a setting preserves all existing attachments.
LEGACY_ATLAS_TASK_LIMIT = 100
MAX_ATLAS_TASK_LIMIT = 1000
QA_SLOTS = 2


def capacity(occupied, limit, pending):
    """The extra reserved audit attachment counts as used, never as ordinary capacity."""
    if (any(type(x) is not int for x in (occupied, limit, pending))
            or not 1 <= limit <= MAX_ATLAS_TASK_LIMIT
            or not 0 <= occupied <= MAX_ATLAS_TASK_LIMIT + 1 or pending < 0):
        raise ValueError("use valid attachment limit, occupied and pending counts")
    free = max(0, limit - occupied)
    over = max(0, occupied - limit)
    needed = pending + QA_SLOTS
    projected = occupied + needed
    missing = max(0, projected - limit)
    message = None
    if missing:
        message = (f"LogicAtlas handoff blocked. {free} attachment slots available, "
                   f"need {pending} for delivery and {QA_SLOTS} for independent QA. "
                   f"Occupied {occupied}/{limit}. Short by {missing} ordinary slots.")
        if needed > limit:
            message += " Even an empty card cannot fit this handoff. Review the delivery plan or project limit."
    warning = None
    if 5 * projected >= 4 * limit:
        warning = (f"Projected LogicAtlas attachment use is {projected}/{limit}, including "
                   f"{QA_SLOTS} independent QA slots.")
    return dict(occupied=occupied, limit=limit, available=free, over_limit=over, pending=pending,
                projected=projected, capacity_warning=warning, fits_empty=needed <= limit,
                minimum_limit=projected if projected <= MAX_ATLAS_TASK_LIMIT else None,
                for_qa=QA_SLOTS, short_by=missing, handoff_block=message)


def page_capacity(page, task_id, pending):
    if (not isinstance(page, dict) or page.get("ok") is not True
            or not isinstance(task_id, str) or not task_id.strip() or page.get("id") != task_id
            or not isinstance(page.get("rev"), str) or not page["rev"].strip()):
        raise ValueError("expected a successful task_work_get page for the selected task")
    status = capacity(page.get("attachment_count"), page.get("attachment_limit"), pending)
    if type(page.get("attachment_remaining")) is not int or page["attachment_remaining"] != status["available"]:
        raise ValueError("inconsistent attachment counters")
    entries = page.get("attachments")
    if not isinstance(entries, list) or (not entries and status["occupied"]) or "next_offset" not in page:
        raise ValueError("missing attachment rows or page offset")
    start = 0
    for i, row in enumerate(entries):
        if not isinstance(row, dict) or type(row.get("index")) is not int:
            raise ValueError("missing attachment index")
        if not i:
            start = row["index"]
        if row["index"] != start + i or not 0 <= row["index"] < status["occupied"]:
            raise ValueError("attachment row disagrees with page counters")
    end = start + len(entries)
    if end < status["occupied"]:
        if type(page["next_offset"]) is not int or page["next_offset"] != end:
            raise ValueError("invalid attachment page offset")
    elif page["next_offset"] is not None:
        raise ValueError("unexpected continuation after last attachment")
    return dict(status, id=task_id, rev=page["rev"])


def read_snapshot(path):
    data = sys.stdin.buffer.read() if str(path) == "-" else path.read_bytes()
    return json.loads(data, object_pairs_hook=unique)


def complete_card(card, task_id):
    """Accept a single complete response or ordered pages from one board revision."""
    pages = card if isinstance(card, list) else [card]
    if not pages:
        raise ValueError("empty attachment pages")
    rows, first = [], None
    for i, page in enumerate(pages):
        meta = page_capacity(page, task_id, 0)
        if first is not None and first != meta:
            raise ValueError("attachment pages use different revisions or counters")
        first = meta
        entries = page.get("attachments")
        if (entries and entries[0]["index"] != len(rows)) or (not entries and len(pages) > 1):
            raise ValueError("attachment order is stale or incomplete")
        rows.extend(entries)
        if (page["next_offset"] is not None) != (i < len(pages) - 1):
            raise ValueError("incomplete attachment snapshot, read through next_offset=null")
    return rows, first["rev"]


def check_card(inventory, card, task_id):
    """Match stored IDs and positions before any proposed transfer. Never authorize a write."""
    rows, rev = complete_card(card, task_id)
    checked = set()
    for group in ("images", "reports"):
        for item in inventory[group]:
            if group == "reports" and "index" not in item and "url" not in item:
                continue  # managed document, verified separately by revision
            index = item.get("index")
            if type(index) is not int or index in checked or not 0 <= index < len(rows):
                raise ValueError("duplicate or missing attachment index")
            row = rows[index]
            url = item.get("url")
            if (not isinstance(url, str) or not re.fullmatch(r"/api/task-files/f_[0-9a-f]{32}", url)
                    or row.get("url") != url or row.get("name") != item.get("name")
                    or row.get("sha256") != item.get("sha256")
                    or row.get("cover") is not False or row.get("image") is not (group == "images")
                    or sum(other.get("url") == url for other in rows) != 1):
                raise ValueError(f"attachment {index} changed, duplicated or protected")
            checked.add(index)
    return dict(id=task_id, rev=rev, occupied=len(rows), checked=len(checked))


def plan(root, inventory, *, card=None, task_id=None):
    """Plan references only. The caller must independently verify live uploads and authorization."""
    root = root.resolve(strict=True)
    images = inventory["images"]
    reports = inventory["reports"]
    if not images or not reports:
        raise ValueError("supply selected images and all referring reports")
    snapshot = check_card(inventory, card, task_id) if card is not None or task_id is not None else None
    mapping, indices, reports_by_id = {}, set(), {}
    for item in reports:
        key = item["id"]
        if not key or key in reports_by_id:
            raise ValueError("missing or duplicate report ID")
        reports_by_id[key] = source(root, item).decode("utf-8-sig")
    for item in images:
        url, index = item["url"], item["index"]
        if (type(index) is not int or index < 0 or index in indices or url in mapping
                or not re.fullmatch(r"/api/task-files/f_[0-9a-f]{32}", url)):
            raise ValueError("invalid or duplicate attachment identity")
        if item.get("cover") is not False:
            raise ValueError("exclude covers and unknown cover status")
        indices.add(index)
        data = source(root, item)
        try:
            with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as frame:
                ext = ".jpg" if frame.format == "JPEG" else ".png"
                if Path(item["name"]).suffix.lower() not in ({".jpg", ".jpeg"} if ext == ".jpg" else {ext}):
                    raise ValueError("expected a matching PNG or JPEG")
                frame.verify()
            # verify() checks PNG integrity but can accept a truncated JPEG scan.
            # Pillow requires reopening the same verified bytes before decoding pixels.
            with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as frame:
                frame.load()
        except (OSError, SyntaxError) as exc:
            raise ValueError(f"cannot decode attachment {index} ({item['name']}): {exc}") from exc
        refs = {key: body.count(url) for key, body in reports_by_id.items() if url in body}
        if not refs or set(refs) != set(item["refs"]):
            raise ValueError(f"unexpected references to attachment {index}")
        mapping[url] = {"index": index, "sha256": item["sha256"], "references": refs,
                        "expected_url": "/api/doc-images/" + item["sha256"] + ext}
    # Refuse partial replacements, including embedded identifiers and unknown link formats.
    drafts = {}
    for report in reports:
        key = report["id"]
        original = reports_by_id[key]
        updated = original
        for url, row in mapping.items():
            updated = updated.replace("](" + url + ")", "](" + row["expected_url"] + ")")
            if url.split("/")[-1] in updated:
                raise ValueError(f"unhandled link in {key}, attachment {row['index']}")
        drafts[key] = {"before": report["sha256"],
                       "preview": hashlib.sha256(updated.encode()).hexdigest()}
    return {"preview_only": True, "checked_card": snapshot, "images": len(images), "reports": drafts, "mapping": mapping,
            "references": sum(sum(v["references"].values()) for v in mapping.values())}


def verify_copies(root, inventory, preview, copies):
    """Match independently downloaded bytes against the freshly recomputed preview."""
    root = root.resolve(strict=True)
    originals = {(root / item["path"]).resolve(strict=True)
                 for group in ("images", "reports") for item in inventory[group]}
    expected = {
        "images": {v["expected_url"]: v["sha256"] for v in preview["mapping"].values()},
        "reports": {k: v["preview"] for k, v in preview["reports"].items()},
    }
    if not isinstance(copies, dict) or copies.keys() != expected.keys():
        raise ValueError("invalid copies inventory")
    for group, hashes in expected.items():
        paths = copies[group]
        if not isinstance(paths, dict) or paths.keys() != hashes.keys():
            raise ValueError(f"download inventory mismatch for {group}")
        for key, digest in hashes.items():
            path = Path(paths[key])
            if path.is_absolute() or path.drive or ".." in path.parts:
                raise ValueError("downloads must stay under the evidence root")
            target = (root / path).resolve(strict=True)
            if (root not in target.parents or not target.is_file() or target.stat().st_size > 5 * 1024**2
                    or any(target.samefile(old) for old in originals)):
                raise ValueError(f"expected a separate download for {key}")
            if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                raise ValueError(f"download differs from preview for {key}")
    return len(expected["images"]), len(expected["reports"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path, nargs="?")
    parser.add_argument("--root", type=Path)
    parser.add_argument("--capacity-only", type=int, metavar="PENDING",
                        help="check room for planned uploads and independent QA using one task_work_get page")
    parser.add_argument("--advisory", action="store_true", help="use a valid capacity forecast during planning")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--copies", type=Path, help="inventory of downloaded report and image copies")
    parser.add_argument("--card", type=Path, help="fresh task_work_get JSON, or - for stdin")
    parser.add_argument("--task-id", help="expected LogicAtlas card ID for --card")
    args = parser.parse_args()
    try:
        if args.capacity_only is not None:
            if not args.card or not args.task_id or any((args.inventory, args.root, args.out, args.copies)):
                parser.error("--capacity-only needs just --card and --task-id")
            status = page_capacity(read_snapshot(args.card), args.task_id, args.capacity_only)
            print(json.dumps(dict(status, preview_only=True, advisory=args.advisory), sort_keys=True))
            sys.exit(2 if status["handoff_block"] and not args.advisory else 0)
        if args.advisory:
            parser.error("--advisory requires --capacity-only")
        if not args.inventory or not args.root:
            parser.error("provide inventory and --root for a transfer plan")
        inventory = json.loads(args.inventory.read_bytes(), object_pairs_hook=unique)
        card = read_snapshot(args.card) if args.card else None
        if args.card is not None and (card is None or not args.task_id):
            raise ValueError("supply --card and --task-id together")
        preview = plan(args.root, inventory, card=card, task_id=args.task_id)
        if args.copies:
            if card is None:
                raise ValueError("use --copies with a fresh --card and --task-id")
            copies = json.loads(args.copies.read_bytes(), object_pairs_hook=unique)
            images, reports = verify_copies(args.root, inventory, preview, copies)
            print(f"Matched local downloads: {images} images and {reports} reports. No deletion authorized.")
        if args.out:
            with args.out.open("x", encoding="utf-8") as output:
                json.dump(preview, output, ensure_ascii=False, indent=2)
        print(f"Preview only: {preview['images']} images, {len(preview['reports'])} reports, "
              f"{preview['references']} references. No remote changes.")
    except (ValueError, KeyError, TypeError, OSError, AttributeError, Image.DecompressionBombError) as error:
        print(f"Review transfer blocked: {error}", file=sys.stderr)
        sys.exit(2)
