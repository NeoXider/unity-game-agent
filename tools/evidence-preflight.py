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


def plan(root, inventory):
    """Plan references only. The caller must independently verify live uploads and authorization."""
    root = root.resolve(strict=True)
    images = inventory["images"]
    reports = inventory["reports"]
    if not images or not reports:
        raise ValueError("supply selected images and all referring reports")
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
        with Image.open(BytesIO(source(root, item))) as frame:
            ext = {"JPEG": ".jpg", "PNG": ".png"}.get(frame.format)
            if not ext or Path(item["name"]).suffix.lower() not in ({".jpg", ".jpeg"} if ext == ".jpg" else {ext}):
                raise ValueError("expected a matching PNG or JPEG")
            frame.verify()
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
    return {"preview_only": True, "images": len(images), "reports": drafts, "mapping": mapping,
            "references": sum(sum(v["references"].values()) for v in mapping.values())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        inventory = json.loads(args.inventory.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
        preview = plan(args.root, inventory)
        if args.out:
            with args.out.open("x", encoding="utf-8") as output:
                json.dump(preview, output, ensure_ascii=False, indent=2)
        print(f"Preview only: {preview['images']} images, {len(preview['reports'])} reports, "
              f"{preview['references']} references. No remote changes.")
    except (ValueError, KeyError, TypeError, OSError, AttributeError, Image.DecompressionBombError) as error:
        print(f"Review transfer blocked: {error}", file=sys.stderr)
        sys.exit(2)
