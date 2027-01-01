"""Inspect selected Unity config values and their literal readers at a committed revision."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import runpy
import subprocess
import sys


read_git = runpy.run_path(str(Path(__file__).with_name("unity-source.py")))["read_git"]


def repository_path(value):
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or ":" in value or path == PurePosixPath("."):
        raise ValueError("use a path relative to the Unity Git root")
    return path.as_posix()


def asset_config(text, field):
    try:
        import yaml
    except ImportError as error:
        raise ValueError("Unity asset audit needs the optional PyYAML reader") from error
    # Keep ordinary YAML parsing and strip Unity's object tags, which are not YAML data values.
    lines = ("---" if line.startswith("--- !u!") else line for line in text.splitlines()
             if not line.startswith(("%YAML", "%TAG")))
    matches = []
    try:
        for doc in yaml.safe_load_all("\n".join(lines)):
            body = doc.get("MonoBehaviour") if isinstance(doc, dict) else None
            if isinstance(body, dict) and field in body:
                matches.append(body[field])
    except yaml.YAMLError:
        raise ValueError("could not parse the Unity config asset") from None
    if len(matches) != 1 or not isinstance(matches[0], str):
        raise ValueError(f"expected one MonoBehaviour.{field} JSON string")
    result = json.loads(matches[0])
    if not isinstance(result, dict):
        raise ValueError("the embedded config must be a JSON object")
    return result


def value_shape(value):
    result = {"stored_as": type(value).__name__}
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            pass
    result["parsed_as"] = type(value).__name__
    if isinstance(value, list):
        result["items"] = len(value)
        if value and all(type(item) is int for item in value):
            result.update(first=value[0], last=value[-1])
    elif isinstance(value, dict):
        result["fields"] = len(value)
        result["collection_sizes"] = {name: len(item) for name, item in value.items()
                                      if isinstance(item, (list, dict))}
    elif type(value) in (bool, int):
        result["value"] = value
    return result


def literal_references(repo, revision, key, roots):
    command = ["git", "-C", repo, "--literal-pathspecs", "grep", "-l", "-z", "-I", "-F", "-e",
               json.dumps(key), revision, "--", *roots]
    result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace", timeout=45)
    if result.returncode not in (0, 1) or result.stderr.strip():
        raise ValueError("could not search committed C# sources for config references")
    prefix = revision + ":"
    return [path.removeprefix(prefix) for path in result.stdout.split("\0") if path.endswith(".cs")]


def audit(repo, revision, asset, keys, roots, field="defaultConfig"):
    repo = repo.resolve(strict=True)
    if (not re.fullmatch(r"[a-f0-9]{40}", revision)
            or read_git(repo, "cat-file", "-t", revision) != "commit"):
        raise ValueError("provide the exact committed source revision")
    if Path(read_git(repo, "rev-parse", "--show-toplevel")).resolve() != repo:
        raise ValueError("open the Git top level of the Unity project")
    if any(not re.fullmatch(r"[A-Za-z0-9_.-]+", key) for key in keys) or len(set(keys)) != len(keys):
        raise ValueError("provide distinct config keys")
    asset = repository_path(asset)
    paths = [repository_path(root) for root in roots]
    locator = revision + ":" + asset
    config = asset_config(read_git(repo, "show", locator), field)
    evidence = {}
    for key in keys:
        evidence[key] = dict(present=key in config, literal_references=literal_references(repo, revision, key, paths))
        if key in config:
            evidence[key]["shape"] = value_shape(config[key])
    return dict(revision=revision, asset=asset, blob=read_git(repo, "rev-parse", locator),
                source_roots=paths, keys=evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--asset", required=True, help="tracked Unity asset containing a JSON config string")
    parser.add_argument("--field", default="defaultConfig")
    parser.add_argument("--source-root", action="append", required=True)
    parser.add_argument("keys", nargs="+")
    args = parser.parse_args()
    try:
        report = audit(args.repo, args.revision, args.asset, args.keys, args.source_root, args.field)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, subprocess.TimeoutExpired) as error:
        print(f"Cannot audit config: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
