"""Read-only checks for a committed Unity source under review."""
from pathlib import Path
import re
import subprocess


def read_git(root, *args):
    try:
        result = subprocess.run(["git", "-C", root, *args], capture_output=True,
                                encoding="utf-8", errors="replace", timeout=120)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"git {args[0]} did not complete") from error
    if result.returncode:
        raise ValueError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.rstrip("\r\n")


def verify_source(repo, revision):
    root = Path(repo).resolve(strict=True)
    if Path(read_git(root, "rev-parse", "--show-toplevel")).resolve() != root:
        raise ValueError("--repo must be both the Unity root and Git top level")
    if revision is not None:
        if (not re.fullmatch("[0-9a-f]{40}", revision)
                or read_git(root, "rev-parse", "--verify", "HEAD^{commit}") != revision):
            raise ValueError("expected revision must be the full current Git commit")
        dirty = read_git(root, "status", "--porcelain=v1", "--untracked-files=normal",
                         "--ignore-submodules=none", "--", "Assets", "Packages", "ProjectSettings")
        if dirty:
            raise ValueError(f"uncommitted Unity inputs: {dirty.splitlines()[:5]}")
    return root
