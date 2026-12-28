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


def check_card(inventory, card, task_id):
    """Match stored IDs and positions before any proposed transfer. Never authorize a write."""
    if not task_id or not isinstance(card, dict) or card.get("id") != task_id:
        raise ValueError("supply the expected task ID and its task_work_get result")
    rows = card.get("attachments")
    rev = card.get("rev")
    if not isinstance(rev, str) or not rev.strip() or not isinstance(rows, list) or card.get("ok", True) is not True:
        raise ValueError("incomplete card snapshot")
    for pos, row in enumerate(rows):
        if type(row.get("index")) is not int or row["index"] != pos:
            raise ValueError("attachment order is stale or incomplete")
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
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--copies", type=Path, help="inventory of downloaded report and image copies")
    parser.add_argument("--card", type=Path, help="fresh task_work_get JSON, or - for stdin")
    parser.add_argument("--task-id", help="expected LogicAtlas card ID for --card")
    args = parser.parse_args()
    try:
        inventory = json.loads(args.inventory.read_bytes(), object_pairs_hook=unique)
        card = None
        if args.card is not None:
            data = sys.stdin.buffer.read() if str(args.card) == "-" else args.card.read_bytes()
            card = json.loads(data, object_pairs_hook=unique)
            if not isinstance(card, dict) or not args.task_id:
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
