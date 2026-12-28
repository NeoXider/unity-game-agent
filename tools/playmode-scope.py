"""Compare applicable NUnit Play Mode case names before signing off a Unity run."""
import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def inventory(names):
    if (not isinstance(names, list) or not names
            or not all(isinstance(n, str) and n.strip() for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("playmode_cases requires non-empty, unique NUnit fullname values")
    return set(names)


def passed(data, expected=None, *, named=False):
    """Check all outcomes, including additional tests introduced during repairs."""
    try:
        root = ET.fromstring(data)
    except (ET.ParseError, LookupError) as exc:
        raise ValueError(f"unreadable Play Mode XML: {exc}") from exc
    cases = root.findall(".//test-case")
    if root.tag != "test-run" or not cases:
        raise ValueError("no Play Mode tests discovered")
    if root.get("result") != "Passed" or any(c.get("result") != "Passed" for c in cases):
        raise ValueError("incomplete or failing Play Mode results")
    for field in ("total", "passed", "testcasecount"):
        if field in root.attrib and root.get(field) != str(len(cases)):
            raise ValueError(f"Play Mode {field} disagrees with XML test cases")
    for field in ("failed", "skipped", "inconclusive"):
        if root.get(field, "0") != "0":
            raise ValueError(f"nonzero Play Mode {field} count")
    if named or expected is not None:
        actual = inventory([c.get("fullname") for c in cases])
        if expected is not None:
            missing = sorted(inventory(expected) - actual)
            if missing:
                raise ValueError(f"{len(missing)} missing Play Mode cases, first: {missing[:5]}")
        return sorted(actual)
    return [c.get("fullname") for c in cases]


def focused(data, selection):
    """Check only the requested delta, never issue a full-suite verdict."""
    if not isinstance(selection, dict):
        raise ValueError("expected a focused test plan")
    names = inventory(selection.get("playmode_cases"))
    reasons = selection.get("reasons")
    if not isinstance(reasons, dict) or set(reasons) != names or any(
            not isinstance(v, str) or not v.strip() for v in reasons.values()):
        raise ValueError("supply one reason per selected case")
    fresh = passed(data, sorted(names))
    extra = set(fresh) - names
    if extra:
        raise ValueError(f"unrequested cases executed: {sorted(extra)[:5]}")
    return sorted(names)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path, help="baseline XML, or the actual filtered XML with --focused")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inventory", action="store_true", help="emit a JSON fragment for a new plan")
    mode.add_argument("--check", type=Path, help="new Play Mode XML to compare with the baseline")
    mode.add_argument("--focused", type=Path, help="check the supplied XML against the exact named delta plan")
    args = parser.parse_args(argv)
    try:
        if args.focused:
            selected = focused(args.baseline.read_bytes(), json.loads(args.focused.read_bytes()))
            print(f"Focused checks only: {len(selected)} selected cases passed. No full-suite verdict.")
            return 0
        cases = passed(args.baseline.read_bytes(), named=True)
        if args.inventory:
            print(json.dumps({"playmode_cases": cases}))
        else:
            fresh = passed(args.check.read_bytes(), cases)
            print(f"Play Mode coverage only: required={len(cases)} passed={len(fresh)}")
        return 0
    except (OSError, ValueError) as exc:
        print(f"Invalid Play Mode coverage: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
