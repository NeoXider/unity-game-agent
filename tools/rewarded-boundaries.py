"""Audit isolated Unity rewarded-video daily limit 0/1 trials and visible-offer events."""
import argparse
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


def audit(data, revision, review, ui, profiles, placement, reward):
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
    offer = "ad_rv_offer {placement=" + placement + "}"
    errors = []
    for name in profiles:
        if not name.startswith("gameview-") or not name[9:].strip():
            raise ValueError("expected a GameView profile")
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    for field in ("revision", "review", "ui", "placement"):
        parser.add_argument("--" + field, required=True)
    parser.add_argument("--reward", type=int, required=True)
    parser.add_argument("--profile", dest="profiles", action="append", required=True)
    args = vars(parser.parse_args())
    try:
        data = json.loads(args.pop("source").read_bytes(), object_pairs_hook=distinct)
        issues = audit(data, **args)
        print(json.dumps(dict(trials=4 * len(args["profiles"]), failed=len(issues), errors=issues)))
        return int(bool(issues))
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
        print(f"Invalid rewarded-video evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
