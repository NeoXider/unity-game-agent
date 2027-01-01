"""Audit event-by-event motion comparisons. Never launches Unity or grants a QA verdict."""
import argparse
from collections import defaultdict
from functools import lru_cache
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


def check_reward_inventory(plan, events):
    if "reward_routes" not in plan:
        if any("reward_route" in event for event in events):
            raise ValueError("plan the complete reward_routes inventory")
        return
    routes = plan["reward_routes"]
    if not isinstance(routes, dict) or not routes:
        raise ValueError("reward_routes must map claim routes to their source and kind")
    for name, route in routes.items():
        if (not isinstance(name, str) or not name.strip() or not isinstance(route, dict)
                or set(route) != {"source", "kind"} or route["kind"] not in ("chest", "prize")):
            raise ValueError(f"invalid reward route {name}")
        required(route, "source")
    seen = set()
    for event in events:
        if "reward_route" not in event and "chest_route" not in event:
            continue
        name = required(event, "reward_route")
        if name not in routes:
            raise ValueError(f"unplanned reward route {name}")
        if routes[name]["kind"] == "chest":
            if event.get("chest_route") != name:
                raise ValueError(f"{name}: plan the chest opening for this claim")
        elif "chest_route" in event:
            raise ValueError(f"{name}: prize does not match chest route")
        seen.add(name)
    if routes.keys() - seen:
        missing = ", ".join(sorted(routes.keys() - seen))
        raise ValueError(f"reward routes have no planned evidence: {missing}")


def freeze(plan):
    events = cases(plan["events"]).values()
    check_reward_inventory(plan, events)
    for row in events:
        for key in ("reference", "scenario", "expected"):
            required(row, key)
        if not re.fullmatch("[0-9a-f]{64}", required(row, "reference_sha256")):
            raise ValueError("pin the source evidence digest")
        if row.get("kind") not in ("actor", "board", "interface", "effect"):
            raise ValueError("declare event kind")
        if "chest_route" in row:
            required(row, "chest_route")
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


def frame_hashes(path):
    """Decode a short silent visual excerpt. Do not retain frame contents."""
    if not path.is_file() or path.suffix.lower() not in (".mp4", ".mov", ".webm", ".mkv"):
        raise ValueError("missing playable clip")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file",
           "-threads", "1", "-filter_threads", "1", "-t", "30", "-i", str(path.resolve()),
           "-map", "0:v:0", "-an", "-sn", "-dn", "-vf", "fps=30,scale=160:160:flags=area",
           "-frames:v", "900", "-threads", "1", "-pix_fmt", "rgb24", "-c:v", "rawvideo",
           "-f", "framehash", "-hash", "sha256", "-"]
    result = subprocess.run(cmd, capture_output=True, timeout=60, check=True)
    hashes = []
    for line in result.stdout.decode("ascii").splitlines():
        if line.startswith("#"):
            continue
        parts = [field.strip() for field in line.split(",")]
        if (len(parts) != 6 or parts[0] != "0" or parts[4] != "76800"
                or not re.fullmatch("[0-9a-f]{64}", parts[5])):
            raise ValueError("invalid video frame digest")
        hashes.append(parts[5])
    if result.stderr or not hashes:
        raise ValueError("missing or undecodable frames")
    return tuple(hashes)


def cached_file(reader, limit):
    """Bound reuse to one audit. A changing input invalidates the evidence."""
    def stamp(path):
        info = path.stat()
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns

    @lru_cache(maxsize=limit)
    def load(path, version):
        result = reader(path)
        if stamp(path) != version:
            raise ValueError("motion evidence changed during read")
        return result

    seen = {}

    def fetch(path):
        version = stamp(path)
        if seen.setdefault(path, version) != version:
            raise ValueError("motion evidence changed during audit")
        return load(path, version)

    return fetch


def sample_frames(read_hashes):
    def sample(path, times):
        indices = [round(x*30) for x in times]
        hashes = read_hashes(path)
        if indices[-1] >= len(hashes) or len(set(indices)) != 3:
            raise ValueError("invalid or missing sampled video phases")
        return [hashes[i] for i in indices]
    return sample


clip_frames = sample_frames(frame_hashes)


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def reviewed_claim(row, route, source, report, base, digest):
    receipt = row.get("claim_trace")
    if not isinstance(receipt, dict) or set(receipt) != {"path", "sha256"}:
        raise ValueError("missing runtime claim trace")
    raw = (base / required(receipt, "path")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != required(receipt, "sha256"):
        raise ValueError("runtime claim trace hash mismatch")
    trace = json.loads(raw, object_pairs_hook=distinct)
    target = report.get("target", "gameview")
    expected = dict(target=target, reward_route=route, source=source, revision=report["revision"],
                    clip_sha256=digest(base / required(row, "clip")))
    if target == "android":
        expected["apk_sha256"] = required(report, "apk_sha256")
    if (target not in ("gameview", "android") or not isinstance(trace, dict)
            or any(trace.get(key) != value for key, value in expected.items())):
        raise ValueError("runtime claim trace does not match the reviewed capture, route or build")
    first, repeat = trace.get("claim"), trace.get("repeat")
    if (not all(isinstance(step, dict) and type(step.get("frame")) is int for step in (first, repeat))
            or not 0 <= first["frame"] < repeat["frame"]):
        raise ValueError("need an observed claim and a later repeat frame")
    if (type(first.get("grants")) is not int or first["grants"] != 1
            or type(repeat.get("grants")) is not int or repeat["grants"] != 0):
        raise ValueError("need one claim grant and no repeated grant")
    position = first.get("clip_seconds")
    if type(position) not in (int, float) or not 0 <= position < 30:
        raise ValueError("need the actual claim time in the reviewed clip")
    return required(trace, "id"), expected["clip_sha256"], round(position * 30)


def claim_issues(plan, report, expected, actual, base, digest):
    problems, claims = {}, {}
    windows, clip_claims = [], defaultdict(dict)
    routes = plan.get("reward_routes", {})
    for name, spec in expected.items():
        route = spec.get("reward_route")
        if route is None:
            if "chest_route" in spec:
                problems[name] = "declare the chest claim in reward_routes"
            continue
        try:
            onset, _, recovery = phase_times(actual[name])
            event, clip, at = reviewed_claim(actual[name], route, required(routes[route], "source"),
                                             report, base, digest)
            if claims.setdefault(event, route) != route:
                raise ValueError("runtime claim trace is reused across reward routes")
            if clip_claims[clip].setdefault(event, at) != at:
                raise ValueError("runtime claim has conflicting times in the same clip")
            start, end = round(onset * 30), round(recovery * 30)
            if not start <= at <= end:
                raise ValueError("claim is outside its sampled clip window")
            windows.append((name, clip, event, start, end))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            problems[name] = str(exc)
    for name, clip, event, start, end in windows:
        if any(other != event and start <= at <= end for other, at in clip_claims[clip].items()):
            problems[name] = "clip window includes another recorded claim"
    return problems


def phase_times(row):
    times = row["seconds"]
    if (not isinstance(times, list) or len(times) != 3
            or not all(type(v) in (float, int) and math.isfinite(v) for v in times)
            or not 0 <= times[0] < times[1] < times[2] < 30):
        raise ValueError("need ordered onset, peak and recovery times under 30 seconds")
    return times


def check_pair(row, spec, base, decode, digest):
    route = spec.get("reward_route")
    if route and row.get("reward_route") != route:
        raise ValueError(f"capture the {route} claim")
    for key in ("timing", "readability", "feedback", "comparison"):
        if row.get(key) not in ("equal", "better"):
            raise ValueError(f"{key} is missing, unverified or worse")
    required(row, "observations")
    reference = base / required(row, "reference_evidence")
    if not reference.is_file() or not reference.stat().st_size or digest(reference) != spec["reference_sha256"]:
        raise ValueError("missing or changed reference evidence")
    times = phase_times(row)
    clip = base / required(row, "clip")
    if not clip.is_file() or not clip.stat().st_size or digest(clip) == spec["reference_sha256"]:
        raise ValueError("missing capture or copy of reference")
    frames = decode(clip, times)
    if len(frames) != 3 or len(set(frames)) < 2:
        raise ValueError("unchanged video samples")
    if spec["kind"] == "actor":
        articulation(row.get("points", []))
    if route or "chest_route" in spec:
        if len(set(frames)) != 3:
            raise ValueError("need distinct onset, reveal and reward frames")
        return (digest(clip), round(times[1] * 30)), tuple(frames)


def audit(plan, report, key, revision, base, decode=None, *, require_claim_traces=False):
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
    digest = cached_file(file_hash, 1024)
    if require_claim_traces:
        issues = claim_issues(plan, report, expected, actual, base, digest)
        if issues:
            return issues
    if decode is None:
        decode = sample_frames(cached_file(frame_hashes, 16))
    issues, peaks, reveals = {}, {}, {}
    for name, spec in expected.items():
        try:
            evidence = check_pair(actual[name], spec, base, decode, digest)
            if evidence is not None:
                peak, frames = evidence
                route = spec.get("reward_route") or required(spec, "chest_route")
                if peaks.setdefault(peak, route) != route:
                    raise ValueError("different claims reuse the same reveal peak")
                if "reward_route" in spec and reveals.setdefault(frames, route) != route:
                    raise ValueError("different claims reused the same reveal frames")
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
    parser.add_argument("--require-claim-traces", action="store_true", help="verify the runtime claim for each reward")
    args = parser.parse_args()
    try:
        plan = read(args.plan)
        if args.freeze:
            if args.require_claim_traces:
                raise ValueError("use --require-claim-traces with --report")
            print("Scope only:", freeze(plan), len(plan["events"]))
            return 0
        if not args.revision or not args.plan_key:
            raise ValueError("provide --plan-key and --revision")
        errors = audit(plan, read(args.report), args.plan_key, args.revision, args.report.parent,
                       require_claim_traces=args.require_claim_traces)
        print(json.dumps({"events": len(plan["events"]), "issues": errors}, ensure_ascii=False))
        return int(bool(errors))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        print("Motion evidence incomplete:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
