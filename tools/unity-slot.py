"""Read-only Windows preflight for an exclusive Unity Editor slot. No launch or lease changes."""
import argparse
import json
import os
import subprocess
import sys
import time

# Keep command lines and project paths inside the probe. Any Unity process without a
# verifiable role is a blocker. A lone import worker can outlive a crashing editor.
PROBE = r"""
$ErrorActionPreference='Stop'
$editors=@(Get-CimInstance Win32_Process -Filter "Name='Unity.exe'" | ForEach-Object {
  $line=$_.CommandLine
  $kind=if(-not $line){'unknown'}elseif($line -match 'AssetImportWorker'){'import'}elseif($line -match '-batchmode'){'batch'}else{'interactive'}
  [pscustomobject]@{pid=$_.ProcessId;kind=$kind}
})
$m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
if(!$m -or $null -eq $m.AvailableMBytes -or !$m.CommitLimit -or !$m.CommittedBytes){throw 'memory data unavailable'}
[pscustomobject]@{unity=$editors;ram_mib=[int]$m.AvailableMBytes;commit_mib=[int][Math]::Floor(($m.CommitLimit-$m.CommittedBytes)/1MB)} | ConvertTo-Json -Compress
"""


def snapshot():
    if os.name != "nt":
        raise RuntimeError("use this probe on the assigned Windows runner")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PROBE],
                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError("Windows could not verify Unity processes and memory")
    return json.loads(result.stdout)


def blockers(data, minimum):
    if not isinstance(data.get("unity"), list) or any(type(data.get(k)) is not int for k in ("ram_mib", "commit_mib")):
        raise ValueError("incomplete runner observation")
    reasons = []
    if data["unity"]:
        reasons.append("unity_present")
    for field in ("ram_mib", "commit_mib"):
        if data[field] < minimum:
            reasons.append("low_" + field)
    return reasons


def observe(seconds, minimum, read=snapshot, clock=time.monotonic, sleep=time.sleep, *, stable_seconds=0):
    if not 0 <= seconds <= 120 or minimum < 1:
        raise ValueError("wait between 0 and 120 seconds and use a positive memory threshold")
    if not 0 <= stable_seconds <= seconds:
        raise ValueError("the stability window must fit inside the wait budget")
    start = clock()
    clear_since = None
    samples = 0
    while True:
        data = read()
        reasons = blockers(data, minimum)
        elapsed = clock() - start
        samples += 1
        if reasons:
            clear_since = None
        elif clear_since is None:
            clear_since = elapsed
        stable = 0 if clear_since is None else elapsed - clear_since
        if not reasons and stable < stable_seconds:
            reasons.append("stability_pending")
        if not reasons or elapsed >= seconds:
            return dict(data, status="waiting" if reasons else "recheck_lease", reasons=reasons,
                        elapsed_s=round(elapsed, 2), stable_s=round(stable, 2), samples=samples)
        pause = min(15, seconds - elapsed)
        if clear_since is not None:
            pause = min(pause, stable_seconds - stable)
        sleep(pause)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wait", type=int, default=0, help="maximum observation window, 0 to 120 seconds")
    parser.add_argument("--stable", type=int, default=0, help="require consecutive clear observations for this many seconds")
    parser.add_argument("--min-mib", type=int, default=4096, help="minimum available RAM and commit headroom")
    args = parser.parse_args()
    try:
        result = observe(args.wait, args.min_mib, stable_seconds=args.stable)
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError, AttributeError) as exc:
        print(type(exc).__name__ + ": cannot establish readiness", file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, separators=(",", ":")))
    sys.exit(1 if result["reasons"] else 0)
