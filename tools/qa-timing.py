"""Read local Unity NUnit XML and GameView batch logs. Timings are never QA verdicts."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import math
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path, nargs="+", help="XML file or started.json + ended.json directory")
    args = parser.parse_args()
    try:
        print(json.dumps(measure(args.inputs), ensure_ascii=True, sort_keys=True))
    except (ValueError, KeyError, TypeError, OSError, AttributeError, OverflowError, ET.ParseError) as exc:
        print(f"Invalid timing evidence: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
