"""Compare observed Unity probe events with a pinned, ordered plan (see rewarded-boundaries.md)."""
import argparse
from decimal import Decimal, InvalidOperation
import hashlib
import json
from pathlib import Path
import re
import runpy
import sys

distinct = runpy.run_path(str(Path(__file__).with_name("rewarded-boundaries.py")))["distinct"]


def exact_float(token):
    value = float(token)
    if Decimal(token) != Decimal(str(value)):
        raise ValueError("number loses precision, use integer units or decimal strings")
    return value


def decode(raw):
    value = json.loads(raw, object_pairs_hook=distinct, parse_float=exact_float)
    # Reject NaN, infinity and overflow even in extra telemetry.
    json.dumps(value, allow_nan=False)
    return value


def encoded(value):
    # Python otherwise considers False, 0 and 0.0 equal, even inside containers.
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))


def review(plan_path, log_path, plan_sha, revision, profile):
    if not re.fullmatch("[0-9a-f]{40}", revision) or not re.fullmatch(r"gameview-[A-Za-z0-9_.-]+", profile):
        raise ValueError("supply the expected full revision and GameView profile")
    raw = plan_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != plan_sha:
        raise ValueError("unexpected plan SHA-256")
    plan = decode(raw.decode("utf-8-sig"))
    if (not isinstance(plan, dict) or set(plan) != {"profile", "steps"} or plan["profile"] != profile
            or not isinstance(plan["steps"], list) or not plan["steps"]):
        raise ValueError("require the planned profile and a nonempty sequence")
    steps = plan["steps"]
    errors = []
    digest = hashlib.sha256()
    last_frame = -1
    count = 0
    with log_path.open("rb") as stream:
        for count, line in enumerate(stream, 1):
            digest.update(line)
            if count > len(steps):
                raise ValueError("extra probe event")
            step = steps[count - 1]
            if (not isinstance(step, dict) or set(step) != {"id", "expect"}
                    or not isinstance(step["id"], str) or not step["id"].strip()
                    or not isinstance(step["expect"], dict) or not step["expect"]
                    or any(not k.strip() for k in step["expect"])):
                raise ValueError(f"step {count}: specify ID and expected fields")
            row = decode(line.decode("utf-8-sig" if count == 1 else "utf-8"))
            if (not isinstance(row, dict) or row.get("revision") != revision or row.get("profile") != profile
                    or row.get("id") != step["id"] or type(row.get("frame")) is not int
                    or row["frame"] < 0 or row["frame"] < last_frame or not isinstance(row.get("evidence"), dict)):
                raise ValueError(f"line {count}: unexpected revision, profile, ID, frame or evidence")
            last_frame = row["frame"]
            values = row["evidence"]
            missing = step["expect"].keys() - values.keys()
            if missing:
                raise ValueError(f"line {count}: missing fields {sorted(missing)}")
            wrong = [k for k, expected in step["expect"].items() if encoded(values[k]) != encoded(expected)]
            for key in ("error", "errors"):
                if row.get(key) or (key not in step["expect"] and values.get(key)):
                    wrong.append(key)
            if wrong:
                errors.append(dict(line=count, id=row["id"], frame=last_frame, fields=wrong))
    if count != len(steps):
        raise ValueError(f"incomplete trace: {count} of {len(steps)}")
    return dict(scope="observations_only", revision=revision, profile=profile, plan_sha256=plan_sha,
                trace_sha256=digest.hexdigest(), observations=count, failed=len(errors), errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("trace", type=Path)
    for arg in ("plan-sha", "revision", "profile"):
        parser.add_argument("--" + arg, required=True)
    args = parser.parse_args()
    try:
        result = review(args.plan, args.trace, args.plan_sha, args.revision, args.profile)
    except (ValueError, RecursionError, InvalidOperation, OSError) as exc:
        print(f"Invalid probe evidence: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=True))
    return int(bool(result["failed"]))


if __name__ == "__main__":
    sys.exit(main())
