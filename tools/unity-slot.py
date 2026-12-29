"""Read-only Windows preflight for an exclusive Unity Editor slot. No launch or lease changes."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import time

# Keep command lines and project paths inside the probe. Any Unity process without a
# verifiable role is a blocker. A lone import worker can outlive a crashing editor.
PROBE = r"""
$ErrorActionPreference='Stop'
$editors=@(Get-CimInstance Win32_Process -Filter "Name='Unity.exe'" | ForEach-Object {
  $line=$_.CommandLine
  $kind=if(-not $line){'unknown'}elseif($line -match 'AssetImportWorker'){'import'}elseif($line -match '-batchmode'){'batch'}else{'interactive'}
  $project=$null
  if ($line -match '(?:^|\s)"?-projectPath"?\s+(?:"([^"]+)"|(\S+))') {
    $project=if ($Matches[1]) {$Matches[1]} else {$Matches[2]}
  }
  [pscustomobject]@{pid=$_.ProcessId;kind=$kind;parent=$_.ParentProcessId;project=$project}
})
$m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
if(!$m -or $null -eq $m.AvailableMBytes -or !$m.CommitLimit -or !$m.CommittedBytes){throw 'memory data unavailable'}
[pscustomobject]@{unity=$editors;ram_mib=[int]$m.AvailableMBytes;commit_mib=[int][Math]::Floor(($m.CommitLimit-$m.CommittedBytes)/1MB)} | ConvertTo-Json -Compress
"""


def local_policy(*, include_budget=False):
    """Only explicit machine and target matches can opt into a second editor."""
    local = os.environ.get("LOCALAPPDATA")
    if not local or not os.environ.get("COMPUTERNAME"):
        return None
    path = Path(local) / "LogicAtlas" / "unity-slots.json"
    if not path.is_file():
        return None
    policy = json.loads(path.read_text(encoding="utf-8-sig"))
    target = Path.cwd().resolve()
    if (policy.get("computer") != os.environ["COMPUTERNAME"]
            or policy.get("limit") != 2 or not isinstance(policy.get("targets"), list)
            or not (target / "ProjectSettings" / "ProjectVersion.txt").is_file()):
        return None
    for allowed in policy["targets"]:
        if isinstance(allowed, str) and Path(allowed).is_absolute() and Path(allowed).resolve() == target:
            budget = policy.get("second_slot_commit_mib", 0)
            if type(budget) is not int or budget < 0:
                raise ValueError("invalid second editor commit reserve")
            return (target, budget) if include_budget else target
    return None


def second_slot(entries, target):
    if target is None or not entries:
        return False
    roots = [r for r in entries if r.get("kind") in ("batch", "interactive")]
    if len(roots) != 1:
        return False
    root = roots[0]
    pid = root.get("pid")
    if type(pid) is not int or pid <= 0:
        return False
    try:
        for entry in entries:
            if entry is not root and (entry.get("kind") != "import" or entry.get("parent") != pid):
                return False
            project = entry.get("project")
            if not project or not Path(project).is_absolute():
                return False
            if entry is root:
                continue
            if not os.path.samefile(project, root["project"]):
                return False
        return (Path(root["project"], "ProjectSettings", "ProjectVersion.txt").is_file()
                and not os.path.samefile(root["project"], target))
    except (OSError, KeyError, TypeError, ValueError):
        return False


def storage_budget(outputs=(), reserve=4096, disk_usage=shutil.disk_usage):
    """Combine capture and export estimates on each distinct volume without creating directories."""
    if reserve < 1:
        raise ValueError("reserve must be positive")
    volumes = {}
    for location, size in [(Path.cwd(), 0), (Path(tempfile.gettempdir()), 0), *outputs]:
        planned = int(size)
        if planned < 0:
            raise ValueError("output size cannot be negative")
        path = Path(location).resolve()
        while not path.exists() and path.parent != path:
            path = path.parent
        if not path.is_dir():
            raise ValueError("expected an output folder")
        device = path.stat().st_dev
        if device not in volumes:
            volumes[device] = dict(volume=path.anchor, free_mib=disk_usage(path).free // (1024**2),
                                   planned_mib=0, reserve_mib=reserve)
        volumes[device]["planned_mib"] += planned
    return list(volumes.values())


def snapshot():
    if os.name != "nt":
        raise RuntimeError("use this probe on the assigned Windows runner")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PROBE],
                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError("Windows could not verify Unity processes and memory")
    data = json.loads(result.stdout)
    policy = local_policy(include_budget=True)
    if policy and second_slot(data["unity"], policy[0]):
        data["second_slot"] = True
        data["second_slot_commit_mib"] = policy[1]
    for row in data["unity"]:
        row.pop("project", None)
    return data


def blockers(data, minimum):
    if not isinstance(data.get("unity"), list) or any(type(data.get(k)) is not int for k in ("ram_mib", "commit_mib")):
        raise ValueError("incomplete runner observation")
    reasons = []
    if any(v["free_mib"] < v["planned_mib"] + v["reserve_mib"] for v in data.get("volumes", [])):
        reasons.append("low_disk_mib")
    if data["unity"] and data.get("second_slot") is not True:
        reasons.append("unity_present")
    for field in ("ram_mib", "commit_mib"):
        floor = minimum
        if field == "commit_mib" and data.get("second_slot") is True:
            floor = max(floor, data.get("second_slot_commit_mib", 0))
        if data[field] < floor:
            reasons.append("low_" + field)
    return reasons


def unity_still_present(entries):
    """A positive observation can only prolong a wait. Never infer readiness here."""
    try:
        import psutil
    except ImportError:
        return False
    for entry in entries:
        pid = entry.get("pid") if isinstance(entry, dict) else None
        if type(pid) is not int or pid <= 0:
            continue
        try:
            if psutil.Process(pid).name().lower() == "unity.exe":
                return True
        except (OSError, psutil.Error):
            continue
    return False


def observe(seconds, minimum, read=snapshot, clock=time.monotonic, sleep=time.sleep, *,
            stable_seconds=0, still_busy=None):
    if not 0 <= seconds <= 120 or minimum < 1:
        raise ValueError("wait between 0 and 120 seconds and use a positive memory threshold")
    if not 0 <= stable_seconds <= seconds:
        raise ValueError("the stability window must fit inside the wait budget")
    start = clock()
    clear_since = None
    samples = busy_rechecks = 0
    previous = []
    if still_busy is None and read is snapshot and local_policy() is None:
        still_busy = unity_still_present
    while True:
        remaining = seconds - (clock() - start)
        if previous and remaining > 0 and still_busy and still_busy(previous):
            # Skip only intermediate blocked samples. The last report and every
            # clear observation must use current process and memory data.
            busy_rechecks += 1
            sleep(max(0, min(15, seconds - (clock() - start))))
            continue
        data = read()
        reasons = blockers(data, minimum)
        elapsed = clock() - start
        samples += 1
        previous = [] if data.get("second_slot") else data["unity"]
        if reasons:
            clear_since = None
        elif clear_since is None:
            clear_since = elapsed
        stable = 0 if clear_since is None else elapsed - clear_since
        if not reasons and stable < stable_seconds:
            reasons.append("stability_pending")
        if not reasons or elapsed >= seconds:
            return dict(data, status="waiting" if reasons else "recheck_lease", reasons=reasons,
                        elapsed_s=round(elapsed, 2), stable_s=round(stable, 2), samples=samples, busy_rechecks=busy_rechecks)
        pause = min(15, seconds - elapsed)
        if clear_since is not None:
            pause = min(pause, stable_seconds - stable)
        sleep(pause)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait", type=int, default=0, help="maximum observation window, 0 to 120 seconds")
    parser.add_argument("--stable", type=int, default=0, help="require consecutive clear observations for this many seconds")
    parser.add_argument("--min-mib", type=int, default=4096, help="minimum available RAM and commit headroom")
    parser.add_argument("--output", action="append", nargs=2, metavar=("FOLDER", "MIB"),
                        help="planned additional bytes in MiB, repeat for each export or capture")
    parser.add_argument("--reserve-mib", type=int, default=4096, help="free space to keep per volume")
    args = parser.parse_args()

    def sample():
        return dict(snapshot(), volumes=storage_budget(args.output or (), args.reserve_mib))

    try:
        result = observe(args.wait, args.min_mib, stable_seconds=args.stable, read=sample,
                         still_busy=unity_still_present if local_policy() is None else None)
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError, AttributeError) as exc:
        print(type(exc).__name__ + ": cannot establish readiness", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(1 if result["reasons"] else 0)
