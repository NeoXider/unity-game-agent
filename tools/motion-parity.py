"""Audit event-by-event motion comparisons. Never launches Unity or grants a QA verdict."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys


def distinct(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key: {key}")
        out[key] = value
    return out


def read(path):
    return json.loads(path.read_bytes(), object_pairs_hook=distinct)


def required(obj, field):
    v = obj.get(field)
    if not isinstance(v, str) or not v.strip():
        raise ValueError("missing " + field)
    return v.strip()


def cases(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError("empty event list")
    result = {required(row, "id"): row for row in rows}
    if len(result) != len(rows):
        raise ValueError("duplicate event ID")
    return result


def freeze(plan):
    for row in cases(plan["events"]).values():
        for key in ("reference", "scenario", "expected"):
            required(row, key)
        if not re.fullmatch("[0-9a-f]{64}", required(row, "reference_sha256")):
            raise ValueError("pin the source evidence digest")
        if row.get("kind") not in ("actor", "board", "interface", "effect"):
            raise ValueError("declare event kind")
    return hashlib.sha256(json.dumps(plan, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def articulation(samples):
    """Fourth tracked landmark in a basis defined by three other anatomical points."""
    positions = []
    for points in samples:
        if (not isinstance(points, list) or len(points) != 4 or
                not all(isinstance(p, list) and len(p) == 2 and
                        all(type(n) in (float, int) and math.isfinite(n) for n in p) for p in points)):
            raise ValueError("need four tracked body points per phase")
        (x, y), b, c, tip = points
        u, v = b[0]-x, b[1]-y
        s, t = c[0]-x, c[1]-y
        i, j = tip[0]-x, tip[1]-y
        determinant = u*t-v*s
        if abs(determinant) < 1e-6 * max(1, u*u+v*v, s*s+t*t):
            raise ValueError("degenerate body anchors")
        positions.append(((i*t-j*s)/determinant, (u*j-v*i)/determinant))
    if len(positions) != 3 or max(math.dist(a, b) for a in positions for b in positions) < .01:
        raise ValueError("no demonstrated change of pose beyond a whole-sprite transform")


def clip_frames(path, times):
    """Decode a short silent visual excerpt. Do not retain frame contents."""
    if not path.is_file() or path.suffix.lower() not in (".mp4", ".mov", ".webm", ".mkv"):
        raise ValueError("missing playable clip")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
           "-threads", "1", "-filter_threads", "1", "-t", "30", "-i", str(path.resolve()),
           "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", "fps=30,scale=160:160:flags=area",
           "-frames:v", "900", "-threads", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    result = subprocess.run(cmd, capture_output=True, timeout=60, check=True)
    pixels = result.stdout
    stride = 160*160*3
    indices = [round(x*30) for x in times]
    if (result.stderr or len(pixels) % stride or indices[-1] >= len(pixels)//stride
            or len(set(indices)) != 3):
        raise ValueError("invalid or missing sampled video phases")
    return [hashlib.sha256(pixels[i*stride:(i+1)*stride]).hexdigest() for i in indices]


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_pair(row, spec, base, decode):
    for key in ("timing", "readability", "feedback", "comparison"):
        if row.get(key) not in ("equal", "better"):
            raise ValueError(f"{key} is missing, unverified or worse")
    required(row, "observations")
    reference = base / required(row, "reference_evidence")
    if not reference.is_file() or not reference.stat().st_size or file_hash(reference) != spec["reference_sha256"]:
        raise ValueError("missing or changed reference evidence")
    times = row["seconds"]
    if (not isinstance(times, list) or len(times) != 3
            or not all(type(v) in (float, int) and math.isfinite(v) for v in times)
            or not 0 <= times[0] < times[1] < times[2] < 30):
        raise ValueError("need ordered onset, peak and recovery times under 30 seconds")
    clip = base / required(row, "clip")
    if not clip.is_file() or not clip.stat().st_size or file_hash(clip) == spec["reference_sha256"]:
        raise ValueError("missing capture or copy of reference")
    frames = decode(clip, times)
    if len(frames) != 3 or len(set(frames)) < 2:
        raise ValueError("unchanged video samples")
    if spec["kind"] == "actor":
        articulation(row.get("points", []))


def audit(plan, report, key, revision, base, decode=clip_frames):
    if key != freeze(plan) or report.get("plan") != key:
        raise ValueError("changed event plan")
    if not re.fullmatch("[0-9a-f]{40}", revision) or report.get("revision") != revision:
        raise ValueError("wrong delivery revision")
    if required(report, "author").casefold() == required(report, "reviewer").casefold():
        raise ValueError("reviewer must be independent")
    expected = cases(plan["events"])
    actual = cases(report["events"])
    if expected.keys() != actual.keys():
        raise ValueError("event inventory differs from plan")
    issues = {}
    for name, spec in expected.items():
        try:
            check_pair(actual[name], spec, base, decode)
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
            issues[name] = str(exc)
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true")
    mode.add_argument("--report", type=Path)
    parser.add_argument("--plan-key")
    parser.add_argument("--revision")
    args = parser.parse_args()
    try:
        plan = read(args.plan)
        if args.freeze:
            print("Scope only:", freeze(plan), len(plan["events"]))
            return 0
        if not args.revision or not args.plan_key:
            raise ValueError("provide --plan-key and --revision")
        errors = audit(plan, read(args.report), args.plan_key, args.revision, args.report.parent)
        print(json.dumps({"events": len(plan["events"]), "issues": errors}, ensure_ascii=False))
        return int(bool(errors))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        print("Motion evidence incomplete:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
