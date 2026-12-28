"""Check one live GameView capture before a costly matrix. Never emits a QA receipt."""
import argparse
import json
from pathlib import Path
import re
import runpy
import sys

from PIL import Image


ui = runpy.run_path(str(Path(__file__).with_name("ui-review.py")))


def probe(plan, frame, profile, state, revision, plan_key, cutout):
    if not re.fullmatch("[0-9a-f]{40}", revision) or plan.get("revision") != revision:
        raise ValueError("use the current full Git revision in the plan")
    if not plan.get("states") or not plan.get("profiles") or ui["plan_key"](plan) != plan_key:
        raise ValueError("empty or changed plan")
    states = ui["unique_map"](plan["states"], ["id"])
    if (state,) not in states:
        raise ValueError("unplanned state")
    if (not profile.startswith("gameview-") or profile not in plan["profiles"]
            or profile not in states[(state,)].get("profiles", plan["profiles"])):
        raise ValueError("unplanned GameView profile")
    viewport = plan["profiles"][profile]
    case = dict(state=state, profile=profile, revision=revision, image=frame.name,
                measurements=frame.with_suffix(".json").name)
    # A failed Unity assertion may write measurements before the image exists.
    # Report that cause first, but still require a matching image for success.
    area = ui["measured_viewport"](case, viewport, frame.parent, cutout=cutout)
    size, _ = ui["inspect"](frame)
    if size != viewport["size"]:
        raise ValueError(f"captured {size}, expected {viewport['size']}")
    return area


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("frame", type=Path, help="first fresh image with same-stem JSON geometry")
    for option in ("profile", "state", "revision", "plan-key"):
        parser.add_argument("--" + option, required=True)
    parser.add_argument("--cutout", action="store_true", help="require a real platform inset")
    args = vars(parser.parse_args())
    try:
        plan = json.loads(args.pop("plan").read_text(encoding="utf-8-sig"), object_pairs_hook=ui["distinct_keys"])
        area = probe(plan, **args)
        print(f"Viewport only: {args['profile']} {args['state']} safe={area}. Full review still required.")
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, Image.DecompressionBombError) as exc:
        print(f"Invalid viewport evidence: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
