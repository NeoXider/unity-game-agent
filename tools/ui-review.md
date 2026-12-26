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

## Redesign runs

Freeze the plan with the designer. Use `python tools/ui-review.py review.json --redesign` even
before capture to record the UI plan key. Missing frames keep the first run incomplete. Keep
the same profiles and states, including their order, across repairs. For subsequent runs add
`--plan-key <64 hex digits>`. A changed plan requires explicit scope review.

- Each planned state adds `"art": {"background": [1080, 1920], "logo": [400, 200]}` with actual
  source pixel dimensions. Reserve the key `background` for full-screen compositions. Use `{}` only where there is no proportional artwork. Give each
  aspect-specific source variant its own state with the applicable profiles.
- Each capture adds the observed `"locale": "en"` and `"rendered": {"background": [1200, 2133],
  "logo": [320, 160]}`. Measure the complete rendered artwork in screen pixels **before**
  masks and crop. When UVs select a subregion, divide the visible size by the sampled UV
  fractions to recover the full quad. The check rejects more than 1% axis scale mismatch.
  Verify focal crop and visual balance on the actual frame.
- List non-overlapping visible regions in each state, for example
  `"controls": ["hint-count", "daily-toast"]`. Use `[]` for a frame with no controls.
  Record observed screen pixels after layout in each capture as
  `"bounds": {"hint-count": [20, 80, 170, 140], "daily-toast": [20, 180, 680, 260]}`.
  Coordinates are left, bottom, right, top from the bottom-left. Set the profile's `safeArea`
  to the actual usable rectangle using the same convention. Default is the full viewport.
  Measure the visible glyph or content, accounting for masks. Exclude intentional nesting such
  as a child label inside its own button. Missing bounds, overlaps and unsafe placement fail.
- For full-screen backgrounds record the actual quad before clipping as `"background_bounds":
  [240, 0, 960, 1600]` in screen pixels from bottom left. Match its size to `rendered.background`.
  Measure the drawn image, including any inner padding caused by Preserve Aspect. A foreground
  that fits inside the screen needs continuous art behind it. For example, on a 1200×1600 tablet
  add `"underlay":{"source":[1086,1448],"bounds":[0,0,1200,1600]}` for a real full-screen
  background layer. Verify the seams, colors, lettering and crops on the finished frame.
- Record independent inspection per capture in `"checks": {"alignment":"pass","text":"pass",
  "safe_area":"pass","overlays":"pass","style":"pass"}`. Mark a problem `fail`, record its ID
  and observation in `note`, and repeat the state on the repaired revision. Include interaction
  routes and traces as described above. Reviewers verify coverage against the approved inventory.
- LogicAtlas uses the printed `ui=<plan key>:<case count>` in the submission reason. The reviewer
  attaches the sheet and evidence, then copies the final successful `UI-Review:` line into the
  Markdown audit. A missing line, revision mismatch or reduced coverage blocks a pass.

Exit 0 means the **declared evidence** is complete. Exit 1 flags missing, stale, unreadable,
blank, duplicate, incorrectly sized, mismatched or unreviewed evidence. The tool flags
pixel-identical copies of any reference, even if re-encoded or renamed. Investigate such a match
against the original runtime capture and trace before claiming an exact match. Exit 2 means invalid
input or a write failure. Never reuse an earlier report after an error. The tool does not infer
language, route correctness, build provenance, safe areas or visual quality from pixels. Check
the actual trace and original captures. For matching approved layouts, also run
[design-diff.py](design-diff.py) with explicitly measured regions. See [the design pass](ui-redesign.md).
