"""Validate exact preview files against the designer's delivered frame index."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys


class InternalCapture(ValueError):
    """Verified capture that contains QA-only controls."""


def distinct(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f"duplicate preview entry: {key}")
        result[key] = value
    return result


def check_player(path, item, revision, raw_image):
    """Check a measured GameView tree before sharing a player-facing preview."""
    from PIL import Image
    image_hash = hashlib.sha256(raw_image).hexdigest()
    if not isinstance(item, dict) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("player frames require a paired index and full revision")
    evidence = path.with_suffix(".json")
    if evidence.is_symlink() or evidence.resolve(strict=True) != evidence:
        raise ValueError("use an adjacent, non-linked measurement file")
    raw = evidence.read_bytes()
    if hashlib.sha256(raw).hexdigest() != item.get("measurements_sha256"):
        raise ValueError(f"{path.name}: stale measurement file")
    frame = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=distinct)
    if (not isinstance(frame, dict) or frame.get("revision") != revision
            or any(not isinstance(item.get(k), str) or not item[k].strip() or frame.get(k) != item[k]
                   for k in ("state", "profile"))
            or ("revision" in item and item["revision"] != revision)
            or frame.get("pngSha256", image_hash) != image_hash):
        raise ValueError(f"{path.name}: wrong state, profile, revision or frame hash")
    if ("frame" in item or "frame" in frame or "pngSha256" in frame) and (
            type(frame.get("frame")) is not int or frame["frame"] < 0
            or type(item.get("frame")) is not int or frame["frame"] != item["frame"]
            or frame.get("pngSha256") != image_hash):
        raise ValueError(f"{path.name}: wrong render frame")
    size = frame.get("size")
    if not isinstance(size, list) or len(size) != 2 or not all(type(v) is int and v > 0 for v in size):
        raise ValueError("expected measured viewport size")
    if "size" in item and (item["size"] != size or any(type(v) is not int for v in item["size"])):
        raise ValueError("index size differs from measured viewport")
    try:
        with Image.open(io.BytesIO(raw_image)) as image:
            if list(image.size) != size or image.format != "PNG":
                raise ValueError(f"{path.name}: require original GameView PNG and measured dimensions")
            image.verify()
        with Image.open(io.BytesIO(raw_image)) as image:
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"{path.name}: invalid GameView image") from exc
    patterns = item.get("exclude_paths", [])
    if not isinstance(patterns, list) or any(not isinstance(p, str) or not p.strip() for p in patterns):
        raise ValueError("invalid internal control paths")
    matched, measured = [], False
    forbidden = {"devconsole", "cheatmenu", "qatools"}

    def normalized(token):
        text = re.sub(r"<[^>]*>", "", token.casefold()).strip()
        text = re.sub(r"(?:#-?[0-9]+(?::-?[0-9]+)?|\[[0-9]+\]|\(clone\))+$", "", text)
        return re.sub(r"[\s_:-]+", "", text)

    def internal(token):
        label = normalized(token)
        return "debug" in label or "отладк" in label or label in forbidden

    for key, node in frame.items():
        if not isinstance(node, dict) or key == "shadowLayers":
            continue
        paths = [key]
        if "path" in node:
            if not isinstance(node["path"], str):
                raise ValueError("invalid measured node path")
            paths.append(node["path"])
        if (any(internal(token) for name in paths for token in name.split("/"))
                or (isinstance(node.get("text"), str) and internal(node["text"]))
                or any(name == p or name.startswith(p.rstrip("/") + "/") for p in patterns for name in paths)):
            matched.append(key)
        rect = node.get("ink")
        if ("/" in key and isinstance(rect, list) and len(rect) == 4
                and all(type(v) in (int, float) and math.isfinite(v) for v in rect)
                and rect[2] > rect[0] and rect[3] > rect[1]):
            measured = True
    if not measured:
        raise ValueError(f"{path.name}: missing measured visual tree")
    if matched or internal(frame["state"]):
        raise InternalCapture(f"{path.name}: internal QA state or controls in player preview {matched[:3]}")


def selection(index, digest, folder, requested, corrections):
    data = index.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("frame index differs from delivery manifest")
    frames = json.loads(data, object_pairs_hook=distinct)
    if not isinstance(frames, dict) or not frames:
        raise ValueError("empty preview inventory")
    base = folder.resolve(strict=True)
    overlay = corrections.resolve(strict=True) if corrections is not None else None
    if not base.is_dir() or (overlay is not None and not overlay.is_dir()):
        raise ValueError("preview roots must be directories")
    names = list(frames) if requested is None else requested
    if not names or len(set(names)) != len(names):
        raise ValueError("empty or duplicated selection")
    return frames, names, base, overlay


def verified_file(frames, name, base, overlay, player_revision):
    if not isinstance(name, str) or name not in frames:
        raise ValueError(f"unlisted frame: {name}")
    item = frames[name]
    expected = item.get("sha256") if isinstance(item, dict) and player_revision is not None else item
    if not isinstance(expected, str):
        raise ValueError(f"{name}: paired index requires --player-revision")
    relative = Path(name)
    if (relative.drive or relative.is_absolute() or ".." in relative.parts
            or relative.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
            or not re.fullmatch("[0-9a-f]{64}", expected)):
        raise ValueError(f"invalid preview entry: {name}")
    # Select the explicitly supplied replacement before verifying. Never
    # fall back to an older matching frame when a replacement is corrupt.
    root = base
    if overlay is not None:
        candidates = [overlay / relative]
        if player_revision is not None:
            candidates.append(candidates[0].with_suffix(".json"))
        for candidate in candidates:
            try:
                candidate.lstat()
            except FileNotFoundError:
                continue
            root = overlay
            break
    path = (root / relative).resolve(strict=True)
    if root not in path.parents or not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"invalid preview path: {name}")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != expected:
        raise ValueError(f"stale or changed preview: {name}")
    if player_revision is not None:
        if path != root / relative:
            raise ValueError("player frames must reside in the selected run")
        check_player(path, item, player_revision, payload)
    return path


def verify(index, digest, folder, requested, corrections=None, *, player_revision=None):
    frames, names, base, overlay = selection(index, digest, folder, requested, corrections)
    return [verified_file(frames, name, base, overlay, player_revision) for name in names]


def classify(index, digest, folder, revision, corrections=None):
    """Inventory only. Publication still requires an explicit checked selection."""
    frames, names, base, overlay = selection(index, digest, folder, None, corrections)
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("classification requires the full player revision")
    technical, candidates = [], []
    for name in names:
        try:
            verified_file(frames, name, base, overlay, revision)
        except InternalCapture:
            technical.append(name)
        else:
            candidates.append(name)
    return dict(diagnostic_only=True, revision=revision, count=len(names),
                technical=technical, candidates=candidates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--index-sha256", required=True)
    parser.add_argument("--frames", nargs="+")
    parser.add_argument("--corrections", type=Path, help="directory of reviewed replacements by exact name")
    parser.add_argument("--player-revision", help="verify indexed GameView measurements and screen internal controls")
    parser.add_argument("--classify", action="store_true", help="diagnose the entire player index without issuing a selection")
    args = parser.parse_args()
    if args.classify and (args.frames or not args.player_revision):
        parser.error("--classify requires --player-revision and the complete index without --frames")
    try:
        if args.classify:
            result = classify(args.index, args.index_sha256, args.folder, args.player_revision, args.corrections)
            print(json.dumps(result))
            return 1 if result["technical"] else 0
        paths = verify(args.index, args.index_sha256, args.folder, args.frames, args.corrections,
                       player_revision=args.player_revision)
    except (OSError, ValueError, TypeError, OverflowError, ImportError) as error:
        print(error, file=sys.stderr)
        return 2 if args.classify else 1
    print(json.dumps({"count": len(paths), "selected": [str(p) for p in paths] if args.frames else []}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
