"""Read-only Windows preflight for the assigned computer's Unity capacity. No launch or lease changes."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import sys
import time

# Keep command lines and project paths inside the probe. Any Unity process without a
# verifiable role is a blocker. A lone import worker can outlive a crashing editor.
PROBE = r"""
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=[System.Text.UTF8Encoding]::new($false)
$editors=@(Get-CimInstance Win32_Process -Filter "Name='Unity.exe'" | ForEach-Object {
  $born=if ($_.CreationDate) {$_.CreationDate.ToUniversalTime().Ticks} else {$null}
  [pscustomobject]@{pid=$_.ProcessId;parent=$_.ParentProcessId;started=$born;image=$_.ExecutablePath;command=$_.CommandLine}
})
$m=Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
if(!$m -or $null -eq $m.AvailableMBytes -or !$m.CommitLimit -or !$m.CommittedBytes){throw 'memory data unavailable'}
[pscustomobject]@{unity=$editors;ram_mib=[int]$m.AvailableMBytes;commit_mib=[int][Math]::Floor(($m.CommitLimit-$m.CommittedBytes)/1MB)} | ConvertTo-Json -Compress
"""


def windows_args(line):
    """Use Windows argument quoting, including empty strings and escaped quotes."""
    import ctypes
    from ctypes import wintypes
    shell = ctypes.WinDLL("shell32")
    kernel = ctypes.WinDLL("kernel32")
    split = shell.CommandLineToArgvW
    split.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    split.restype = ctypes.POINTER(wintypes.LPWSTR)
    release = kernel.LocalFree
    release.argtypes = [ctypes.c_void_p]
    release.restype = ctypes.c_void_p
    count = ctypes.c_int()
    values = split(line, ctypes.byref(count))
    if not values:
        raise RuntimeError("cannot identify Unity arguments")
    try:
        return list(values[:count.value])
    finally:
        release(values)


def editor_fields(args, *, parent=None):
    """Only a name argument can identify a worker. A log path cannot."""
    if not args:
        return "unknown", None
    tokens = [str(v).casefold() for v in args[1:]]
    projects = [i for i, v in enumerate(tokens, 1) if v == "-projectpath"]
    names = [i for i, v in enumerate(tokens, 1) if v == "-name"]
    if (len(projects) != 1 or projects[0] + 1 >= len(args)
            or len(names) > 2 or (names and names[-1] + 1 >= len(args))):
        return "unknown", None
    parents = [i for i, v in enumerate(tokens, 1) if v == "-parentpid"]
    if parents and (len(parents) != 1 or parents[0] + 1 >= len(args)
                    or type(parent) is not int or parent <= 0 or args[parents[0] + 1] != str(parent)):
        return "unknown", None
    name = args[names[0] + 1] if names else ""
    # Unity 6000.6 workers can append a generic name. Hardware import workers
    # can use D3D12 instead of the headless switch.
    if len(names) == 2:
        hardware_import = (name.startswith("AssetImportWorkerHW")
                           and {"-adb2", "-noupm", "-force-d3d12"}.issubset(tokens))
        if (not parents or "-batchmode" not in tokens
                or (not hardware_import and "-nographics" not in tokens)
                or args[names[1] + 1] != "AssetImport"
                or not re.fullmatch(r"AssetImportWorker(?:HW)?[0-9]+", name)):
            return "unknown", None
    project = args[projects[0] + 1]
    if names:
        if re.fullmatch(r"AssetImportWorker(?:HW[0-9]+|[0-9]*)", name, re.I):
            return "import", project
        if not name or "assetimportworker" in name.casefold():
            return "unknown", None
    return "batch" if "-batchmode" in tokens else "interactive", project


BROKER = "--internal-auth-broker-serve"


def cli_broker(image, args):
    """Exclude only the installed per-user CLI serving its own helper process."""
    local = os.environ.get("LOCALAPPDATA")
    if not local or not isinstance(image, str) or len(args) != 2 or args[1] != BROKER:
        return False
    path = Path(local) / "Unity" / "bin" / "unity.exe"
    try:
        return (path.is_absolute() and Path(image) == path == Path(args[0])
                and path.is_file() and path.resolve(strict=True) == path)
    except (OSError, ValueError, RuntimeError):
        return False


def editor_image(command, image):
    if not command or not isinstance(image, str) or not image:
        return False
    path = Path(image)
    return (path.is_absolute() and Path(command) == path and path.name.casefold() == "unity.exe"
            and path.parent.name.casefold() == "editor" and path.is_file())


def gameview_command(args, target, *, image=None):
    """Validate a proposed or observed direct Editor command. Never run it."""
    if not args or any(not isinstance(v, str) for v in args):
        raise ValueError("GameView requires a direct Editor command")
    switches = {v.casefold() for v in args[1:]}
    if switches.intersection({"-batchmode", "-nographics", "-quit", BROKER}):
        raise ValueError("GameView requires an interactive Editor. Keep batch runs for non-visual checks.")
    kind, project = editor_fields(args)
    if kind != "interactive" or not project or not Path(project).is_absolute():
        raise ValueError("GameView needs one interactive Editor with an absolute -projectPath")
    if not editor_image(args[0], args[0] if image is None else image):
        raise ValueError("GameView requires the verified Unity Editor executable")
    if not (target / "ProjectSettings" / "ProjectVersion.txt").is_file() or not target.samefile(project):
        raise ValueError("GameView project differs from the current Unity root")


def gameview_editor(pid, target, rows=None):
    """Read one exact PID. This is not permission to use or open the Editor."""
    if type(pid) is not int or pid <= 0:
        raise ValueError("expected a positive Unity Editor PID")
    if rows is None:
        rows = windows_snapshot()["unity"]
    hits = [row for row in rows if row.get("pid") == pid]
    if len(hits) != 1 or not hits[0].get("image") or not hits[0].get("command"):
        raise ValueError("no uniquely identifiable live Editor for --gameview-pid")
    row = hits[0]
    gameview_command(windows_args(row["command"]), target, image=row["image"])
    reason = editor_wait(parse_processes(rows), target, None, using_pid=pid)
    if reason:
        raise ValueError("ambiguous GameView ownership: " + reason)
    return {"pid": pid, "kind": "interactive"}


def parse_processes(rows):
    if not isinstance(rows, list):
        raise ValueError("expected Unity process list")
    result = []
    for row in rows:
        line = row.get("command")
        args = windows_args(line) if isinstance(line, str) and line.strip() else []
        if cli_broker(row.get("image"), args):
            continue
        image = row.get("image")
        if (not args or not editor_image(args[0], image)
                or any(arg.casefold().startswith(BROKER) for arg in args[1:])):
            kind, project = "unknown", None
        else:
            kind, project = editor_fields(args, parent=row.get("parent"))
        result.append(dict(pid=row.get("pid"), parent=row.get("parent"), started=row.get("started"),
                           kind=kind, project=project))
    return result


def unique_settings(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key in machine settings")
        result[key] = value
    return result


def declared_game(project):
    """Read the game contract used by the LogicAtlas Android preflight."""
    location = project / "Reconstruction" / "project.json"
    try:
        with location.open("rb") as stream:
            data = stream.read(65537)
    except FileNotFoundError:
        return None
    if len(data) > 65536:
        raise ValueError("oversized game project manifest")
    manifest = json.loads(data, object_pairs_hook=unique_settings)
    if not isinstance(manifest, dict) or type(manifest.get("schema")) is not int or manifest["schema"] != 1:
        return None
    game_id = manifest.get("game_id")
    return game_id.strip() if isinstance(game_id, str) and game_id.strip() else None


def editor_policy():
    """Read the assigned machine's limit. A launch hint never grants a lease."""
    raw = os.environ.get("UNITY_EDITOR_LIMIT")
    if raw is not None and (not raw.isascii() or not raw.isdecimal()
                            or len(raw) > 2 or not 1 <= int(raw) <= 32 or str(int(raw)) != raw):
        raise ValueError("invalid runner Unity editor limit")
    local, machine = os.environ.get("LOCALAPPDATA"), os.environ.get("COMPUTERNAME")
    host = {}
    if local and machine:
        path = Path(local) / "LogicAtlas" / "unity-slots.json"
        try:
            policy = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_settings)
        except FileNotFoundError:
            policy = {}
        if not isinstance(policy, dict):
            raise ValueError("invalid machine policy")
        if str(policy.get("computer", "")).casefold() == machine.casefold():
            host = policy
    ceiling = host.get("second_slot_commit_mib", 0)
    if type(ceiling) is not int or ceiling < 0:
        raise ValueError("invalid shared editor memory reserve")
    target = Path.cwd().resolve()
    if not (target / "ProjectSettings" / "ProjectVersion.txt").is_file():
        target = None
    if raw is not None:
        # The runner selects the computer at dispatch. A local file cannot
        # increase that limit, including after a move to a smaller machine.
        return int(raw), target, ceiling, "runner"
    if not host:
        return 1, None, 0, "default"
    limit = host.get("limit")
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError("invalid local Unity editor limit")
    # Preserve existing installations that opted in for specific projects.
    if "targets" in host:
        targets = host["targets"]
        if not isinstance(targets, list) or any(not isinstance(p, str) or not Path(p).is_absolute()
                                                for p in targets):
            raise ValueError("invalid local Unity project list")
        if target is None or not any(Path(p).resolve() == target for p in targets):
            return 1, None, 0, "default"
    return limit, target, ceiling, "computer"


def local_policy(*, include_budget=False):
    """Compatibility for callers checking whether multi-editor observation is needed."""
    limit, target, reserve, _ = editor_policy()
    if limit <= 1 or target is None:
        return None
    return (target, reserve) if include_budget else target


def editor_wait(entries, target, limit, *, identities=None, using_pid=None):
    """Validate all processes. Reusing a verified Editor does not request another slot."""
    if using_pid is not None and (type(using_pid) is not int or using_pid <= 0):
        raise ValueError("invalid live Editor PID")
    if using_pid is None and (type(limit) is not int or not 1 <= limit <= 32):
        raise ValueError("invalid editor limit")
    if not entries:
        return "unknown_editor" if using_pid is not None else None
    if target is None:
        return "exclusive_or_unknown_target"
    roots, workers, pids, projects, games = {}, [], set(), set(), set()
    starts = {}
    try:
        target = Path(target)
        if not (target / "ProjectSettings" / "ProjectVersion.txt").is_file():
            return "unknown_target"
        selected = target.stat()
        selected_project = (selected.st_dev, selected.st_ino)
        selected_game = declared_game(target)
        for row in entries:
            pid, kind = row["pid"], row["kind"]
            if type(pid) is not int or pid <= 0 or pid in pids:
                return "unknown_editor"
            if "started" in row and (type(row["started"]) is not int or row["started"] <= 0):
                return "unknown_editor"
            pids.add(pid)
            starts[pid] = row.get("started")
            path = Path(row["project"])
            if not path.is_absolute() or not (path / "ProjectSettings" / "ProjectVersion.txt").is_file():
                return "unknown_project"
            stat = path.stat()
            if not stat.st_ino:
                return "unknown_project"
            project = (stat.st_dev, stat.st_ino)
            if kind == "import":
                workers.append((row["parent"], project, pid))
            elif kind in ("batch", "interactive"):
                if project == selected_project:
                    if pid != using_pid:
                        return "project_busy"
                    if kind != "interactive":
                        return "unknown_editor"
                if project in projects:
                    return "duplicate_project"
                game_id = selected_game if project == selected_project else declared_game(path)
                if game_id is not None:
                    if game_id in games or (game_id == selected_game and project != selected_project):
                        return "game_copy_active"
                    games.add(game_id)
                projects.add(project)
                roots[pid] = project
                if identities is not None:
                    identities.append((pid, kind, row.get("started"), project))
            else:
                return "unknown_editor"
        for parent, project, pid in workers:
            if type(parent) is not int or roots.get(parent) != project:
                return "unmatched_worker"
            if starts[parent] is not None and starts[pid] is not None and starts[parent] > starts[pid]:
                return "unmatched_worker"
    except (OSError, KeyError, TypeError, ValueError):
        return "unknown_project"
    if not roots:
        return "unknown_editor"
    if using_pid is not None:
        return None if roots.get(using_pid) == selected_project else "unknown_editor"
    return "editor_limit" if len(roots) >= limit else None


def second_slot(entries, target):
    """Legacy two-editor diagnostic. New launch checks use editor_policy()."""
    return bool(entries) and editor_wait(entries, target, 2) is None


def apply_policy(data, policy):
    limit, target, reserve, source = policy
    entries = data["unity"]
    if not isinstance(entries, list) or any(not isinstance(row, dict) for row in entries):
        raise ValueError("invalid Unity inventory")
    identities = []
    reason = editor_wait(entries, target, limit, identities=identities)
    data["_observation"] = sorted(identities)
    data.update(editor_limit=limit, limit_source=source,
                editors_open=sum(r.get("kind") in ("batch", "interactive") for r in entries),
                editor_wait_reason=reason)
    if entries and not reason:
        data["additional_slot"] = True
        data["shared_commit_mib"] = reserve
        if data["editors_open"] == 1:
            data["second_slot"] = True
            data["second_slot_commit_mib"] = reserve
    for row in entries:
        row.pop("project", None)
        row.pop("started", None)
    return data


def shared_slot(data):
    return data.get("additional_slot") is True or data.get("second_slot") is True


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


def windows_snapshot():
    if os.name != "nt":
        raise RuntimeError("use this probe on the assigned Windows runner")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", PROBE],
                            capture_output=True, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError("Windows could not verify Unity processes and memory")
    return json.loads(result.stdout)


def snapshot():
    data = windows_snapshot()
    data['unity'] = parse_processes(data.get('unity'))
    return apply_policy(data, editor_policy())


def blockers(data, minimum):
    if not isinstance(data.get("unity"), list) or any(type(data.get(k)) is not int for k in ("ram_mib", "commit_mib")):
        raise ValueError("incomplete runner observation")
    reasons = []
    if any(v["free_mib"] < v["planned_mib"] + v["reserve_mib"] for v in data.get("volumes", [])):
        reasons.append("low_disk_mib")
    if data["unity"] and (not shared_slot(data) or data.get("editor_wait_reason")
                          or ("editor_limit" in data and data.get("editors_open", 0) >= data["editor_limit"])):
        reasons.append("unity_present")
    for field in ("ram_mib", "commit_mib"):
        floor = minimum
        if field == "commit_mib" and shared_slot(data):
            floor = max(floor, data.get("shared_commit_mib", 0), data.get("second_slot_commit_mib", 0))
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
    observation = None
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
        previous = [] if shared_slot(data) else data["unity"]
        current = (data.get("editor_limit"), data.get("shared_commit_mib"), data.get("limit_source"),
                   data.get("_observation"), sorted((row["pid"], row["kind"], row.get("started"))
                   for row in data["unity"] if isinstance(row, dict) and type(row.get("pid")) is int
                   and row.get("kind") in ("batch", "interactive")))
        if observation != current:
            clear_since = None
        observation = current
        if reasons:
            clear_since = None
        elif clear_since is None:
            clear_since = elapsed
        stable = 0 if clear_since is None else elapsed - clear_since
        if not reasons and stable < stable_seconds:
            reasons.append("stability_pending")
        if not reasons or elapsed >= seconds:
            result = data.copy()
            result.pop("_observation", None)
            return dict(result, status="waiting" if reasons else "recheck_lease", reasons=reasons,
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
    parser.add_argument("--gameview-launch", nargs=argparse.REMAINDER,
                        help="validate a proposed Editor executable and arguments after this flag, without launching")
    args = parser.parse_args()
    if args.gameview_launch is not None:
        try:
            gameview_command(args.gameview_launch, Path.cwd())
        except ValueError as exc:
            parser.error(str(exc))
        except OSError:
            parser.error("cannot identify the proposed GameView Editor or project")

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
