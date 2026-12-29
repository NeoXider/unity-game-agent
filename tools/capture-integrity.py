"""Check raw or archived timed action folders before motion review. Read-only, requires Pillow."""
import argparse
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
import math
from pathlib import Path
import re
import runpy
import sys
import tarfile

from PIL import Image


distinct = runpy.run_path(str(Path(__file__).with_name("motion-parity.py")))["distinct"]
FORMATS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
PNG_IEND = bytes.fromhex("00000000 49454e44 ae426082")  # Empty IEND chunk including CRC.
ARCHIVE = "frames.tar.zst"
INDEX = "frames.sha256.json"
MAX_FRAME = 64 * 1024 * 1024


def finite(value):
    number = Decimal(value)
    if not math.isfinite(number):
        raise ValueError("non-finite number")
    return number


def sample(raw, index, tag, revision, profile, previous, clip_size=None):
    row = json.loads(raw.decode("utf-8-sig" if not index else "utf-8"), object_pairs_hook=distinct,
                     parse_float=finite, parse_constant=finite)
    if not isinstance(row, dict):
        raise ValueError("expected a frame object")
    clip = clip_size is not None
    if clip and row.keys() != {"name", "revision", "profile", "file", "frame", "t", "game"}:
        raise ValueError("expected sampled clip fields only")
    if (row["name" if clip else "tag"], row["revision"], row["profile"]) != (tag, revision, profile):
        raise ValueError("wrong action, revision or profile")
    if row["file"] not in (f"{index:05}{ext}" for ext in FORMATS):
        raise ValueError(f"expected image {index:05} in capture order")
    if type(row["frame"]) is not int or row["frame"] < 0:
        raise ValueError("invalid frame")
    if any(type(row[k]) not in (int, Decimal) or not 0 <= row[k] <= sys.float_info.max for k in ("t", "game")):
        raise ValueError("invalid timestamp")
    if previous and (row["frame"] <= previous["frame"] or row["t"] <= previous["t"] or row["game"] < previous["game"]):
        raise ValueError("duplicate or reversed frame or timestamp")
    if clip:
        row["width"], row["height"] = clip_size
        return row
    if any(type(row[k]) is not int or row[k] < low for k, low in (("input", -1), ("width", 1), ("height", 1))):
        raise ValueError("invalid input or dimensions")
    if any(type(row[k]) is not bool for k in ("Busy", "Playing")):
        raise ValueError("invalid action state")
    if row.get("active", True) is not True:
        raise ValueError("inactive capture needs separate outcome evidence")
    if previous:
        if row["frame"] != previous["frame"] + 1:
            raise ValueError("skipped action frame")
        if any(row[k] != previous[k] for k in ("width", "height")):
            raise ValueError("capture size changed")
        if previous["input"] == -1:
            if row["input"] not in (-1, row["frame"]):
                raise ValueError("input must identify its first frame")
        elif row["input"] != previous["input"]:
            raise ValueError("input changed after trigger")
    elif row["input"] != -1:
        raise ValueError("missing pre-input frame")
    return row


def check_image(stream, row):
    fmt = FORMATS[Path(row["file"]).suffix]
    if fmt == "PNG":
        # Pillow can stop verification at IEND before consuming its CRC.
        stream.seek(-len(PNG_IEND), 2)
        if stream.read() != PNG_IEND:
            raise ValueError("missing PNG IEND or invalid CRC")
        stream.seek(0)
        with Image.open(stream, formats=[fmt]) as im:
            im.verify()
        stream.seek(0)
    with Image.open(stream, formats=[fmt]) as im:
        if im.size != (row["width"], row["height"]) or getattr(im, "is_animated", False):
            raise ValueError("expected a still frame at the recorded dimensions")
        # Header verification alone can accept a truncated JPEG scan.
        im.load()


@contextmanager
def zstd_reader(source):
    try:
        from compression import zstd
    except ImportError:
        try:
            import zstandard as zstd
        except ImportError:
            raise ValueError("archive needs Python 3.14+ with zstd or the optional zstandard package") from None
    try:
        if hasattr(zstd, "DecompressionParameter"):
            with zstd.open(source, "rb", options={zstd.DecompressionParameter.window_log_max: 26}) as stream:
                yield stream.read
        else:
            # zstandard.stream_reader can silently accept a missing final checksum.
            # Feed small chunks and require the decoder's explicit end marker.
            decoder = zstd.ZstdDecompressor(max_window_size=1 << 26).decompressobj()
            pending = bytearray()

            def read(size):
                while len(pending) < size and not decoder.eof:
                    chunk = source.read(512)
                    if not chunk:
                        raise ValueError("truncated zstd stream")
                    pending.extend(decoder.decompress(chunk))
                if decoder.unused_data or (decoder.eof and source.read(1)):
                    raise ValueError("trailing zstd data")
                data = pending[:size]
                del pending[:size]
                return data

            yield read
    except (zstd.ZstdError, EOFError) as error:
        raise ValueError(f"invalid zstd stream: {error}") from error


def check_archive(folder, rows, revision):
    index = folder / INDEX
    if index.stat().st_size > 1024 + 256 * len(rows):
        raise ValueError("oversized frame index")
    meta = json.loads(index.read_bytes(), object_pairs_hook=distinct)
    if not isinstance(meta, dict) or meta.get("revision") != revision:
        raise ValueError("wrong archive revision")
    files = meta.get("files")
    if not isinstance(files, dict) or set(files) != {row["file"] for row in rows}:
        raise ValueError("indexed files differ from times.ndjson")
    if any(type(meta.get(k)) is not int or meta[k] <= 0 for k in ("packed", "original")):
        raise ValueError("invalid archive byte counts")
    with (folder / ARCHIVE).open("rb") as source:
        digest = hashlib.sha256()
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
        if source.tell() != meta["packed"] or digest.hexdigest() != meta.get("archive"):
            raise ValueError("archive size or SHA-256 mismatch")
        source.seek(0)
        with zstd_reader(source) as read:
            total = 0
            block = tarfile.BLOCKSIZE
            for row in rows:
                name = row["file"]
                # Parse only plain headers. Reject links and extended metadata before
                # tarfile can follow an alias or allocate a declared metadata payload.
                info = tarfile.TarInfo.frombuf(read(block), "utf-8", "strict")
                if info.type not in (tarfile.REGTYPE, tarfile.AREGTYPE) or info.name != name:
                    raise ValueError(f"expected regular root file {name} in capture order")
                total += info.size
                if not 0 < info.size <= MAX_FRAME or total > meta["original"]:
                    raise ValueError(f"{name}: invalid archived frame size")
                data = read(info.size)
                if len(data) != info.size or hashlib.sha256(data).hexdigest() != files[name]:
                    raise ValueError(f"{name}: size or SHA-256 mismatch")
                try:
                    with io.BytesIO(data) as frame:
                        check_image(frame, row)
                except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
                    raise ValueError(f"{name}: {error}") from error
                del data
                padding = -info.size % block
                if read(padding) != bytes(padding):
                    raise ValueError(f"{name}: invalid tar padding")
            if total != meta["original"]:
                raise ValueError("original byte count mismatch")
            # Read through the zstd checksum. Only tar end blocks and record padding may follow.
            limit = 2 * block + tarfile.RECORDSIZE
            tail = read(limit)
            if not 2 * block <= len(tail) < limit or len(tail) % block or any(tail):
                raise ValueError("missing tar end or unexpected archive members")


def completion_issue(rows, settle):
    # Compare the recorded decimals exactly at the deadline, including 0.35 - 0.20.
    settle = Decimal(str(settle))
    observed = False
    idle_since = None
    for row in rows:
        if row["input"] < 0:
            continue
        if row["Busy"] or row["Playing"]:
            observed = True
            idle_since = None
        elif observed and idle_since is None:
            idle_since = row["game"]
        elif idle_since is not None and row["game"] - idle_since >= settle:
            if row is not rows[-1]:
                return f"extra records after completion at frame {row['frame']}"
            return None
    if not observed:
        return "no activity observed after input"
    return f"no continuous idle tail of {settle:g} game seconds"


def inspect(folder, revision, profile, settle, clip_size=None):
    issues = []
    report = dict(images=0, records=0, last=None, issues=issues)
    try:
        if folder.is_symlink():
            raise ValueError("expected an action directory")
        entries = {p.name: p for p in folder.iterdir()}
        archived = any(name.lower() in (ARCHIVE, INDEX) for name in entries)
        if archived and (entries.keys() != {ARCHIVE, INDEX, "times.ndjson"}
                         or any(p.is_symlink() or not p.is_file() for p in entries.values())):
            raise ValueError("incomplete or mixed archive folder, expected three regular files")
        images = {p.name for p in entries.values() if p.suffix.lower() in Image.registered_extensions()}
        report["images"] = len(images)
        log = folder / "times.ndjson"
        if log.is_symlink() or not log.is_file():
            raise ValueError("missing regular times.ndjson")
        rows = []
        with log.open("rb") as stream:
            lines = (line for chunk in stream for line in chunk.splitlines())
            for i, raw in enumerate(lines):
                try:
                    row = sample(raw, i, folder.name, revision, profile, rows[-1] if rows else None, clip_size)
                    # Discard optional per-frame telemetry such as character and particle data.
                    rows.append(row if clip_size else {k: row[k] for k in (
                        "file", "frame", "input", "Busy", "Playing", "width", "height", "t", "game")})
                except (ValueError, InvalidOperation, KeyError, RecursionError) as error:
                    issues.append(f"line {i+1} ({len(raw)} bytes): {error}")
                    break  # Only the unbroken prefix can describe the last observed state.
    except (OSError, ValueError) as error:
        issues.append(str(error))
        return report

    report["records"] = len(rows)
    expected = set() if archived else {r["file"] for r in rows}
    for label, files in (("missing images", expected - images), ("unmatched images", images - expected)):
        if files:
            issues.append(f"{label} ({len(files)}): {', '.join(sorted(files)[:5])}")
    if not rows:
        issues.append("no complete frames")
        return report

    if clip_size:
        report["last"] = {"frame": rows[-1]["frame"]}
    else:
        report["last"] = {key: rows[-1][key] for key in ("frame", "input", "Busy", "Playing")}
        issue = completion_issue(rows, settle)
        if issue:
            issues.append(issue)
    if not issues and archived:
        try:
            check_archive(folder, rows, revision)
            report["images"] = len(rows)
        except (OSError, ValueError, RecursionError, tarfile.TarError) as error:
            issues.append(f"{ARCHIVE}: {error}")
    elif not issues:
        for row in rows:
            try:
                path = folder / row["file"]
                if path.is_symlink() or not path.is_file():
                    raise ValueError("expected a regular image")
                with path.open("rb") as stream:
                    check_image(stream, row)
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
                issues.append(f"{row['file']}: {error}")
                break
    return report


def audit(folders, revision, profile, settle=0.15, *, clip_size=None):
    if not re.fullmatch("[0-9a-f]{40}", revision) or not profile.strip():
        raise ValueError("supply the expected full revision and profile")
    if not math.isfinite(settle) or settle <= 0:
        raise ValueError("expected a positive idle interval")
    if not folders or len({p.name for p in folders}) != len(folders):
        raise ValueError("supply distinct planned actions for one profile")
    if clip_size is not None:
        if (not isinstance(clip_size, (list, tuple)) or len(clip_size) != 2
                or not all(type(v) is int and v > 0 for v in clip_size)):
            raise ValueError("supply the expected clip width and height")
        clips = {p.name: inspect(p, revision, profile, settle, clip_size) for p in folders}
        return dict(scope="clip_integrity_only", revision=revision, profile=profile, size=clip_size,
                    clips=clips, invalid=[name for name, item in clips.items() if item["issues"]])
    result = dict(revision=revision, profile=profile, actions={}, retain=[], retake=[])
    for folder in folders:
        item = inspect(folder, revision, profile, settle)
        result["actions"][folder.name] = item
        result["retake" if item["issues"] else "retain"].append(folder.name)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folders", type=Path, nargs="+", help="planned action directories")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--profile", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--settle-seconds", type=float, default=0.15, help="continuous idle game time")
    mode.add_argument("--clip-size", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"),
                      help="sampled route clips only, check integrity without assessing completion")
    args = parser.parse_args()
    try:
        report = audit(args.folders, args.revision, args.profile, args.settle_seconds, clip_size=args.clip_size)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report))
    sys.exit(int(bool(report["invalid" if args.clip_size else "retake"])))
