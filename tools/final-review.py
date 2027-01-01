"""Verify a frozen full-game QA matrix for one installed standalone APK. Python 3.9+, Pillow."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
import sys
import zipfile
import zlib


prevention = runpy.run_path(str(Path(__file__).with_name("prevention.py")))
motion = runpy.run_path(str(Path(__file__).with_name("motion-parity.py")))
ui = runpy.run_path(str(Path(__file__).with_name("ui-review.py")))
apk = runpy.run_path(str(Path(__file__).with_name("apk-check.py")))
playmode = runpy.run_path(str(Path(__file__).with_name("playmode-scope.py")))
required = ui["required"]
AREAS = {"tz", "gameplay", "audio", "animation", "vfx", "android", "build"}
PACKAGE = re.compile(r"[a-zA-Z]\w*(?:\.[a-zA-Z]\w*)+", re.ASCII)
PROJECT_FILES = ("Packages/manifest.json", "ProjectSettings/ProjectVersion.txt",
                 "GDD/GDD.md", "TZ/MVP.md", "Reconstruction/README.md", "Reconstruction/project.json")
CACHE_DIRS = {"library", "temp", "obj", ".cache", "__pycache__", "node_modules", ".gradle"}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=ui["distinct_keys"])


def freeze(plan):
    if "size_budget" in plan and plan["size_budget"] not in apk["SIZE_BUDGETS"]:
        raise ValueError("invalid size budget")
    if not PACKAGE.fullmatch(plan["package"]):
        raise ValueError("invalid package")
    if not re.fullmatch(r"[0-9a-f]{64}:[1-9][0-9]*", required(plan, "ui")):
        raise ValueError("expected ui plan key:count")
    if "playmode_cases" in plan:
        playmode["inventory"](plan["playmode_cases"])
    if "motion" in plan:
        scope = plan["motion"]
        if (not isinstance(scope, dict) or set(scope) != {"key", "reward_routes"}
                or not re.fullmatch(r"[0-9a-f]{64}", required(scope, "key"))):
            raise ValueError("freeze the motion key and approved reward routes")
        routes = scope["reward_routes"]
        if (not isinstance(routes, dict) or any(not name.strip() or name.strip() != name
                or kind not in ("chest", "prize") for name, kind in routes.items())):
            raise ValueError("map the approved reward route IDs to chest or prize")
    devices = plan["android_profiles"]
    if (not isinstance(devices, list) or not devices
            or not all(isinstance(d, str) and d.strip() for d in devices) or len(set(devices)) != len(devices)):
        raise ValueError("list the unique Android profile IDs")
    if len(devices) < 4 or any(not item.startswith("android-") or not item[8:].strip() for item in devices):
        raise ValueError("require at least four android-<id> profiles")
    if int(plan["ui"].split(":")[1]) % (2 * len(devices)):
        raise ValueError("incomplete paired UI count")
    if "overlay_sha256" in plan and not re.fullmatch("[0-9a-f]{64}", required(plan, "overlay_sha256")):
        raise ValueError("invalid supplemental overlay guard hash")
    if "cutout_profiles" in plan:
        names = plan["cutout_profiles"]
        allowed = set(devices) | {"gameview-" + item[8:] for item in devices}
        if (not isinstance(names, list) or not names or not all(isinstance(k, str) and k in allowed for k in names)
                or len(set(names)) != len(names)):
            raise ValueError("invalid pinned cutout profiles")
    checks = ui["unique_map"](plan["checks"], ["id"])
    areas = set()
    for (name,), check in checks.items():
        if name.startswith("level:"):
            raise ValueError("level: IDs are generated from levels")
        areas.add(required(check, "area"))
        required(check, "expected")
    if areas != AREAS:
        raise ValueError(f"missing areas {sorted(AREAS - areas)}, unknown {sorted(areas - AREAS)}")
    levels = plan["levels"]
    if not isinstance(levels, list) or not levels:
        raise ValueError("provide the full level inventory")
    expected = {name for name, in checks}
    prevention["validate_plan"](plan, expected)
    if "require_interactions" in plan and type(plan["require_interactions"]) is not bool:
        raise ValueError("use a boolean for require_interactions")
    for level in levels:
        if not isinstance(level, str) or not level.strip() or level != level.strip() or f"level:{level}" in expected:
            raise ValueError(f"invalid or duplicate level ID {level}")
        expected.add(f"level:{level}")
    data = json.dumps(plan, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf-8")).hexdigest(), expected


def verify_project(repo, revision, package, *, origin_branch=None):
    """Only final game acceptance needs a complete, committed Unity checkout."""
    root = repo.resolve(strict=True)

    def git(*args):
        result = subprocess.run(["git", "-C", root, *args], capture_output=True,
                                encoding="utf-8", errors="replace", timeout=120)
        if result.returncode:
            raise ValueError(f"git {args[0]} failed: {result.stderr.strip()}")
        return result.stdout.rstrip("\r\n")

    if Path(git("rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("--repo must be both the Unity root and Git top level")
    if revision != "HEAD":
        if not re.fullmatch("[0-9a-f]{40}", revision) or git("rev-parse", "--verify", "HEAD^{commit}") != revision:
            raise ValueError("expected revision must be the full current Git commit")
        dirty = git("status", "--porcelain=v1", "--untracked-files=normal", "--ignore-submodules=none",
                    "--", "Assets", "Packages", "ProjectSettings")
        if dirty:
            raise ValueError(f"uncommitted Unity inputs: {dirty.splitlines()[:5]}")
    if origin_branch is not None:
        if revision == "HEAD":
            raise ValueError("provide a full expected revision with an origin branch")
        ref = "refs/heads/" + origin_branch
        git("check-ref-format", ref)
        try:
            tip = git("ls-remote", "--refs", "origin", ref)
        except ValueError:
            raise ValueError("could not read origin branch") from None
        if tip != revision + "\t" + ref:
            raise ValueError("origin branch does not match the expected revision")
    assets = root / "Assets"
    if (not assets.is_dir() or assets.resolve() != assets
            or not git("ls-tree", revision, "--", "Assets").startswith("040000 tree ")):
        raise ValueError("missing tracked Assets tree at Unity root")

    paths = (*PROJECT_FILES, "Reconstruction")
    entries = git("ls-tree", "-rz", revision, "--", *paths)
    tracked = set()
    for entry in entries.split("\0"):
        if not entry:
            continue
        meta, name = entry.split("\t", 1)
        path = root / name
        if (not meta.startswith(("100644 blob ", "100755 blob ")) or not path.is_file()
                or path.resolve() != path):
            raise ValueError(f"expected a local tracked file: {name}")
        tracked.add(name)
    for name in PROJECT_FILES:
        if name not in tracked or not (root / name).read_text(encoding="utf-8-sig").strip():
            raise ValueError(f"missing or empty committed file: {name}")
    changes = git("diff", "--name-only", "--no-ext-diff", revision, "--", *paths)
    if changes:
        raise ValueError(f"project materials differ from reviewed revision: {changes}")

    verify_reconstruction(root, tracked - set(PROJECT_FILES), package)


def verify_reconstruction(root, materials, package):
    has_source = False
    for name in sorted(materials):
        path = Path(name)
        if (CACHE_DIRS.intersection(part.lower() for part in path.parts[1:-1])
                or path.suffix.lower() in {".apk", ".aab", ".obb", ".dmp", ".pyc"}):
            raise ValueError(f"generated cache or dump in Reconstruction: {name}")
        if not has_source and path.name not in (".gitignore", ".gitattributes", ".gitkeep", ".DS_Store"):
            with (root / name).open("rb") as stream:
                sample = stream.read(4096)
            has_source = bool(sample.strip()) and b"\0" not in sample and not sample.startswith(
                b"version https://git-lfs.github.com/spec/")
    if not has_source:
        raise ValueError("include tracked reconstruction sources or inventories")

    project = load(root / "Reconstruction/project.json")
    if type(project.get("schema")) is not int or project["schema"] != 1:
        raise ValueError("expected Reconstruction/project.json schema 1")
    for field in ("slug", "game_id"):
        required(project, field)
    packages = project.get("android", {}).get("packages")
    if (not isinstance(packages, list) or not all(isinstance(p, str) and PACKAGE.fullmatch(p) for p in packages)
            or len(set(packages)) != len(packages) or package not in packages):
        raise ValueError("android.packages must list unique exact IDs including the tested package")


def installed(adb, serial, package, digest):
    """Read only. Keep shell arguments limited to validated names and paths."""
    def shell(*args):
        return apk["run"]([adb, "-s", serial, "shell", *args])[1].strip()

    match = re.fullmatch(r"package:(/[A-Za-z0-9._~+=/-]+\.apk)", shell("pm", "path", package))
    if not match:
        raise ValueError("expected one installed standalone APK")
    path = match[1]
    if shell("sha256sum", path).split() != [digest, path]:
        raise ValueError("installed APK hash mismatch or unreadable")
    if not re.fullmatch(r"[1-9]\d*(?:\s+[1-9]\d*)*", shell("pidof", package)):
        raise ValueError("app process not running")

    # A running game behind Android's System UI or an ANR dialog is not a
    # playable foreground build. Do not copy the device's window list into logs.
    focus = re.findall(r"(?m)^[ \t]*mCurrentFocus\s*=\s*([^\r\n]+)", shell("dumpsys", "window"))
    activity = r"Window\{[a-fA-F0-9]+\s+(?:u[0-9]+\s+)?" + re.escape(package) + r"/[A-Za-z0-9_$.]+\}"
    if len(focus) != 1 or not re.fullmatch(activity, focus[0].strip()):
        raise ValueError("game window is not the confirmed foreground activity")


def check_results(expected, results, base, revision, digest):
    rows = ui["unique_map"](results, ["id"])
    unexpected = [name for name, in rows if name not in expected]
    if unexpected:
        raise ValueError(f"unplanned results {unexpected}")
    for name in sorted(expected):
        row = rows.get((name,))
        if not row:
            yield f"{name}: missing"
        elif row.get("revision") != revision or row.get("apk_sha256") != digest:
            yield f"{name}: stale revision or APK"
        elif row.get("status") != "pass":
            yield f"{name}: {row.get('status', 'unreviewed')} {row.get('note', '')}"
        else:
            try:
                issue = ui["review_note_issue"](required(row, "note"))
                if issue:
                    yield f"{name}: {issue}"
                path = base / required(row, "evidence")
                if not path.is_file() or not path.stat().st_size:
                    yield f"{name}: missing or empty evidence"
            except (OSError, ValueError) as exc:
                yield f"{name}: {exc}"



def verify_playmode(base, run, revision, expected=None):
    """Unity Test Runner can exit successfully after discovering zero tests."""
    tests = run.get("playmode")
    if not isinstance(tests, dict) or tests.get("revision") != revision:
        raise ValueError("missing or stale Play Mode results")
    path = base / required(tests, "xml")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != required(tests, "sha256"):
        raise ValueError("Play Mode XML hash mismatch")
    return len(playmode["passed"](data, expected))


def verify_ui_scope(plan, review):
    """The final gate must cover the same complete matrix as the pre-build editor gate."""
    profiles = review["profiles"]
    ui["verify_pairs"](profiles)
    if {name for name in profiles if name.startswith("android-")} != set(plan["android_profiles"]):
        raise ValueError("Android profile inventory differs from the frozen UI scope")
    states = ui["unique_map"](review["states"], ["id"])
    for (name,), state in states.items():
        if plan.get("require_interactions"):
            ui["check_input_policy"](name, state, states, True)
            if "interaction" in state:
                for profile in profiles:
                    ui["interaction_contract"](state["interaction"], name, profile)
        targets = state.get("profiles", list(profiles))
        if not isinstance(targets, list) or len(targets) != len(profiles) or set(targets) != profiles.keys():
            raise ValueError(f"{name}: require every GameView and Android profile")
    if f"{ui['plan_key'](review)}:{len(states) * len(profiles)}" != plan["ui"]:
        raise ValueError("UI plan changed")


def verify_motion_scope(scope, plan):
    if motion["freeze"](plan) != scope["key"]:
        raise ValueError("motion plan changed")
    routes = {name: route["kind"] for name, route in plan.get("reward_routes", {}).items()}
    expected = scope["reward_routes"]
    if routes != expected:
        missing = sorted(expected.keys() - routes.keys())
        extra = sorted(routes.keys() - expected.keys())
        changed = sorted(name for name in routes.keys() & expected.keys() if routes[name] != expected[name])
        raise ValueError(f"motion reward routes differ from the approved scope: missing={missing}, "
                         f"extra={extra}, changed kinds={changed}")
    if not routes and any("chest_route" in event for event in plan["events"]):
        raise ValueError("declare all chest claims in the approved reward routes")


def motion_evidence(scope, run, base, digest):
    entry = run.get("motion")
    if not isinstance(entry, dict) or set(entry) != {"plan", "report"}:
        raise ValueError("missing motion evidence for the frozen scope")
    plan = motion["read"](base / required(entry, "plan"))
    verify_motion_scope(scope, plan)
    report_path = base / required(entry, "report")
    report = motion["read"](report_path)
    if report.get("target") != "android" or report.get("apk_sha256") != digest:
        raise ValueError("require motion evidence for the tested Android APK")
    return plan, report, report_path.parent


def verify_size_receipt(receipt, actual_bytes, budget):
    target, ceiling = apk["SIZE_BUDGETS"][budget]
    required = actual_bytes > target
    if (receipt.get("bytes") != actual_bytes or receipt.get("size_budget_bytes") != target
            or receipt.get("exception_max_bytes") != ceiling
            or receipt.get("size_exception_required") is not required):
        raise ValueError("missing or mismatched APK size budget receipt")
    if actual_bytes > ceiling:
        raise ValueError("APK exceeds the absolute size limit")
    reason = receipt.get("size_exception")
    if required and (not isinstance(reason, str) or not reason.strip()):
        raise ValueError("missing APK size exception reason")


def verify(args, plan, key, expected):
    base = args.run.resolve().parent
    run = load(args.run)
    revision = apk["run"](["git", "-C", args.repo, "rev-parse", "--verify", "HEAD^{commit}"])[1].strip()
    if not re.fullmatch("[0-9a-f]{40}", revision) or revision != run["revision"]:
        raise ValueError("expected full Git HEAD in revision")
    verify_project(args.repo, revision, plan["package"])
    verify_playmode(base, run, revision, plan.get("playmode_cases"))
    package_info = apk["archive"](args.apk)
    digest = package_info["sha256"]
    if run["apk_sha256"] != digest:
        raise ValueError("APK SHA-256 mismatch")
    receipt = load(base / required(run, "apk_check"))
    if (receipt.get("pass") is not True or receipt.get("sha256") != digest
            or receipt.get("package") != plan["package"] or receipt.get("signing") not in ("signed", "release")):
        raise ValueError("missing, unsigned or mismatched apk-check receipt")
    if budget := plan.get("size_budget") or args.size_budget:
        verify_size_receipt(receipt, package_info["bytes"], budget)
    motion_files = motion_evidence(plan["motion"], run, base, digest) if "motion" in plan else None

    path = base / required(run, "review")
    review = load(path)
    if review["revision"] != revision:
        raise ValueError("stale UI revision")
    verify_ui_scope(plan, review)
    guards = None
    pinned = plan.get("overlay_sha256")
    if pinned and args.overlay_sha256 is not None and pinned != args.overlay_sha256:
        raise ValueError("supplemental overlay guard hash differs from frozen plan")
    expected_hash = pinned or args.overlay_sha256
    if args.overlay_guards is not None or expected_hash is not None:
        if not args.overlay_guards or not expected_hash:
            raise ValueError("provide --overlay-guards together with a pinned overlay hash")
        data = args.overlay_guards.read_bytes()
        if hashlib.sha256(data).hexdigest() != expected_hash:
            raise ValueError("supplemental overlay guard hash mismatch")
        guards = json.loads(data.decode("utf-8-sig"), object_pairs_hook=ui["distinct_keys"])
        if not isinstance(guards, dict) or not guards:
            raise ValueError("empty supplemental overlay guards")
    cutouts = set(plan.get("cutout_profiles", ())) | set(args.cutout_profile)
    rows = ui["audit"](review, path.resolve().parent, redesign=True, overlay_guards=guards,
                       sweep_overlays=True, cutout_profiles=cutouts,
                       require_interactions=plan.get("require_interactions", False))
    issues = list(check_results(expected, run["results"], base, revision, digest))
    if not issues:
        prevention["validate_evidence"](plan, run, base, revision)
    extra = ui["audit_cutout"](review, args.cutout_review, args.cutout_key, guards, digest)
    for row in extra:
        if row["issues"]:
            issues.append(f"{row['state']} {row['profile']}: " + " | ".join(row["issues"]))
    devices = set(plan["android_profiles"])
    if devices - {row["profile"] for row in rows}:
        raise ValueError("unused Android profile")
    targets = {row["state"]: set() for row in rows}
    for capture in review.get("captures", []):
        target = "android" if capture["profile"] in devices else "gameview"
        if capture.get("target") != target or capture.get("apk_sha256") != digest:
            issues.append(f"{capture['state']} {capture['profile']}: wrong target or stale APK")
        else:
            targets[capture["state"]].add(target)
    for state, seen in targets.items():
        if seen != {"android", "gameview"}:
            issues.append(f"{state}: require GameView and installed Android captures")
    for row in rows:
        if row["issues"]:
            issues.append(f"{row['state']} {row['profile']}: " + " | ".join(row["issues"]))
    if motion_files is not None and not issues:
        event_plan, event_report, event_base = motion_files
        motion_issues = motion["audit"](event_plan, event_report, plan["motion"]["key"], revision, event_base,
                                        require_claim_traces=True)
        issues.extend(f"motion {name}: {issue}" for name, issue in motion_issues.items())
    if not issues or motion_files is None:
        try:
            installed(args.adb, args.serial, plan["package"], digest)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            issues.append(f"android-install: {exc}")
    if issues:
        for issue in issues:
            print(issue)
        return 1
    print(f"Final-Review: rev={revision} apk={digest} plan={key} ui={plan['ui']} "
          f"passed={len(expected) + len(rows) + 1} failed=0")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--freeze", action="store_true", help="print the plan key only, without checking QA")
    mode.add_argument("--plan-key", help="previously frozen final plan SHA-256")
    parser.add_argument("--run", type=Path, help="QA result manifest")
    parser.add_argument("--repo", type=Path, help="Unity/Git root, also enables a project preflight with --freeze")
    parser.add_argument("--expect-revision", help="full queued Git commit for read-only preflight with --freeze --repo")
    parser.add_argument("--origin-branch", help="compare this branch on origin to --expect-revision")
    parser.add_argument("--apk", type=Path, help="exact tested signed APK")
    parser.add_argument("--size-budget", choices=apk["SIZE_BUDGETS"],
                        help="require the signed APK size receipt on a previously frozen plan")
    parser.add_argument("--serial", help="authorized running Android target")
    parser.add_argument("--adb", default="adb")
    ui["add_cutout_options"](parser)
    parser.add_argument("--cutout-profile", action="append", default=[],
                        help="additional cutout profile to verify across all states")
    parser.add_argument("--require-prevention", action="store_true",
                        help="require a frozen regression mapping and strict UI evidence on known returns")
    parser.add_argument("--ui-plan", type=Path, help="cross-check the paired UI scope during --freeze")
    parser.add_argument("--motion-plan", type=Path, help="cross-check the approved motion and rewards during --freeze")
    parser.add_argument("--require-motion", action="store_true", help="require a frozen motion scope and APK evidence")
    parser.add_argument("--overlay-guards", type=Path, help="supplemental guards used during GameView QA")
    parser.add_argument("--overlay-sha256", help="guard SHA-256 recorded before QA")
    args = parser.parse_args(argv)
    try:
        plan = load(args.plan)
        key, expected = freeze(plan)
        if args.require_prevention and not (plan.get("prevention") and plan.get("require_interactions")):
            raise ValueError("freeze prevention and require_interactions on returned work")
        if args.require_motion and "motion" not in plan:
            raise ValueError("this delivery requires a frozen motion scope")
        if args.freeze and plan.get("require_interactions") and not args.ui_plan:
            raise ValueError("provide --ui-plan to preflight the interaction scope")
        if args.size_budget and plan.get("size_budget") not in (None, args.size_budget):
            raise ValueError("size budget differs from frozen plan")
        if args.expect_revision is not None or args.origin_branch is not None:
            if not args.freeze or not args.repo or not re.fullmatch("[0-9a-f]{40}", args.expect_revision or ""):
                raise ValueError("use --freeze --repo and a full --expect-revision for source preflight")
        if args.freeze:
            if args.size_budget:
                raise ValueError("pin size_budget inside the plan before freezing")
            if args.cutout_profile or args.cutout_review or args.cutout_key is not None:
                raise ValueError("pin cutout_profiles in the plan or use --cutout-profile during verification")
            if args.overlay_guards is not None or args.overlay_sha256 is not None:
                raise ValueError("supplemental overlays require a verification run")
            if args.ui_plan:
                verify_ui_scope(plan, load(args.ui_plan))
            if "motion" in plan:
                if not args.motion_plan:
                    raise ValueError("provide --motion-plan to preflight the reward and movement scope")
                verify_motion_scope(plan["motion"], motion["read"](args.motion_plan))
            elif args.motion_plan:
                raise ValueError("pin the motion scope inside the final plan before freezing")
            if args.repo:
                verify_project(args.repo, args.expect_revision or "HEAD", plan["package"],
                               origin_branch=args.origin_branch)
                if args.expect_revision:
                    print(f"Source preflight: rev={args.expect_revision} origin={args.origin_branch or 'unchecked'}")
            print(f"Final plan: plan={key} checks={len(expected)} levels={len(plan['levels'])} ui={plan['ui']}")
            return 0
        if args.ui_plan:
            raise ValueError("--ui-plan is only for --freeze, verification uses the run's review")
        if args.motion_plan:
            raise ValueError("--motion-plan is only for --freeze, verification uses the run's motion evidence")
        if key != args.plan_key:
            raise ValueError("final plan changed")
        if not all((args.run, args.repo, args.apk, args.serial)):
            parser.error("verification needs --run, --repo, --apk and --serial")
        return verify(args, plan, key, expected)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RuntimeError,
            zipfile.BadZipFile, zlib.error, subprocess.TimeoutExpired) as exc:
        print(f"Invalid final review: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    sys.exit(main())
