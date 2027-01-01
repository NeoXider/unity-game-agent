"""Verify a Unity source handoff using Git tree metadata without a checkout."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tempfile


read_git = runpy.run_path(str(Path(__file__).with_name("unity-source.py")))["read_git"]
RUNTIME = ("Assets", "Packages", "ProjectSettings")
DIRECTORIES = (*RUNTIME, "GDD", "TZ", "Reconstruction")
FILES = ("Packages/manifest.json", "ProjectSettings/ProjectVersion.txt", "GDD/GDD.md", "TZ/MVP.md",
         "Reconstruction/README.md", "Reconstruction/project.json")


def tree_entries(repo, revision, paths):
    rows = read_git(repo, "ls-tree", "--full-tree", "-z", revision, "--", *paths)
    entries = {}
    for row in filter(None, rows.split("\0")):
        metadata, name = row.split("\t", 1)
        mode, kind, oid = metadata.split()
        entries[name] = (mode, kind, oid)
    return entries


def local_snapshot(repo, revision):
    if read_git(repo, "cat-file", "-t", revision) != "commit":
        raise ValueError("the reviewed and delivered IDs must identify commits")
    return tree_entries(repo, revision, DIRECTORIES), tree_entries(repo, revision, FILES)


def remote_snapshot(remote, branch, revision):
    ref = "refs/heads/" + branch
    with tempfile.TemporaryDirectory(prefix="unity-handoff-tree-") as folder:
        repo = Path(folder).resolve()
        read_git(repo, "init", "--bare", "-q")
        read_git(repo, "check-ref-format", ref)
        transport = ["git", "-c", "protocol.version=2", "-c", "protocol.ext.allow=never"]
        probe = subprocess.run([*transport, "ls-remote", "--refs", "--", remote, ref],
                               cwd=repo, env=dict(os.environ, GIT_TRACE_PACKET="1"), capture_output=True,
                               encoding="utf-8", errors="replace", timeout=30)
        if probe.returncode or probe.stdout.strip() != revision + "\t" + ref:
            raise ValueError("remote branch does not match the expected handoff commit")
        features = [line.split("fetch=", 1)[1].split() for line in probe.stderr.splitlines()
                    if re.search(r"<\s+fetch=", line)]
        if not any("filter" in fields for fields in features):
            raise ValueError("remote does not advertise filtered tree reads; use an authorized local repository")
        fetch = subprocess.run([*transport, "fetch", "--quiet", "--depth=1", "--filter=blob:none",
                                "--no-tags", "--", remote, ref], cwd=repo, capture_output=True,
                               encoding="utf-8", errors="replace", timeout=45)
        if fetch.returncode or "filtering not recognized" in fetch.stderr.casefold():
            raise ValueError("could not read the filtered delivery tree")
        if read_git(repo, "rev-parse", "FETCH_HEAD^{commit}") != revision:
            raise ValueError("remote branch changed while reading the handoff tree")
        return local_snapshot(repo, revision)


def snapshot(location, revision, branch=None):
    if not re.fullmatch(r"[a-f0-9]{40}", revision):
        raise ValueError("provide a full Git commit SHA for each side")
    if branch:
        return remote_snapshot(location, branch, revision)
    return local_snapshot(Path(location).resolve(strict=True), revision)


def missing(entries):
    trees, files = entries
    return ([name + "/" for name in DIRECTORIES if trees.get(name, ())[:2] != ("040000", "tree")]
            + [name for name in FILES if files.get(name, ())[:2] not in
               (("100644", "blob"), ("100755", "blob"))])


def compare(reviewed, delivery):
    missing_reviewed = missing(reviewed)
    missing_delivery = missing(delivery)
    unequal = [name for name in RUNTIME if reviewed[0].get(name) != delivery[0].get(name)]
    return dict(passed=not (missing_reviewed or missing_delivery or unequal),
                missing_reviewed=missing_reviewed, missing_delivery=missing_delivery,
                changed_runtime_trees=unequal)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for side in ("reviewed", "delivery"):
        parser.add_argument("--" + side, required=True, help="local Git repository or remote Git URL")
        parser.add_argument("--" + side + "-sha", required=True, help="expected full commit SHA")
        parser.add_argument("--" + side + "-branch", help="branch to verify when reading a remote")
    args = parser.parse_args()
    try:
        reviewed = snapshot(args.reviewed, args.reviewed_sha, args.reviewed_branch)
        delivery = snapshot(args.delivery, args.delivery_sha, args.delivery_branch)
        result = compare(reviewed, delivery)
        result.update(reviewed_sha=args.reviewed_sha, delivery_sha=args.delivery_sha)
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] else 1
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Cannot verify Git delivery: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
