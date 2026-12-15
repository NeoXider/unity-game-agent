# Review a planned set of UI states

[ui-review.py](ui-review.py) takes a JSON plan with a separate capture log. It writes a local,
zoomable HTML contact sheet with links to the original frames and traces. It uses Python 3.9+
and Pillow and leaves the input files intact. Keep the report and raw evidence in the project's
local QA directory. Use paths relative to the manifest. Choose a new output name per revision.

```bash
python tools/ui-review.py review.json --out review.html
```

Draft the required profiles and states before running the game. Keep them intact if a route
fails. A profile identifies one actual viewport, language and, when needed, safe-area configuration.
Every state needs a capture for each profile unless scoped by its own `profiles` list.
Use stable unique IDs for different opening paths, return paths and animation phases.

```json
{
  "revision": "play-run-42",
  "profiles": {
    "phone-en": {"size": [1080, 1920], "locale": "en"},
    "tablet-ru": {"size": [1536, 2048], "locale": "ru"}
  },
  "states": [
    {"id": "home"},
    {"id": "shop-via-header", "action": "Tap top basket", "destination": "shop", "test": "UITests.OpenShop"},
    {"id": "pause-muted", "profiles": ["phone-en"], "reference": "refs/paused.png"}
  ],
  "captures": [
    {"state": "shop-via-header", "profile": "phone-en", "revision": "play-run-42",
     "image": "phone/shop.png", "observed": "shop", "trace": "tests/shop.xml",
     "review": "pass", "note": "Header basket landed on Shop. Price and badge fit."}
  ]
}
```

This example is intentionally incomplete. Add captures from the running game. Set the revision
from the actual build or run. Use `review: "pass"` only after inspection. For a defect or blocked
route record a note and a non-pass status. A reference is optional. For an interactive state
include both `action` and `destination`, record the actual `observed` ID and link its trace.
For a Unity Test Runner trace, declare `test` on the planned state using the exact NUnit
`fullname`. This requires one matching passed case in the trace. Omit `test` for other
drivers and check their trace manually. Two paths can legitimately produce identical images. Explain that on the later capture with
`duplicate_reason` and supply independent action evidence.

Exit 0 means the **declared evidence** is complete. Exit 1 flags missing, stale, unreadable,
blank, duplicate, incorrectly sized, mismatched or unreviewed evidence. The tool flags
pixel-identical copies of any reference, even if re-encoded or renamed. Investigate such a match
against the original runtime capture and trace before claiming an exact match. Exit 2 means invalid
input or a write failure. Never reuse an earlier report after an error. The tool does not infer
language, route correctness, build provenance, safe areas or visual quality from pixels. Check
the actual trace and original captures. For matching approved layouts, also run
[design-diff.py](design-diff.py) with explicitly measured regions. See [the design pass](ui-redesign.md).
