"""Audit Unity rewarded-video caps and offers, or lifecycle traces (see rewarded-boundaries.md)."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys


def distinct(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def trials(rows):
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("require two consecutive attempts per isolated cap (0 and 1)")
    result = {}
    for row in rows:
        key = (row["cap"], row["j"])
        if any(type(n) is not int for n in key) or key in result:
            raise ValueError("invalid or duplicate trial")
        result[key] = row
    if set(result) != {(cap, attempt) for cap in (0, 1) for attempt in (1, 2)}:
        raise ValueError("incomplete daily limit coverage")
    return result


def check_scope(data, revision, review, ui, profiles, placement, reward):
    if not re.fullmatch("[0-9a-f]{40}", revision) or data["revision"] != revision:
        raise ValueError("expected the current full Git revision")
    if not review.strip() or data["review"] != review:
        raise ValueError("wrong review ID")
    if not re.fullmatch("[0-9a-f]{64}", ui) or data["ui"] != ui:
        raise ValueError("wrong frozen UI plan")
    if not re.fullmatch("[a-zA-Z0-9_.-]+", placement) or type(reward) is not int or reward < 1:
        raise ValueError("expected a placement and positive integer grant")
    if (not profiles or len(set(profiles)) != len(profiles)
            or not isinstance(data["profiles"], dict) or set(data["profiles"]) != set(profiles)):
        raise ValueError("supply exactly the planned profiles")
    for name in profiles:
        if not name.startswith("gameview-") or not name[9:].strip():
            raise ValueError("expected a GameView profile")


def audit(data, revision, review, ui, profiles, placement, reward):
    check_scope(data, revision, review, ui, profiles, placement, reward)
    offer = "ad_rv_offer {placement=" + placement + "}"
    errors = []
    for name in profiles:
        result = trials(data["profiles"][name]["cap"])
        shown = trials(data["profiles"][name]["shown"])
        for cap in (0, 1):
            last = -1
            for j in (1, 2):
                r, s = result[cap, j], shown[cap, j]
                frame, end = s["frame"], r["frame"]
                if (any(type(v) is not int for v in (frame, end, r["prev"], r["after"]))
                        or not last < frame < end or type(r["ad"]) is not bool
                        or type(s["visible"]) is not bool or not isinstance(s["delta"], list)
                        or not all(isinstance(e, str) for e in s["delta"])):
                    raise ValueError(f"{name}: invalid outcome or frame order")
                last = end
                allowed = cap == 1 and j == 1
                failures = []
                if j == 2 and r["prev"] != result[cap, 1]["after"]:
                    failures.append("balance discontinuity")
                if r["ad"] != allowed:
                    failures.append("daily limit")
                if r["after"] != r["prev"] + (reward if allowed else 0):
                    failures.append("grant")
                if allowed and not s["visible"]:
                    failures.append("eligible offer hidden")
                if s["delta"].count(offer) != int(s["visible"]):
                    failures.append("offer at visibility")
                if failures:
                    errors.append(dict(profile=name, cap=cap, attempt=j, issues=failures))
    return errors


# Isolated trials. Columns are stimulus ID, new ad, grant count, daily usage after settlement.
ROUTES = {
    "midnight": (1, [
        ("before", True, 1, 1), ("next", True, 1, 1),
        ("rollback", False, 0, 1), ("catchup", False, 0, 1),
    ]),
    "inventory": (2, [
        ("fill", True, 1, 1), ("full", False, 0, 1),
    ]),
    "callbacks": (2, [
        ("skip", True, 0, 0), ("fail", True, 0, 0), ("complete", True, 1, 1),
        ("duplicate", False, 0, 1), ("restart", False, 0, 1),
        ("replay", False, 0, 1), ("fresh", True, 1, 2), ("retry", False, 0, 2),
    ]),
}


def check_trace(profile, route, trace, capacity, reward, max_rollback_sec):
    cap, steps = ROUTES[route]
    rows = trace["rows"]
    if (type(trace["cap"]) is not int or trace["cap"] != cap
            or type(trace["used_before"]) is not int or trace["used_before"] != 0
            or not isinstance(rows, list)
            or [r["id"] for r in rows] != [s[0] for s in steps]):
        raise ValueError(f"{profile}/{route}: require cap {cap}, unused quota and all ordered steps")
    initial = rows[0]["prev"]
    if type(initial) is not int or initial < 0:
        raise ValueError(f"{profile}/{route}: invalid initial stock")
    if route == "inventory":
        if initial + reward != capacity:
            raise ValueError(f"{profile}: fill must start one grant below capacity")
    elif initial + reward * (1 + sum(s[2] for s in steps)) > capacity:
        raise ValueError(f"{profile}/{route}: leave room to detect a duplicate grant")

    errors, times = [], {}
    previous = None
    for row, (step, ad, grants, used) in zip(rows, steps):
        source = f"{profile}/{route}/{step}"
        if (any(type(row[k]) is not int or row[k] < 0
                for k in ("frame", "prev", "after", "grants", "used"))
                or type(row["ad"]) is not bool
                or not isinstance(row["session"], str) or not row["session"].strip()):
            raise ValueError(f"{source}: invalid counts, ad state or session")
        now = datetime.strptime(row["at"], "%Y-%m-%dT%H:%M:%S")
        times[step] = now
        failures = []
        if previous is not None:
            restart = step == "restart"
            if ((row["session"] != previous["session"]) != restart
                    or (not restart and row["frame"] <= previous["frame"])):
                raise ValueError(f"{source}: invalid session or frame order")
            if route != "midnight" and (now < last or now.date() != last.date()):
                raise ValueError(f"{source}: keep this trace within one day")
            if row["prev"] != previous["after"]:
                failures.append("balance discontinuity")
        if row["ad"] != ad:
            failures.append("ad started" if row["ad"] else "missing ad")
        if row["grants"] != grants or row["after"] != row["prev"] + grants * reward:
            failures.append("grant")
        if row["used"] != used:
            failures.append("daily usage")
        if failures:
            errors.append(dict(profile=profile, route=route, id=step, issues=failures))
        previous, last = row, now

    if route == "midnight":
        before, new, back, caught = (times[k] for k in ("before", "next", "rollback", "catchup"))
        if ((new.date() - before.date()).days != 1 or back.date() != before.date()
                or not all(0 < interval.total_seconds() <= max_rollback_sec
                           for interval in (new - before, new - back, caught - back))
                or caught < new or caught.date() != new.date()):
            raise ValueError(f"{profile}: require midnight, short rollback and catch-up")
    if route == "callbacks":
        ops = {r["id"]: r["operation"] for r in rows if r["id"] != "restart"}
        if (any(not isinstance(op, str) or not op.strip() for op in ops.values())
                or len({ops[k] for k in ("skip", "fail", "complete", "fresh", "retry")}) != 5
                or ops["duplicate"] != ops["complete"] or ops["replay"] != ops["complete"]):
            raise ValueError(f"{profile}: replay the same completed operation before and after restart")
    return errors


def audit_lifecycle(data, revision, review, ui, profiles, placement, reward, capacity, max_rollback_sec):
    check_scope(data, revision, review, ui, profiles, placement, reward)
    if (data["placement"] != placement or type(data["reward"]) is not int or data["reward"] != reward
            or type(capacity) is not int or capacity < 3 * reward
            or type(data["capacity"]) is not int or data["capacity"] != capacity
            or type(max_rollback_sec) is not int or not 0 < max_rollback_sec < 86400):
        raise ValueError("verify placement, grant, inventory capacity and short rollback window")
    errors = []
    for name, profile in data["profiles"].items():
        traces = profile["lifecycle"]
        if not isinstance(traces, dict) or set(traces) != set(ROUTES):
            raise ValueError(f"{name}: require all lifecycle routes")
        for route, trace in traces.items():
            errors.extend(check_trace(name, route, trace, capacity, reward, max_rollback_sec))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    for field in ("revision", "review", "ui", "placement"):
        parser.add_argument("--" + field, required=True)
    parser.add_argument("--reward", type=int, required=True)
    parser.add_argument("--profile", dest="profiles", action="append", required=True)
    parser.add_argument("--mode", choices=("limits", "lifecycle"), default="limits")
    parser.add_argument("--capacity", type=int, help="inventory ceiling for lifecycle trials")
    parser.add_argument("--max-rollback-sec", type=int, help="maximum seconds per midnight crossing")
    args = vars(parser.parse_args())
    try:
        data = json.loads(args.pop("source").read_bytes(), object_pairs_hook=distinct)
        if args.pop("mode") == "lifecycle":
            issues = audit_lifecycle(data, **args)
            count = sum(len(steps) for _, steps in ROUTES.values())
            summary = dict(mode="lifecycle", **args)
        else:
            if args.pop("capacity") is not None or args.pop("max_rollback_sec") is not None:
                raise ValueError("use --mode lifecycle with inventory and time options")
            issues = audit(data, **args)
            count, summary = 4, {}
        print(json.dumps(dict(trials=count * len(args["profiles"]), failed=len(issues), errors=issues,
                              **summary)))
        return int(bool(issues))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        print(f"Invalid rewarded-video evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
