"""Read local Unity NUnit XML and GameView batch logs. Timings are never QA verdicts."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import median
import sys
import xml.etree.ElementTree as ET


def seconds(value):
    result = float(value.replace(",", "."))
    if not math.isfinite(result) or result < 0:
        raise ValueError("invalid duration")
    return result


def stamp(value):
    # NUnit and Unity use UTC, sometimes with seven fractional digits.
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        raise ValueError("time zone required")
    return moment.timestamp()


def elapsed(intervals):
    total, last = 0.0, -math.inf
    for start, end in sorted(intervals):
        if end < start:
            raise ValueError("reversed run interval")
        total += max(0, end - max(start, last))
        last = max(last, end)
    return total


def nunit(data):
    root = ET.fromstring(data)
    cases = root.findall(".//test-case")
    if root.tag != "test-run" or not cases:
        raise ValueError("not a Unity test run")
    start = stamp(root.attrib["start-time"])
    length = seconds(root.attrib["duration"])
    if root.get("end-time") and abs(stamp(root.get("end-time")) - start - length) > 1.01:
        raise ValueError("XML clock and duration disagree")
    samples = [(c.attrib["fullname"], seconds(c.attrib["duration"])) for c in cases
               if c.attrib["result"] == "Passed"]
    outcomes = Counter(c.attrib["result"] for c in cases)
    return (start, start + length), samples, outcomes


def batch(folder, begin, end):
    a, b = json.loads(begin), json.loads(end)
    if not a.get("revision") or a["revision"] != b.get("revision") or "error" not in b:
        raise ValueError("GameView batch lacks a matching end record")
    start, finish = stamp(a["utc"]), stamp(b["utc"])
    samples = []
    # Route events are inside the batch. They never add time to its duration.
    for log in folder.glob("gameview-*/events.ndjson"):
        pending = {}
        with log.open(encoding="utf-8-sig") as stream:
            for line in stream:
                row = json.loads(line)
                if row["type"] not in ("route-begin", "route-end"):
                    continue
                group, at = row["group"], stamp(row["utc"])
                if not start <= at <= finish:
                    raise ValueError("event outside its batch")
                if row["type"] == "route-begin":
                    if group in pending:
                        raise ValueError("duplicate route start")
                    pending[group] = at
                else:
                    if group not in pending or at < pending[group]:
                        raise ValueError("unmatched route end")
                    samples.append((log.parent.name + "/" + group, at - pending.pop(group)))
    return (start, finish), samples, bool(b["error"])


def measure(paths):
    if not paths:
        raise ValueError("supply XML or batch folders")
    seen, attempts = set(), []
    timings = {"nunit": defaultdict(list), "gameview": defaultdict(list)}
    totals = Counter()
    intervals = {"nunit": [], "gameview": [], "interrupted": []}
    for path in paths:
        directory = path.is_dir()
        data = ([(path / name).read_bytes() for name in ("started.json", "ended.json")]
                if directory else [path.read_bytes()])
        key = tuple(hashlib.sha256(raw).hexdigest() for raw in data)
        if key in seen:
            continue
        seen.add(key)
        lane = "gameview" if directory else "nunit"
        if directory:
            interval, samples, interrupted = batch(path, *data)
            if interrupted:
                intervals["interrupted"].append(interval)
        else:
            interval, samples, outcomes = nunit(data[0])
            totals.update(outcomes)
            interrupted = False
        for name, duration in samples:
            timings[lane][name].append(duration)
        intervals[lane].append(interval)
        attempts.append(dict(file=path.name, lane=lane, sha256=list(key), start_epoch=interval[0],
                             seconds=round(interval[1] - interval[0], 3), interrupted=interrupted))
    active = intervals["nunit"] + intervals["gameview"]
    covered = elapsed(active)
    span = max(b for _, b in active) - min(a for a, _ in active)
    return dict(schema=1, attempts=attempts, outcomes=dict(totals), covered_s=round(covered, 3),
                outside_intervals_s=round(span - covered, 3), duplicate_inputs=len(paths) - len(seen),
                overlap_s=round(sum(b - a for a, b in active) - covered, 3),
                **{name + "_s": round(elapsed(times), 3) for name, times in intervals.items()},
                timings={lane: {name: dict(n=len(times), total_s=round(sum(times), 3),
                                           median_s=round(median(times), 3))
                                for name, times in items.items()} for lane, items in timings.items()})


def distinct_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate timing field: {key}")
        result[key] = value
    return result


def progress(folder, queue, revision):
    """Observe one mutable GameView batch. Never feed an estimate or a verdict."""
    if not re.fullmatch(r"[a-f0-9]{40}", revision or ""):
        raise ValueError("progress requires a full --revision")
    raw_queue = queue.read_bytes()
    names = json.loads(raw_queue)
    if (not isinstance(names, list) or not names or any(
            not isinstance(n, str) or not re.fullmatch(r"gameview-[\w.-]+/[\w.-]+", n)
            for n in names) or len(set(names)) != len(names)):
        raise ValueError("expected a unique array of profile/route names")
    expected = set(names)
    source = folder / "started.json"
    initial = source.read_bytes()
    begin = json.loads(initial, object_pairs_hook=distinct_fields)
    if begin.get("revision") != revision:
        raise ValueError("batch revision does not match the candidate")
    started = stamp(begin["utc"])
    terminal = folder / "ended.json"
    finished = terminal.read_bytes() if terminal.exists() else None
    stop = json.loads(finished, object_pairs_hook=distinct_fields) if finished is not None else None
    if finished is not None and (not isinstance(stop, dict) or stop.get("revision") != revision
                                 or "error" not in stop or stamp(stop["utc"]) < started):
        raise ValueError("batch ended with inconsistent identity or time")
    observed, unfinished = defaultdict(list), {}
    partial, faults = 0, 0
    logs = sorted(folder.glob("gameview-*/events.ndjson"))
    for log in logs:
        payload = log.read_bytes()
        if stop is None and payload and not payload.endswith(b"\n"):
            partial += 1
            payload = payload.rpartition(b"\n")[0]
        last, seq = started, -1
        for line in payload.decode("utf-8-sig").splitlines():
            event = json.loads(line, object_pairs_hook=distinct_fields)
            t = stamp(event["utc"])
            if (t < last or (stop and t > stamp(stop["utc"]))
                    or event.get("revision", revision) != revision
                    or event.get("profile", log.parent.name) != log.parent.name
                    or type(event["seq"]) is not int or event["seq"] <= seq):
                raise ValueError("mixed or unordered route evidence")
            last, seq = t, event["seq"]
            event_type = event["type"]
            if not isinstance(event_type, str):
                raise ValueError("invalid event type")
            if "fail" in event_type or event_type == "console-error":
                faults += 1
            if event_type not in ("route-begin", "route-end"):
                continue
            key = log.parent.name + "/" + event["group"]
            if key not in expected:
                raise ValueError(f"unlisted route: {key}")
            if event_type == "route-begin":
                if key in unfinished:
                    raise ValueError("duplicate route start")
                unfinished[key] = t
            elif key in unfinished:
                observed[key].append((unfinished.pop(key), t))
            else:
                raise ValueError("unmatched route end")
    if (raw_queue != queue.read_bytes() or initial != source.read_bytes()
            or (terminal.read_bytes() if terminal.exists() else None) != finished):
        raise ValueError("batch changed while observing, read again")
    totals = Counter()
    for name, spans in observed.items():
        totals[name.split("/", 1)[1]] += elapsed(spans)
    return dict(observation_only=True, revision=revision, batch="open" if stop is None else
                ("interrupted" if stop["error"] else "ended"), planned=len(names),
                routes_with_end=len(observed), open_routes=sorted(unfinished),
                unseen=len(expected - set(unfinished) - set(observed)), fault_events=faults,
                repeats=sum(len(x) - 1 for x in observed.values()) + len(set(unfinished) & set(observed)),
                partial_logs=partial,
                route_union_s=round(elapsed([s for spans in observed.values() for s in spans]), 3),
                longest_routes_s={k:round(v, 3) for k,v in totals.most_common(5)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="XML file or started.json + ended.json directory")
    parser.add_argument("--observe-queue", type=Path, help="snapshot one batch against an explicit GameView route list")
    parser.add_argument("--revision", help="full revision required with --observe-queue")
    args = parser.parse_args()
    if args.observe_queue is not None:
        if len(args.inputs) != 1 or not args.revision:
            parser.error("--observe-queue requires one GameView directory and --revision")
    elif args.revision is not None:
        parser.error("--revision is only for --observe-queue")
    try:
        result = (progress(args.inputs[0], args.observe_queue, args.revision)
                  if args.observe_queue is not None else measure(args.inputs))
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError, ET.ParseError) as exc:
        print(f"Invalid timing evidence: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
