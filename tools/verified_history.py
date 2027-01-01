"""Discover archived Play Mode receipts under one already computed verification key."""
from collections import Counter
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import stat
import xml.etree.ElementTree as ET


_DIGEST = re.compile("[a-f0-9]{64}")


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def _directory(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if _linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"expected an ordinary archive directory: {path}")
    return True


def _folders(root, key):
    # Only the two producer layouts. Never descend into an unrelated scope.
    if ".." in root.parts:
        raise ValueError(f"unsafe archive root: {root}")
    if not all(_directory(part) for part in (*reversed(root.parents), root)):
        return
    if _directory(root / key):
        yield root / key
    for group in root.iterdir():
        if _DIGEST.fullmatch(group.name):
            continue
        info = group.lstat()
        if not _linked(info) and stat.S_ISDIR(info.st_mode) and _directory(group / key):
            yield group / key


def _read(path):
    info = path.lstat()
    if _linked(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"expected independent archive file: {path}")
    return path.read_bytes()


def _unique(items):
    data = dict(items)
    if len(data) != len(items):
        raise ValueError("duplicate receipt field")
    return data


def attempt_time(value):
    if not isinstance(value, str) or not value:
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo else None


def unresolved(attempts):
    """Leave a failure open unless a confirmed recheck started after it ended."""
    latest_pass, failures = {}, []
    for passed, names, when in attempts:
        if not passed:
            failures.extend((name, when) for name in names)
        elif when:
            for name in names:
                latest_pass[name] = max(when, latest_pass.get(name, when))
    return {name for name, end in failures
            if end is None or name not in latest_pass or latest_pass[name] <= end}


def _attempt(path, expected):
    digest = path.parent.name
    record = json.loads(_read(path).decode("utf-8-sig"), object_pairs_hook=_unique)
    if (not isinstance(record, dict) or any(record.get(k) != v for k, v in expected.items())
            or record.get("sha256") != digest or record.get("outcome") not in ("passed", "diagnostic")
            or type(record.get("cases")) is not int or record["cases"] < 1):
        raise ValueError("inconsistent receipt identity, outcome or count")
    raw = _read(path.parent / expected["evidence"])
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("evidence digest changed")
    root = ET.fromstring(raw)
    cases = root.findall(".//test-case")
    results = {case.get("fullname"): case.get("result") for case in cases}
    passed = record["outcome"] == "passed"
    if (root.tag != "test-run" or not root.get("result") or (root.get("result") == "Passed") != passed
            or len(cases) != record["cases"] or len(results) != len(cases)
            or any(not name or name.strip() != name for name in results)
            or any(p.get("value", "").casefold() != "playmode" for p in root.findall(".//property[@name='platform']"))):
        raise ValueError("inconsistent Play Mode XML or case identities")
    counts = Counter(results.values())
    if (counts.keys() - {"Passed", "Failed", "Skipped", "Inconclusive"}
            or any(root.get(k, str(len(cases))) != str(len(cases)) for k in ("total", "testcasecount"))
            or any(root.get(k.lower(), str(counts[k])) != str(counts[k])
                   for k in ("Passed", "Failed", "Skipped", "Inconclusive"))
            or any(c.get("result") == "Passed" and (c.find("failure") is not None or c.get("label")) for c in cases)):
        raise ValueError("inconsistent Play Mode outcomes")
    failed = {name for name, result in results.items() if result != "Passed"}
    if passed == bool(failed):
        raise ValueError("mixed success or suite failure without named failed cases")
    start, end = attempt_time(root.get("start-time")), attempt_time(root.get("end-time"))
    if start and end and end < start:
        start = end = None
    return passed, set(results) if passed else failed, start if passed else end


def resolve(plan_path, plan, key, roots=()):
    """Return candidate receipts and names to remove after completed() merges prior evidence."""
    if plan.get("lane") != "playmode":
        return [], set()
    if (not _DIGEST.fullmatch(key) or plan.get("role") not in ("author", "independent")
            or not re.fullmatch("[a-f0-9]{40}", plan["revision"])):
        raise ValueError("invalid archived Play Mode scope")
    expected = dict(scope_key=key, revision=plan["revision"], role=plan["role"], lane="playmode",
                    evidence=f"PlayMode-{plan['revision']}.xml")
    base = Path(plan_path).absolute().parent
    locations = [base / "archives", base.parent / "archives", *(Path(root).absolute() for root in roots)]
    folders = {folder for root in dict.fromkeys(locations) for folder in _folders(root, key)}
    receipts, attempts = [], []
    for folder in sorted(folders):
        for directory in sorted(folder.iterdir()):
            if not _DIGEST.fullmatch(directory.name):
                if stat.S_ISREG(directory.lstat().st_mode):
                    continue
                raise ValueError(f"unexpected archive entry in this scope: {directory}")
            path = directory / "receipt.json"
            try:
                if not _directory(directory):
                    raise ValueError("missing digest directory")
                attempt = _attempt(path, expected)
            except (OSError, ValueError, LookupError, ET.ParseError) as exc:
                raise ValueError(f"invalid archived Play Mode receipt {path}: {exc}") from exc
            attempts.append(attempt)
            if attempt[0]:
                receipts.append(path)
    # File times cannot prove order. A successful attempt must start strictly
    # after every conflicting run ended, even across different groups.
    return receipts, unresolved(attempts)
