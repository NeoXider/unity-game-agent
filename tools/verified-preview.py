"""Validate exact preview files against the designer's delivered frame index."""
import argparse
import hashlib
import io
import json
import math
import os
from pathlib import Path
import re
import stat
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


def excluded_paths(item):
    patterns = item.get("exclude_paths", [])
    if not isinstance(patterns, list) or any(not isinstance(p, str) or not p.strip() for p in patterns):
        raise ValueError("invalid internal control paths")
    return patterns


def excluded(name, patterns):
    return any(name == p or name.startswith(p.rstrip("/") + "/") for p in patterns)


def check_player(path, item, revision, raw_image):
    """Check a measured GameView tree before sharing a player-facing preview."""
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
    check_png(path, raw_image, size)
    patterns = excluded_paths(item)
    matched, measured = [], False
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
                or any(excluded(name, patterns) for name in paths)):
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


def internal(token):
    text = re.sub(r"<[^>]*>", "", token.casefold()).strip()
    text = re.sub(r"(?:#-?[0-9]+(?::-?[0-9]+)?|\[[0-9]+\]|\(clone\))+$", "", text)
    label = re.sub(r"[\s_:-]+", "", text)
    return "debug" in label or "отладк" in label or label in {"devconsole", "cheatmenu", "qatools"}


def check_png(path, raw_image, size):
    from PIL import Image
    try:
        with Image.open(io.BytesIO(raw_image)) as image:
            if list(image.size) != size or image.format != "PNG":
                raise ValueError(f"{path.name}: require original GameView PNG and measured dimensions")
            image.verify()
        with Image.open(io.BytesIO(raw_image)) as image:
            image.load()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError(f"{path.name}: invalid GameView image") from exc


def source_bytes(path, digest):
    """The producer uses hard links. Check the original bytes and reject redirected paths."""
    path = path.absolute()
    if ".." in path.parts or any(":" in p or p.endswith((" ", ".")) for p in path.parts[1:]):
        raise ValueError(f"unsafe source path: {path}")
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f"linked source path: {part}")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"expected regular source file: {path}")
    with path.open("rb") as stream:
        raw = stream.read()
        if (not os.path.samestat(info, os.fstat(stream.fileno())) or not os.path.samestat(info, path.lstat())
                or hashlib.sha256(raw).hexdigest() != digest):
            raise ValueError(f"stale or changed source: {path}")
    return raw


def source_entries(index, digest, revision):
    data = json.loads(source_bytes(index, digest), object_pairs_hook=distinct)
    if (not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision)
            or not isinstance(data, dict) or data.get("revision") != revision
            or not isinstance(data.get("frames"), dict) or not data["frames"]):
        raise ValueError("expected a nonempty source index with the full player revision")
    frames, profiles = {}, {}
    for key, entry in data["frames"].items():
        if (not re.fullmatch(r"gameview-[\w.-]+/[\w-][\w.-]*", key) or key.endswith((".", ".png", ".json"))
                or not isinstance(entry, dict) or type(entry.get("frame")) is not int or entry["frame"] <= 0
                or not isinstance(entry.get("session"), str) or not entry["session"].strip()
                or type(entry.get("probes")) is not int or entry["probes"] < 0
                or any(not isinstance(entry.get(field), str) or not re.fullmatch("[a-f0-9]{64}", entry[field])
                       for field in ("sha256", "measurements", "actions"))):
            raise ValueError(f"invalid or incomplete source entry: {key}")
        if data.get("session", entry["session"]) != entry["session"]:
            raise ValueError(f"{key}: inconsistent source index session")
        excluded_paths(entry)
        profile, state = key.split("/")
        profiles.setdefault(profile, set()).add(state)
        frames[key + ".png"] = entry
    expected = next(iter(profiles.values()))
    if any(states != expected for states in profiles.values()):
        raise ValueError("incomplete source state coverage across profiles")
    return frames


def available_rays(probe, hits):
    """Upper bound only. The producer may filter layers before counting checked rays."""
    if type(probe.get("enabled")) is not bool:
        raise ValueError("missing action probe enabled flag")
    if not probe["enabled"]:
        return 0
    bounds = hits.get(probe["id"])
    if bounds is None:
        return 0
    if (not isinstance(bounds, list) or len(bounds) != 4
            or not all(type(v) in (int, float) and math.isfinite(v) for v in bounds)
            or bounds[2] <= bounds[0] or bounds[3] <= bounds[1]):
        raise ValueError("invalid action hit bounds")
    checked = 0
    for ray in probe.get("rays", []):
        x, y = ray.get("x"), ray.get("y")
        if not all(type(v) in (int, float) and math.isfinite(v) for v in (x, y)):
            raise ValueError("invalid action ray coordinates")
        if bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]:
            checked += 1
    return checked


def check_source(path, item, revision):
    """Verify one pinned PNG, node tree and action export from the same observation."""
    raw_image = source_bytes(path, item["sha256"])
    frame = json.loads(source_bytes(path.with_suffix(".json"), item["measurements"]), object_pairs_hook=distinct)
    actions = json.loads(source_bytes(path.with_suffix(".actions.json"), item["actions"]), object_pairs_hook=distinct)
    if not isinstance(frame, dict) or not isinstance(actions, dict):
        raise ValueError(f"{path.name}: expected measurement and action objects")
    size = [frame.get("width"), frame.get("height")]
    for row in (frame, actions):
        if row.get("session", item["session"]) != item["session"]:
            raise ValueError(f"{path.name}: inconsistent source capture session")
        if (row.get("state") != path.stem or row.get("profile") != path.parent.name
                or row.get("revision") != revision or type(row.get("frame")) is not int or row["frame"] != item["frame"]
                or row.get("pngSha256", item["sha256"]) != item["sha256"]
                or any(type(row.get(k)) is not int or row[k] != n or n <= 0
                       for k, n in zip(("width", "height"), size))):
            raise ValueError(f"{path.name}: wrong source state, profile, revision, frame or viewport")
    dimensions = re.match(r"gameview-(\d+)x(\d+)(?:-|$)", frame["profile"])
    if dimensions and list(map(int, dimensions.groups())) != size:
        raise ValueError(f"{path.name}: profile dimensions differ from viewport")
    check_png(path, raw_image, size)
    nodes = frame.get("nodes")
    if (any(frame.get(k) is not True for k in ("active", "condition", "complete")) or frame.get("errors") != []
            or not isinstance(nodes, list) or not nodes or type(frame.get("nodeCount")) is not int
            or frame["nodeCount"] != len(nodes)):
        raise ValueError(f"{path.name}: incomplete capture or inconsistent nodeCount")
    labels = [frame.get(k) for k in ("state", "screen", "scope", "top")]
    paths, measured = set(), False
    for node in nodes:
        if (not isinstance(node, dict) or not isinstance(node.get("path"), str) or "/" not in node["path"]
                or node["path"] in paths or type(node.get("visible")) is not bool or node.get("error")
                or not isinstance(node.get("name"), str) or not node["name"].strip()):
            raise ValueError(f"{path.name}: invalid measured node")
        paths.add(node["path"])
        labels.extend(node.get(k) for k in ("path", "name", "txt", "text"))
        rect = node.get("rect")
        if (not isinstance(rect, list) or len(rect) != 4
                or not all(type(v) in (int, float) and math.isfinite(v) for v in rect)):
            raise ValueError(f"{path.name}: invalid node rect")
        if (node["visible"] and max(0, rect[0]) < min(size[0], rect[2])
                and max(0, rect[1]) < min(size[1], rect[3])):
            measured = True
    probes = actions.get("probes")
    if not measured or not isinstance(probes, list) or (item["probes"] and not probes):
        raise ValueError(f"{path.name}: missing visible tree or action probes")
    for field in ("action_visuals", "action_hits"):
        if not isinstance(actions.get(field), dict):
            raise ValueError(f"{path.name}: missing {field}")
        labels.extend(actions[field])
    available = 0
    for probe in probes:
        if (not isinstance(probe, dict) or not isinstance(probe.get("path"), str)
                or not probe["path"].strip() or not isinstance(probe.get("id"), str)):
            raise ValueError(f"{path.name}: invalid action probe")
        labels.extend((probe["id"], probe["path"]))
        for field, names in (("parts", ("name", "path", "text", "txt")), ("rays", ("top", "handler"))):
            values = probe.get(field, [])
            if not isinstance(values, list) or not all(isinstance(v, dict) for v in values):
                raise ValueError(f"{path.name}: invalid action {field}")
            labels.extend(value.get(k) for value in values for k in names)
        available += available_rays(probe, actions["action_hits"])
    if item["probes"] > available:
        raise ValueError(f"{path.name}: recorded {item['probes']} rays, at most {available} inside enabled hit bounds")
    if any(value is not None and not isinstance(value, str) for value in labels):
        raise ValueError(f"{path.name}: invalid source labels")
    patterns = excluded_paths(item)
    if any(excluded(value, patterns) or any(internal(token) for token in value.split("/"))
           for value in labels if value):
        raise InternalCapture(f"{path.name}: internal QA state or controls in player preview")
    return path


def selection(index, digest, folder, requested, corrections, source_index=False, revision=None):
    if source_index:
        if corrections is not None:
            raise ValueError("--source-index requires one pinned source folder without --corrections")
        frames = source_entries(index, digest, revision)
    else:
        data = index.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("frame index differs from delivery manifest")
        frames = json.loads(data, object_pairs_hook=distinct)
    if not isinstance(frames, dict) or not frames:
        raise ValueError("empty preview inventory")
    base = folder.absolute() if source_index else folder.resolve(strict=True)
    overlay = corrections.resolve(strict=True) if corrections is not None else None
    if not base.is_dir() or (overlay is not None and not overlay.is_dir()):
        raise ValueError("preview roots must be directories")
    names = list(frames) if requested is None else requested
    if not names or len(set(names)) != len(names):
        raise ValueError("empty or duplicated selection")
    return frames, names, base, overlay


def verified_file(frames, name, base, overlay, player_revision, source_index=False):
    if not isinstance(name, str) or name not in frames:
        raise ValueError(f"unlisted frame: {name}")
    item = frames[name]
    if source_index:
        return check_source(base / name, item, player_revision)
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


def verify(index, digest, folder, requested, corrections=None, *, player_revision=None, source_index=False):
    frames, names, base, overlay = selection(index, digest, folder, requested, corrections, source_index, player_revision)
    return [verified_file(frames, name, base, overlay, player_revision, source_index) for name in names]


def classify(index, digest, folder, revision, corrections=None, *, source_index=False):
    """Inventory only. Publication still requires an explicit checked selection."""
    frames, names, base, overlay = selection(index, digest, folder, None, corrections, source_index, revision)
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("classification requires the full player revision")
    technical, candidates = [], []
    for name in names:
        try:
            verified_file(frames, name, base, overlay, revision, source_index)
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
    parser.add_argument("--source-index", action="store_true", help="check the producer's pinned PNG, nodes and actions")
    parser.add_argument("--classify", action="store_true", help="diagnose the entire player index without issuing a selection")
    args = parser.parse_args()
    if args.source_index and (not args.player_revision or args.corrections):
        parser.error("--source-index requires --player-revision and one source tree without --corrections")
    if args.classify and (args.frames or not args.player_revision):
        parser.error("--classify requires --player-revision and the complete index without --frames")
    try:
        if args.classify:
            result = classify(args.index, args.index_sha256, args.folder, args.player_revision, args.corrections,
                              source_index=args.source_index)
            print(json.dumps(result))
            return 1 if result["technical"] else 0
        paths = verify(args.index, args.index_sha256, args.folder, args.frames, args.corrections,
                       player_revision=args.player_revision, source_index=args.source_index)
    except (OSError, ValueError, TypeError, OverflowError, ImportError) as error:
        print(error, file=sys.stderr)
        return 2 if args.classify else 1
    print(json.dumps({"count": len(paths), "selected": [str(p) for p in paths] if args.frames else []}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
