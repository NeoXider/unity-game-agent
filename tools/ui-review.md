# Review a planned set of UI states

## Progress tracks and fills

Follow [progress bar acceptance](progress-review.md) for all meters, including menus, loading, daily goals and results. An in-bounds rectangle alone is insufficient.

## Which image can be shared

Label every preview as a designer render, editor capture or device capture.
Use the final frame index from the producer's verified package, pinned to its
manifest SHA-256 entry. Never choose by timestamps, folder name or resemblance.
Verify each selected input before linking or making a contact sheet. Use exactly
the returned paths. A missing or mismatched entry blocks publication.

```powershell
python -B tools/verified-preview.py checks/frames.json verified --index-sha256 $indexHash --frames home-1080x1920.jpg
if ($LASTEXITCODE) { throw "Preview differs from the checked delivery" }
```

Omit --frames to verify the entire delivery. If a partial rerender was delivered
in a separate folder, add `--corrections correct` and pin the **final combined**
index. Matching relative names in that directory take priority over the first
render. A mismatched correction fails even when the older frame matches.
Use the paths reported with `--frames` for the actual preview. Verify source hashes separately
when displaying runtime captures. A matching digest verifies identity only.

### Player-facing GameView

Keep every technical capture in the QA package. Start player captures in the
ordinary shipping state. After a test enables debug controls, restore the
ordinary session and recheck the affected screens before sharing. Preserve
the failed samples. Never crop, hide, retouch or relabel their contents.

Generate a paired index in the producer's review, alongside a new full HTML
report. The paths are relative to the original manifest directory. Put any
supplemental cutout package under that directory. Choose fresh output names
for both files. Set `exclude_paths` on the state or capture for project-specific
control names. Freeze state rules with the plan.

```powershell
python -B tools/ui-review.py $manifest --redesign --gameview-only --plan-key $uiKey --out $newHtml --player-index $newJson
if ($LASTEXITCODE) { throw "Preserve evidence and inspect the failed review" }
```

Record the printed index SHA-256 in the delivery manifest following a successful
exit. If publication failed, an output file can remain. Treat it as unverified.
The index includes every checked pair, including internal QA captures. Inspect
the entire package once before selecting images for a user report.

```powershell
$frames = Split-Path -Parent $manifest
$playerIndex = $newJson
python -B tools/verified-preview.py $playerIndex $frames --index-sha256 $indexHash --player-revision $sha --classify
if ($LASTEXITCODE -gt 1) { throw "Invalid preview evidence" }
```

The diagnostic returns 0 for an all-candidate index or 1 with a list of
technical captures to keep in QA. Code 2 rejects the inventory without a
partial selection. Inspect actual images and run the explicit selection
check below before sharing. No command here publishes files or issues a
game verdict.

Use the producer's final paired index for player previews. Map the PNG name
to an object containing `sha256` of the original PNG, `measurements_sha256`
of its adjacent JSON, `state` and `profile`. Add `frame` for synchronized
captures. Record the full Git `revision` and pixel `size` in the JSON. If
included in the index as well they must match. Synchronized JSON also
requires the observed integer `frame` and `pngSha256`. Pin the index digest
at capture or package verification. An index recreated later is diagnostic
only. For corrections supply both files together in the replacement tree.

```powershell
python -B tools/verified-preview.py $playerIndex $frames --index-sha256 $indexHash --player-revision $sha --frames frames/home-1080x1920.png
if ($LASTEXITCODE) { throw "Recheck the player capture before sharing" }
```

This mode uses Pillow and the measured GameView tree with screen-space
`ink` bounds. It checks state, node names, paths and text for internal
controls, even under overlays. Add each project's internal paths to the
index entry's `exclude_paths` list. A match blocks inclusion of that image.
Confirm the selected images visually. The tree cannot identify every badge
drawn into textures or establish release settings. Keep SHIP-01 checks,
startup tests and motion evidence separate. For designer renders keep the
existing filename-to-hash index.

### Existing GameView source packages

For a producer with a complete `source-index.json` and adjacent node and
action exports, verify the existing inventory directly. Do not rewrite or
backfill missing fields. Pin the original producer index digest. Use
`--source-index` with `--player-revision` for both diagnosis and selection.

```powershell
python -B tools/verified-preview.py $producerIndex $paired --source-index --index-sha256 $indexHash --player-revision $sha --classify
if ($LASTEXITCODE -gt 1) { throw "Incomplete or stale source inventory" }
python -B tools/verified-preview.py $producerIndex $paired --source-index --index-sha256 $indexHash --player-revision $sha --frames gameview-1080x1920-en/home.png
if ($LASTEXITCODE) { throw "Check the selected source frame" }
```

The root `revision` is the candidate SHA. Every `frames` key has the form
`gameview-<profile>/<state>` without an extension. Each entry supplies
`session`, `frame`, `probes` and the SHA-256 values `sha256`, `measurements`,
`actions` for the PNG, JSON and actions.json files. Hard links are readable
only under the same verification. Corrections require a new checked package.
Both JSON files must agree on identity and dimensions. Older JSON without
a session field still requires the source hashes and render frame. Explicit
session values must agree. Add any internal labels to `exclude_paths`.

The tool bounds the claimed probe count by rays inside enabled controls.
It cannot attest to successful input or the producer's specific layer rules.
Keep input and visibility tests in the original review. Check coverage against
the frozen plan separately. Neither command makes a QA decision.

## Button families and corner shape

Check every action with the same intended silhouette together. Group by style,
state and device scale. Do not mix circular icons, decorative frames or different
button families. Compare the rendered face, not the underlying sprite name.
Prefer equal visible heights for peers in one stack. If heights differ, scale
the corners with height to maintain the same visual curvature and avoid
collapsing the middle of a nine-slice. Keep hierarchy through width, placement
or color. Verify there is no horizontal seam across the small variants.

For a reproducible check, export one grayscale PNG per actual button from the
GameView frame, masking the visible rim and face white against black.
Exclude shadows and decorative effects. Use actual pixels and the same threshold
or material mask for each peer. Record the source frame, SHA, extraction method
and each crop. Never replace a measured outline with a mathematical shape.

```powershell
python -B tools/button-contour.py next.png home.png
if ($LASTEXITCODE) { throw "Inspect peer corners before approval" }
```

This compares seven inset bands in each corner relative to visible height.
Three or more samples outside 3.5 percent or two pixels, whichever is larger,
flag a potential mismatch. Use a manual enlarged comparison for unresolved
or low-contrast contours. Confirm normal, pressed, disabled, reward and popup
states. The tool cannot replace checking the actual art at device size.

## Per-button collisions

Before freezing a new UI plan, list each simultaneously available action in
`action_targets` on every interactive state. Use stable IDs, including individual
list entries, navigation tabs, map nodes, floating buttons and primary actions.
For a modal include only its active layer and test separately that background
actions cannot receive input. Keep existing group bounds. If the original scope
is frozen, run the extra checks as a supplemental pass, preserving the original.

Example state fields and corresponding capture fields in screen pixels follow.

```json
{"action_targets":["draw","play"],"action_gap_px":12}
```
```json
{"action_visuals":{"draw":[785,398.5,1033,563.5],"play":[161,204,919,354]},
 "action_hits":{"draw":[785,398.5,1033,563.5],"play":[161,204,919,354]}}
```

Record final visible outer bounds including borders, badges and relevant shadows.
Measure effective raycast bounds independently after layout. Both maps use
[left, bottom, right, top]. Verify safe area, mutual clearance, hit expansion and
that every face center reaches its own target. Tap near both sides of each gap and
verify the observed actions in GameView. Repeat for pressed, disabled and translated
states on each profile. Include 1200×1600 tablets and devices with cutouts. A
parent panel's bounds cannot prove that its child buttons are separated.

### Tappable labels and artwork

Use `action_parts` only for visibly separate parts that trigger the same action.
For example, measure the reward image and the word Claim independently. They
may share a hit area, but identical ink bounds fail the audit. Leave decorative
shadows, sparkles and borders out of `action_parts`. Older plans keep their
existing center and collision checks.

```json
{"action_targets":["claim"],"action_parts":{"claim":["reward","label"]}}
```

In the capture, record the visible ink of each planned part and the actual
action ID reached by the top raycast through its click handler. Tap the ink
center and near its edges in GameView. Confirm the same result from each part
on separate runs of the same state. Keep the trace and report any missed tap.

```json
{"action_visuals":{"claim":[130,262.5,350,467]},
 "action_hits":{"claim":[163,313,317,467]},
 "action_parts":{"claim":{
   "reward":{"ink":[170,325,310,452],"target":"claim"},
   "label":{"ink":[201,276,279,298],"target":"claim","hit":[190,270,290,306]}}}}
```

Each part must fit completely inside the visible control and its measured hit
area. The default is `action_hits` for that action. Include `hit` only for a
separately verified surface of the same action. In this example the label sits
below the main hit area. Without its own working surface the label fails even
though the button center works. Keep disjoint surfaces separate so the gap
doesn't count as clickable. Check every surface against the safe area and
other actions. The primary area still needs to cover the control center.
The audit checks the supplied measurements. Use the runtime trace to verify
which handler ran and that each successful claim granted the reward once.

### Gaps inside one action

For new icon and label buttons, plan the clearance inside the action as well
as between actions. Use the existing `action_parts` measurements. For example,

```json
{"action_targets":["shop"],
 "action_parts":{"shop":["medallion","caption"]},
 "action_part_gaps":{"shop":[["medallion","above","caption",0.05]]}}
```

Each rule specifies the first visible part, its position (`above` or `left`),
the second part and the minimum gap as a fraction of the action's visible
height. Measure the facing edges, including the full solid icon rim and every
line of the caption. The fraction must be positive and below 1. A negative
distance indicates overlap. Recheck the glow separately at its peak.
For prices place the icon left of the first digit or reverse the IDs for a
right-hand icon. Keep deliberate decoration out of the comparison. Record
locked and unlocked tabs, active tabs, long labels and the narrowest profile.
A shared hit area alone cannot detect contact between an icon and text.

## Tutorial pointer

Plan a capture for each visible contact and for each transition that should
hide the pointer. Include the saved or resumed route and the applicable small,
tall, cutout and tablet profiles. Measure after the layout updates and at the
contact phase. Record the visible fingertip and the base of the pointing
finger. Compare the point to the visible button, the actual hit area, and the
EventSystem handler at that point. Never use the sprite's center as the tip.
On a guide with intentional movement, check the approach and drift in the
recording, including after scrolling or swapping the target.

```json
{
  "controls": ["play"],
  "tutorial_pointer": {"target": "play", "max_angle": 30}
}
```

The matching capture records its own screen coordinates with the origin at
the bottom left.

```json
{
  "bounds": {"play": [350,180,730,270]},
  "tutorial_pointer": {
    "tip": [540,220], "base": [540,140],
    "hit": [340,174,740,277], "handler": "play"
  }
}
```

Use `"tutorial_pointer": false` in both the plan and capture when the guide
should be absent, for example after a successful tap or when a modal hides
the action. Check that the guide leaves input to the target and that a moved
target gets new coordinates. Keep the paired evidence independent of the
person who fixed the pointer.

## Plan and capture log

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

### Proving the action on the captured visit

For **new interactive GameView and Android states**, freeze `interaction` in the
planned state alongside `action` and `destination`. Include the exact input and
its expected effect before capturing. Both `--redesign --gameview-only` and
the final paired review check the same contract. Keep passive frames such as a
splash screen free of input requirements. Older plans without `interaction`
retain their original keys and checks. Their route check alone cannot establish
which click caused a result. Adding a contract requires a new plan key.

Use `--require-interactions` when freezing a new matrix and during each review.
A strict after-input result of type capture requires the destination state and
its screenshot for the same profile. A trace marker alone cannot replace it.
A measured effect can be used when the interaction has no destination screen.
Compare the original pointer coordinates with the visible target and pre-input
geometry separately. The handler name alone cannot establish that alignment.
This rejects any state that omits its input contract unless it declares an
explicit reason for passive observation, for example
`{"id":"splash","passive":"Logo fades automatically during startup","art":{},"controls":[]}`.
Keep `action`, `destination`, `interaction` and `test` off passive states.
Both declarations belong in the plan and affect its key. Leave this option
off when reproducing a previously frozen plan with the earlier schema.

```bash
python tools/ui-review.py review.json --redesign --gameview-only --require-interactions --plan-key "$uiKey"
python tools/ui-review.py review.json --redesign --require-interactions --plan-key "$uiKey"
```

```json
{
  "id": "shop-open",
  "action": "Tap the shop button",
  "destination": "shop-open",
  "interaction": {
    "group": "menu",
    "phase": "before",
    "inputs": [{"type": "click", "handler": "/Canvas/Home/Shop"}],
    "result": {"type": "capture", "state": "shop-open", "screen": "store"}
  }
}
```

Use `before` when the screenshot shows the result. The ordered inputs must end
the input sequence leading to the frame. Use `after` when the screenshot shows
the control awaiting input. Start with the first action after that frame and
record the actual outcome, for example a measured change in the game.

```json
{
  "group": "ability",
  "phase": "after",
  "inputs": [
    {"type": "click", "handler": "/Canvas/Fight/Ability"},
    {"type": "tap", "handler": "/Canvas/Fight/Board/Cell1_0", "cell": [1, 0]}
  ],
  "result": {"type": "cast", "detail": "charge=0 moves=2"}
}
```

- Record all required clicks and cells in order. A swipe adds `"to": [2, 0]`
  to the starting cell and handler. The trace detail is `1,0 -> 2,0` for that
  swipe and `1,0 ->` for a tap. Each pointer input immediately follows a
  same-frame `ray` such as `/Canvas/Home/Shop @(50, 80) top=/Canvas/Home/Shop`.
  The click detail must equal the exact handler path. If the hit is a child
  graphic, include the resolved `handler` on the ray or input event. When paths
  vary, set the planned `handler` to an object mapping every profile ID to
  its exact path. Include both platforms and any supplemental cutout profiles.
- For a required navigation step between taps, specify `{"type":"back","detail":"…"}`
  with the exact recorded detail. At least one measured pointer input is required.
  An unplanned input cannot intervene before the effect. The result must be the
  named completed capture or an exact runtime event after the final action.
  In the `after` phase a capture result names the next captured state. A fixture
  reset, another capture or a repeated route invalidates a link across that boundary.
- When this next state is in the plan, include its screenshot, geometry and
  trace for the same profile, even for a passive result. The source route's
  `capture-begin` and `capture` must match both markers of that state's own
  capture, including session, group, frame, sequence numbers and any timestamps.
  Keep the actual order of events. A `case-failure`, `level-failed`, `route-failure`,
  `console-error` or `failed` event prevents a pass even when the expected screen opens.
- Save `name.png`, `name.json` geometry and `name.trace.json` under the same stem.
  Include `frame`, `session`, `profile`, `measurements` and `trace` in the capture.
  Export the same session and profile in geometry and trace. Geometry
  `actionGroup` must match the planned group. Its `seq` identifies the
  `capture-begin` event with the exact state ID, immediately followed in the same
  frame by `capture` with detail `shop-open root=store active=True predicate=True`
  for the first example. Keep the route between one `route-begin` and one
  `route-end`, with increasing integer `seq` and nondecreasing `frame`.
  For historical exports carrying profile only in geometry or session only in
  the trace, geometry `utc` must fall between the two markers' UTC timestamps
  in ISO 8601 format ending in `Z`. The capture must still identify the session.
- Use an event export for these states. Keep NUnit XML checks in their existing
  test states. A screenshot, a standalone XML test or an unrelated valid
  interaction elsewhere on a route cannot satisfy the contract.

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

For LogicAtlas developer handoff add `--atlas-ready` with the capacity evidence below and validate the actual
`gameview-review.json` before uploading. The review endpoint accepts at most 4 MiB even when
the attachment uploader permits more. Remove whitespace first. If necessary use a common
hierarchy prefix and elide identical derived fields only if the original values can be
reconstructed and compared with the source. Never discard observations, paths or measurement
precision. Keep the uncompressed original and rerun the checks on the delivery file.

For a completed export with repeated absolute icon paths use
`python tools/pack-review.py review.json gameview-review.json` in the evidence directory
with the correct tools path. Use a fresh output name beside the input. This removes whitespace
and stores a shared icon prefix once in `pathPrefix` when smaller. It preserves all captures,
numbers and the scope key. The validator restores full icon paths before geometry checks.
Bare control IDs and explicit icon roles such as `icon` remain unchanged. A collision with
a shortened path prevents prefix packing. Check both kinds of key in the round trip.
Use `--expand` with a different output filename to inspect the round trip. If it still exceeds
4 MiB the packer fails without writing an output. Packing does not certify the review or reserve
attachment slots. Rerun the same checks on the actual delivery file with `--atlas-ready`.

For a full card, check whether managed reports and separate attached Markdown files
both refer to old screenshots. Never assume that replacing one updates the other.
Use `python tools/evidence-preflight.py selection.json --root evidence --out preview.json`
on local copies. The input object contains `images` and `reports` lists. Each row has
a local relative `path`, original filename in `name`, and the verified source `sha256`.
Each image also needs `index`, `url`, `cover: false`, and `refs` listing all referring
report IDs. Each report needs a unique `id`. Prefer the live document revision and
downloaded file digests over hashes computed from unverified local copies.

Before proposing any move, include `--card card.json --task-id <card UUID>` with the fresh
task_work_get response. Supply one complete page or a JSON array of all original
pages in order. Follow `next_offset` until null, keeping the same card, counts and
revision. Never treat a first page as a complete inventory or change the counters
to match a partial set. Preserve the index, URL and SHA-256 for attached reports
as well as images.
A managed document without those fields needs its own revision check. The tool rejects
moved, replaced, ambiguous or protected rows and records the observed board revision.
Refresh the snapshot after any change. Never apply an index from an earlier revision.

The preview checks the inventory and decodes each screenshot before simulating Markdown
link replacements. On a decode failure preserve the original evidence and locate a complete
copy from the same capture. Verify it against the live source before preparing another preview.
It cannot discover unlisted references, grant approval, modify the server or free slots.
Before any approved transfer check the board, comments and other documents for links.
Keep the originals until uploaded bytes and both copies of every report are verified,
including any attached file that must be archived or replaced. Recheck live IDs and
the revision before changes. A question awaiting an owner decision stays pending.

After an authorized transfer, download the resulting images and every changed
report into separate files under the evidence root. Before removing any original,
run the same preview with a fresh `--card`, `--task-id` and `--copies downloads.json`.
Use the following structure with all exact expected image URLs and report IDs:

```json
{"images":{"/api/doc-images/<digest>.jpg":"downloads/photo.jpg"},
 "reports":{"document":"downloads/note.md","stored":"downloads/attachment.md"}}
```

Preserve downloaded bytes, including line endings. Local comparison checks all
expected IDs, hashes and separate paths. Confirm the download origin and revision
independently. A missing, stale or edited report blocks retirement. If a redundant
attached report is retired together with its images, verify the retained replacement
and its content against each report separately. Recheck all live references.
The preview remains read-only and cannot confer removal permission.

### Plan room for the next handoff

Check space before a long recording, before optional uploads and after delivery.
For the early estimate request `task_work_get` with `view=items` and `limit=1`.
Save its JSON response privately, including `ok`, `id`, `rev`, the counters,
the page rows and `next_offset`. Set `$pending` to the actual number of remaining
developer uploads. Count an APK if planned. The two places for the independent
reviewer's XML and report are added separately.

```powershell
python -B tools/evidence-preflight.py --capacity-only $pending --advisory --card page.json --task-id $taskId
```

The forecast warns at 80% of the current attachment limit, including planned
uploads and QA slots. `minimum_limit` gives the setting required for this plan
when it is within the supported range. Share the warning and keep working on
the evidence while the administrator adjusts capacity or the handoff plan.

At handoff refresh `page.json` and run the same check without `--advisory`.
Exit 2 and a positive `short_by` mean the delivery does not fit the current setting.
For example, with 101 attachments against a limit of 100, 4 incoming files and
2 QA places require a limit of 107 or 7 fewer ordinary attachments. Never
use a reviewer allowance to plan developer uploads. Use approved document
storage for supplemental media, preserve required evidence, and resolve
capacity before delivery. An upload issue does not justify a second capture.

For the developer's final `ui-review.py` command include `--atlas-ready`,
`--atlas-card page.json --atlas-task-id $taskId --atlas-pending $pending`.
Use one fresh page for that check. A complete ordered inventory is still
required before transferring evidence. An estimate alone is never authority
to delete an attachment, edit a report or clear a hold.

Manual counts remain supported. Check them before uploading optional screenshots and again just before moving the task.
Read `attachment_limit` and `attachment_count` from the same fresh `task_work_get`
response. Use the total across all pages. For a card with 96 attachments and two
outstanding uploads, use `--atlas-ready --atlas-limit 100 --atlas-occupied 96 --atlas-pending 2`.
Use the project's actual limit. LogicAtlas 2.0.17 defaults to 200 and supports
1–1000. A reduction can leave older cards above the new limit. Keep the true
count including earlier audit files. Never use the extra audit slot as free
developer space. If the plan cannot fit an empty card, adjust the handoff with
the project administrator before retiring any files. Paired manual checks need
an explicit limit. Older offline scripts retain their 100-place fallback.
Count every incoming file, including the report and frozen plan if still needed. After uploading,
refresh the count and use `--atlas-pending 0`. The two independent QA slots are reserved separately.
When the card is full or both counts are absent, a valid input still produces the complete
HTML with a blocked handoff notice and all findings. The command exits 2 and withholds the
receipt. Fix the issues and refresh capacity before submission. For ordinary local review
omit all LogicAtlas flags. Reserve the two reviewer slots at developer handoff only.
The server remains authoritative if another upload occurs.
Budget space for the developer's
manifest and XML, the independent XML and audit, and the final signed APK. Use the project
report for grouped screenshots. Remove only authorized superseded files after verifying active
links and replacements. Review-locked cards must remain intact.

## First frame after switching profiles

### Fit the whole GameView

In a visible test-owned window, inspect all four edges after changing profiles.
The GameView zoom can persist while the render resolution changes. A view
376 × 669 pixels wide by high can show 1080 × 1920 at about 0.348 scale.
For 1080 × 2520 the fit is about 0.265. Keeping the earlier scale crops about
104 displayed pixels from each vertical edge of a centered image. The HUD
may look broken in the Editor even though the full output is intact.

Use the GameView Scale control or the optional Editor-only [GameViewFit.cs](GameViewFit.cs)
in the test harness. With the existing test-owned EditorWindow, wait until the
requested resolution is stable. Call `UnityGameAgent.Tests.GameViewFit.Fit(view, width, height)`,
allow a repaint, then check `FullyVisible(view, width, height)`. The helper asks
the Editor for its DPI-aware default and centers the preview. It uses internal
editor APIs. If unsupported, use the manual control and verify the full frame.
Never resize another operator's window or change the game's resolution to fit
the monitor. Restore the original profile and zoom at the end of the session.

Use the actual render capture and same-frame geometry to diagnose the game.
If the content is also clipped in the render, check the safe root, ancestor
masks, render target and animation extrema. If the editor alone is cropped,
correct the preview and retain the original render proof. The helper is an
operator aid, not a QA verdict. [Geometric tests](GameViewFitTests.cs) cover
four profiles, reversed vertical axes, stale zoom and pan.

### Let the new viewport settle

A Device Simulator rectangle can persist when the editor returns to GameView.
After a switch, check the first planned state with a fresh image and its matching
measurement JSON. Use the reviewed plan key, exact source revision and expected
profile. For example, with the approved profile and state in the variables below:

```powershell
python -B "$tools/viewport-preflight.py" review.json $firstPng --profile $profile --state $state --plan-key $uiKey --revision $sha
if ($LASTEXITCODE -ne 0) { throw "Check the live viewport before continuing" }
```

Add `--cutout` for a profile with a required inset. For a supplemental run use its
own plan and key. Record Screen.safeArea and the actual safe root as described below.
Even on an ordinary screen a reported rectangle beyond the current size indicates a
stale measurement. Preserve the failed evidence. If the editor retains the previous
geometry, reset your own view, verify the live project and lease, and capture again
in a fresh results directory. A fallback to full size cannot prove a cutout. Do not
change the plan, clamp the evidence or interrupt another operator. If the complete
suite runs in one command, probe its first available frame for the next retry.
The probe cannot substitute for any state, profile, Test Runner result or full audit.

### Numbers with icons inside a shared frame

The visible content of a reward counter is one row. Centre the icon and
digits together against the inner edge of the frame. When an optional
reward disappears, collapse its space. When it appears, measure both pairs
together. Recheck after a localised value changes, after the animation
settles, and at the widest visible moment. Preserve real counts, input and
readability. Avoid stretching a sprite or shrinking text to hide a collision.

Use a separate state for each visible combination. Freeze the ordered item
IDs, horizontal and vertical clearance as fractions of the inner width
and height, and the minimum gap between neighbours as a fraction of inner
height. Choose positive values below 0.5 from the approved design. Each
group name must identify a control. For example, an empty ticket counter
with the optional chest hidden can use this state fragment.

```json
{
  "controls": ["collected"],
  "counter_groups": {
    "collected": {"order":["ticket"], "insets":[0.06,0.10], "gap":0.18}
  }
}
```

For the matching capture, measure the frame interior before reading the content.
Use screen pixels from the same frame, with the origin at the bottom left.
Measure actual visible sprite alpha in `icon_ink` and rendered glyphs in `ink`.
Exclude transparent padding and inactive rewards. A text container or hit area
is not a glyph measurement. On masked controls also record `clip_bounds`.

```json
{
  "bounds": {"collected":[847,1256,1022,1314]},
  "counter_groups": {
    "collected": {
      "inner":[849,1258,1020,1312],
      "items":{"ticket":{"value":"0","icon_ink":[905,1273,936,1297],"ink":[947,1275,964,1294]}}
    }
  }
}
```

In this example the 54 px interior requires 9.72 px of air. A centered row
with only 5 px of separation fails. The 11 px gap passes on this frame.
If the approved design specifies an exact range, put it in `icon_value_gap_px`
on the planned counter rule. For example, `{"1200x1600": [10, 12]}` requires
10 to 12 px between each visible reward icon and its amount at that viewport.
Use the plan's actual width and height in pixels. The planned fraction still
sets the gap between reward pairs and the gaps at other resolutions.

For a pixel range, keep the original PNG and its adjacent `measurements` JSON.
Both the capture entry and the measurement must carry the same `state`,
`profile`, `revision` and render `frame`. The measurement supplies `size`,
`pngSha256` and the measured `bounds` and `counter_groups` from that frame.
Use the same counter data in the capture entry. Inspect the actual icon ink and
visible glyphs in the matching image. Check an in-range control and the failed
viewport before expanding the queue.
Keep the primary state's rule unchanged when freezing a supplemental cutout.
Only the matching viewport applies the pixel range.

For a second reward add its ID to the planned order and its icon and number
to the matching capture. Never include a placeholder for a hidden reward.
Check zero, one, digit transitions, the largest supported count and the
interrupted or completed award. Compare every affected aspect ratio and
the visible glow against neighbouring HUD elements. The geometry check
does not certify the screenshot, animation or actual balance.

## GameView before an Android build

For full Android acceptance freeze the **complete** plan above, including both targets. Use four
or more pairs named `gameview-<id>` and `android-<id>`, for example `gameview-tablet-en` and
`android-tablet-en`. Each pair must match in size and locale. Include every profile on every
state. Keep the approved short, tall, widest and tablet layouts and any further agreed profiles.
For an older asymmetric plan, preserve the original, review the expanded pairs, and freeze new UI
and final keys before proceeding. Never delete missing profiles or reuse old observations.

Use [test selection](test-selection.md) to separate repair from this final gate.
During repair drive the failing route first, then its actual consumers, including hidden
windows, variants, return paths and transient states. Inspect the frame and trace.
Keep the issue open until the affected cases pass. Do not restart the entire matrix
after a local change. For required full acceptance, finish the agreed profiles on the
stable revision. Independent QA verifies that scope on the same clean Git revision.
A targeted retest alone cannot satisfy that gate.

Set `revision` to the exact 40 lowercase hex Git commit and use `"target":"gameview"` on each
Unity capture. Keep all redesign checks, observed routes and evidence above. Record measurements
in bottom-left screen pixels after layout. Include all visible instances, even when nested within
a planned control. These observations belong to the capture, leaving existing plan keys unchanged.
For new plans, list additional required names on a state, for example
`"measure":{"tips":["help"],"icons":["sound"],"badges":["wallet-plus"],"centered_text":["play"]}`.

| Capture field | What to measure |
|---|---|
| `centered_text` | Declare each centered label by its control ID. Use the actual visible glyph bounds after font fallback, scaling and localization. For example, `"centered_text":{"play":{"ink":[130,65,250,95],"slot":[80,40,300,120]}}`. The default slot is the control. Use an inset slot for the designed caption area beside an icon. Measure that area independently of the glyphs. Every visible badge plate must clear the text, including nested counters with separate IDs. |
| `tips` | For each tip, tooltip or toast, measure the panel and actual text ink. Centre the panel horizontally in the safe area and the text within the panel. Include `daily-tip` for “New daily tasks!” and `hint-tip` for “Stuck? Use a hint!” on the Hint/Shuffle tutorial (`ftue-2`). |
| `hud` | For one aligned row record each label's visible glyph bounds, effective font size in screen pixels after auto-size and scaling, and actual baseline. A score and matches row requires `level`, `score` and `matches` even if level is nested. Include long values. |
| `badges` | Measure every count and + in every state, including `hint` and `shuffle`. Record the entire plate before clipping and the ink inside it. Use the actual button bounds in `bounds[name]` or supply `button` for a nested indicator. Check both numeric and refill states whenever available. |
| `icons` | Measure every visible icon, including `hint` and `shuffle`. Use a transparent PNG layer of the upright icon before masking with its padding intact, the corresponding full screen-space quad and the intended visual slot. The verifier projects the nonzero alpha bounds. Inspect the final composited image for occlusion. |

On scrollable maps, lists and masked panels, capture the settled state after opening and
auto-centering. Include `clip_bounds` in visible icons, badges and centered captions. Supply
the intersection of the active parent masks in screen pixels, taken from the viewport hierarchy.
Keep the child's projected quad and its unclipped ink separate. A child's rounded post-clip
rectangle can differ from its own projected edge even when the viewport clears it completely.
Transparent padding may cross the mask. Verify that locks, counts and labels
remain readable and that a clipped edge cannot activate a hidden item. Check scrolling
separately from resting positions. For a deliberate partial preview, document the intended
crop, test the fully revealed element and keep all actionable status indicators legible.

Names ending in `tip`, `tooltip`, `toast`, `badge`, `counter`, `count`, `plus`, `+` or `icon`
as a whole hyphen-separated word trigger their respective checks. Other visible components must
also be measured under stable IDs. QA checks the inventory and the measurement source against the
live screen. Use one screen pixel as rounding tolerance for alignment and font size. Require at
least one clear pixel around the plate inside the button and safe area and around its ink. Enforce
larger approved margins during visual review. Example fields for a capture on a 1080-wide screen
with a symmetric safe area follow.

```json
{
  "tips":{"hint-tip":{"panel":[180,600,900,740],"text":[290,640,790,700]}},
  "hud":{
    "level":{"font_px":36,"baseline":1740,"ink":[80,1739,280,1774]},
    "score":{"font_px":36,"baseline":1740,"ink":[440,1739,640,1774]},
    "matches":{"font_px":36,"baseline":1740,"ink":[760,1739,990,1774]}
  },
  "badges":{"hint":{"value":"+","button":[100,100,300,300],"plate":[230,110,290,170],"ink":[245,125,275,155]}},
  "icons":{"hint":{"mask":"layers/hint.png","quad":[130,130,270,270],"slot":[130,130,270,270]}}
}
```

In the evidence directory, set `$tools` to the skill's tools folder and `$uiKey` to the frozen UI
digest without its count. Run this during repairs and independently at the end of Unity QA.

```powershell
python -B "$tools/ui-review.py" review.json --redesign --gameview-only --plan-key $uiKey
if ($LASTEXITCODE -ne 0) { throw "Unity review incomplete. Do not build." }
```

The default sheet is `review.gameview.html`. The only success receipt for this stage is
`GameView-Review: rev=<commit> ui=<full digest>:<paired total> passed=<Unity rows> failed=0 skipped=0`.
The UI count includes Android. The passed count includes only GameView. Attach this exact line
with reviewer, evidence and issue ledger. Verify reviewer independence and source revision
separately. Never start a build, install or APK check before this independent pass. A source
change reopens Unity QA. After installation, run the full review **without** `--gameview-only`
and complete [final verification](final-review.md) on the installed candidate.

Exit 0 means the **declared evidence in the selected stage** is complete. Exit 1 flags missing, stale, unreadable,
blank, duplicate, incorrectly sized, mismatched or unreviewed evidence. The tool flags
pixel-identical copies of any reference, even if re-encoded or renamed. Investigate such a match
against the original runtime capture and trace before claiming an exact match. Exit 2 means invalid
input or a write failure. Never reuse an earlier report after an error. The tool does not infer
language, route correctness, build provenance, safe areas or visual quality from pixels. Check
the actual trace and original captures. For matching approved layouts, also run
[design-diff.py](design-diff.py) with explicitly measured regions. See [the design pass](ui-redesign.md).

## Moving rewards and protected text

If a reward, badge or animated counter can pass over a score or button label, declare a motion guard
in the state before freezing the plan. For example, `"motion_guards":{"shuffle":["score","next"]}`.
Use a separate key for each moving item, including simultaneous rewards. For a live capture,
`motion_traces.shuffle` contains `revision`, `first`, `last` and `frames`. Record the first and last
visible rendered frame numbers and every frame between them. Each sample has an integer `frame`,
the visible `ink` rectangle of the moving item including its count, and `protected` with that frame's
visible text rectangles keyed by the declared names. Use the same bottom-left pixel units as bounds.

An example sample is `{"frame":65,"ink":[840,880,975,1015],"protected":{"score":[237,914,839,1036],"next":[440,471,639,522]}}`.
Record actual positions after layout. Assign stable IDs before adding entries to a map.
Reject duplicate IDs at the producer. Once one entry has overwritten another the JSON parser
cannot recover it. The CLI rejects duplicate JSON keys and checks declared motion guards in
supplemental reviews too. Missing frames, unchanged geometry, a stale revision and any
positive intersection fail the check. Review the worst frame and full animation visually too.
Keep pre-existing frozen plans intact and record this check as an additional regression for those runs.

## Ordered reveals

If a reward must follow an animation, declare `"reveal_steps":["closed","opening","open","reward"]`
in the result state before freezing coverage. Use the actual stage names in playback order.
For every profile, record an uninterrupted run and add this structure to the result capture:

```json
{
  "image": "reward.png",
  "reveal": {
    "revision": "same revision as the capture",
    "subject": [432, 1040, 648, 1240],
    "frames": [
      {"stage":"closed", "frame":120, "image":"closed.png", "result_visible":false},
      {"stage":"opening", "frame":126, "image":"opening.png", "result_visible":false},
      {"stage":"open", "frame":134, "image":"open.png", "result_visible":false},
      {"stage":"reward", "frame":141, "image":"reward.png", "result_visible":true}
    ]
  }
}
```

Record frame numbers and actual result visibility after rendering. Use one tight integer rectangle
around the moving subject, in bottom-left pixels, excluding unrelated background motion.
The check rejects identical subject crops before the result, repeated frames, premature reward
visibility and out-of-order steps. Inspect the linked shots and the recording visually. Particles
or a moving background can change pixels even when a lid never opens. Check normal and doubled
claims, cancellation, duplicate taps and state after reload in Play Mode. Persist the grant safely
even if the display sequence is interrupted. Keep frozen plans unchanged and run this check in
a separate supplemental plan when required.

## Chest light and particles

Also review [lighting in the complete reward and victory UI](reward-lighting.md).
The band metric below cannot prove illumination of a receiver or caption legibility.

For reward chests declare the [opening beats](motion-parity.md#chest-opening)
in the ordered reveal check. Pin the two observation stages in the state.

```json
{"reveal_steps":["closed","anticipation","burst","trail","reward"],"chest_fx":["burst","trail"]}
```

Capture a stable, opaque GameView with the same framing throughout. Place the
subject box tightly around the full sweep of the chest and lid. Keep the visual
effects outside the silhouette in view. Capture the brightest moment while the
lid is moving and the next wave before the prize replaces the chest. Select
frames by observed cues at native playback speed. Do not label an image of the
next modal as an opening effect. Review ordinary and double claims separately.

This diagnostic looks for luminance increases in two side bands, each 65% of
the subject width. It excludes the moving body and the reward frame. The peak
must illuminate at least 2% of each normalized band by 16 luma levels after
filtering out small stars. Require four distinct highlights in total across
both sides. At least two centers should move or appear during the trail.
A flash affecting over a quarter of the viewport by at least 60 levels is
flagged. Bright clusters are a proxy. Inspect their shape, source, paths,
layering and timing on video. The diagnostic requires fixed framing with side
space. For scrolling pickups use tracked motion evidence and a matched clip.
Keep current approved plans intact and link a supplemental check on the same
revision where needed.

### Prize captions and animated labels

Pin a designed clearance for every framed caption. In a state, for example,
`"label_insets":{"prize":[0.05,0.10]}` reserves 5% of the inner slot width at
each side and 10% of its height above and below. Set a ratio to zero to leave
that axis unconstrained. Each named control requires a `centered_text` entry
with explicit `slot` and `ink`. Measure the interior up to the **visible rim**,
excluding the border, glow, icon and reserved badge space. Use the same slot
at rest and peak unless the plate itself moves. Capture the longest actual
item name and largest multiplier, including font fallback. Check the maximum
landing pulse as a separate state. Compare all neighboring reward plates.
Allow room for the pulse in layout or pulse only the icon.

## Scroll coverage

For lists with a required set of pages, freeze their unique IDs in the state as
`"scroll_pages":["events-0","events-1","config-0"]`. Derive the list from expected content
before running the route. Split long sections into portions that fit the smallest viewport.

For each capture include the measured scroll trace. Record each settled frame that is used as
evidence. Include fully readable pages only. Use bottom-left screen pixels for the effective
clipped viewport and for the complete glyph bounds before clipping.

```json
{
  "scroll_trace": {
    "revision": "same revision as the capture",
    "frames": [
      {"frame": 45, "viewport": [20,100,940,1400], "pages": {"config-0": [32,140,860,440]}},
      {"frame": 60, "viewport": [20,100,940,1400], "pages": {"events-0": [32,880,860,1180], "events-1": [32,440,860,780]}}
    ]
  }
}
```

Check page text against the expected data. Exercise real scroll input from both ends, including
a reopen at the last saved offset. At normalized position zero a vertical ScrollRect can still
scroll up. Measure the actual viewport after the layout settles and check the direction of the
requested movement. If input produces no movement and no new page, record the target, offset and
bounds, then stop that route. Repeated screenshots cannot establish coverage of missing pages.
Retain the screenshots and input log for visual and independent review.

## Cutouts and safe roots

For a full-screen dimmer, keep modal controls inside the safe area but cover
the whole viewport with the backdrop. Compare matching PNGs with and without
the settled modal on the same static background. Measure the inset from the
physical edge in capture pixels, for example 2340 minus 2204 at the top.

    python -B tools/modal-edge.py result.png notifications.png top 136 --tint 13 3 10

Supply the actual unblended tint in capture RGB units (black by default).
For a linear rendering pipeline inspect the blend space before interpreting ratios.

Repeat for each affected inset and distinct modal implementation. Exit 1 flags
a discontinuity in median darkening across the boundary. Exit 2 means insufficient
evidence. Inspect the entire perimeter visually, including during transitions.
Moving backgrounds, masked spots, panels crossing the sample or intentionally
gradient dimmers require manual comparison. Keep input blocked behind the modal.
When the board clears, check that tutorial hints disappear before victory effects.

For portrait games supporting notches or rounded corners, select a real inset profile before capture.
Record the profile ID with the approved brief. For a frozen plan keep the same ID, size, locale and
states. Configure the simulator at that exact GameView resolution. Use the same ID for the entire
editor run, e.g. `--cutout-profile gameview-tall-en`. Repeat the option for additional profiles.
Supply it to both independent passes, including `final-review.py` when reviewing the paired results.

On every selected frame set `measurements` to the adjacent JSON with the same filename stem.
Capture after layout. Bind the measurement to its exact `state`, `profile`, full `revision` and
`size` (or `width` and `height`). Record two independent rectangles in bottom-left screen pixels:

- `reportedSafeArea` (also accepted as `safeArea`) from Unity's Screen.safeArea.
- `safe` from the transformed corners of the actual safe root after the canvas has settled.

Both use [left, bottom, right, top]. A full viewport, foreign simulator rectangle, missing measurement,
stale frame identity or root edge differing by more than one pixel blocks this check.
For example, a 1170-wide simulator rectangle cannot prove inset coverage on a 1080-wide capture.
Repair the capture setup and retake the frames. Never substitute assumed insets or edit old geometry.
Controls and tips are evaluated against the measured area. Keep full-bleed artwork outside the
safe root when appropriate. Inspect the actual screenshots and test interaction near each edge.

### When no simulator fits the frozen sizes

Keep every existing capture requirement. Use a separate manifest with the same revision and
exact `states` array, plus `profiles` containing a new GameView ID for a different supported
simulator size in a planned locale. This option is for matrices where all states apply to all
profiles. Keep explicit state-specific profile lists intact and plan them separately.
Freeze the extra key with `plan_key` from this tool. Save both keys in the brief outside the run.
Capture every state again in the simulator, including the same actions, images, traces, layout
measurements and safe root evidence. Keep additional files separate from the primary images.

Add `--cutout-review inset.json --cutout-key <extra key>` to the normal paired GameView
verification and final review. The extra run uses its own profile instead of asking for insets
on an unavailable size. All pinned checks on the primary plan remain in force. The editor
report shows extra coverage separately. Its receipt still counts the original pairs only.
Pair each extra capture with `apk_sha256` for final review. A failed or missing additional
case blocks the receipt. This editor evidence cannot replace Android evidence.

## Localized evidence

Write and read JSON in UTF-8. On Windows prefer a UTF-8 script file to piping localized text
through a shell with an unknown output encoding. Compare the saved observations with the
originals. A replacement character or multiple adjacent words replaced by question marks is
flagged in review notes. For a deliberate broken-glyph reproduction, use the code point name
such as U+FFFD in the explanation and preserve the original screenshot. Do not repair historic
notes by guessing the lost words. Verify the new observation on its own evidence.

An isolated UI test that asserts translated text must load the same locale and dictionary
as the normal screen. Restore the original localization state when the test ends.
Treat an untranslated key as a test setup problem only after checking whether
the normal screen resolves it. Preserve the expected visible text and rerun the affected cases.

## Cross-reference returned findings

After the full review, compare the previous failing GameView manifest with the new one.
Use the UI digest and full commit from the brief. Identify other screens consuming the same
component and include each with `--consumer`. For example:

```powershell
python tools/recheck-findings.py old/gameview-review.json new/gameview-review.json --issue UI-10 --consumer refill --plan-key $uiKey --revision $sha --out evidence-index.json
```

The previous failed notes must carry the exact issue ID. Each affected state is expanded
to every GameView profile. Keep the same frozen states and profiles in both manifests.
For supplemental cutout evidence use its own before and after files and digest. The index
records the route, expected and observed result, and paired image and trace paths relative
to the respective manifest directories. The tool rejects missing or reused evidence and
flags new failed observations even outside the selected consumers. Exit 0 means the index
is consistent. It does not grant QA approval or replace inspection of the images, motion
and independent interaction tests. A missing capture, unsupported trace or unchanged
revision still needs direct review. Keep each output in a fresh file.

## Frame-bound Unity interactions

When exporting Unity event traces, set the capture's integer `frame` and name the evidence
`state.png`, `state.json` (measurements) and `state.trace.json` (trace) in the same profile folder.
Keep the trace fields `source` (full revision), `geometry` (measurement filename), `actual` (screen
root), `frame` and `events`. Match the geometry's revision, profile, state, width, height, screen,
frame, active, complete, condition and empty errors array. Use the actual root name, which can
differ from the logical state ID.

Each event needs a strictly increasing seq, nondecreasing frame, common group, type and detail.
Record the route from route-begin through route-end. Include one matching capture event at
the measured frame with detail `state root=screen active=True predicate=True`. A click or
swipe must follow a same-frame ray event. For example, `/HUD/Buy @(20.00, 50.00) top=/HUD/Buy/Icon`
can precede a click on `/HUD/Buy`. A sibling hit, invalid point, console error, failed route or
unconfirmed outcome blocks the case. Verify that navigation actually reached the intended screen.
Shared route logs are checked against each frame, not counted as separate physical inputs.
Other established evidence formats such as NUnit XML still use their own checks.

## Edge and text regressions

In a redesign review the tool inspects the image already decoded for hashing. A solid strip
at least four pixels wide ending exactly at the measured inset of a rendered backdrop is a
finding if the next two rows or columns change. Inspect the marked seam. UI anchors can be
correct even if the artwork stops at the safe root. Keep backgrounds full bleed.

### QA-08. Verify the subject in the captured phase

Use the [same-frame recorder](end-of-frame-capture.md) for new moving
shadow probes. Declare `frame_sync: true` and a nonempty `shadow_probes`
list in the state before freezing. Require the actual path ending with
`/Shadow`, observed `phase` and `overlays` paths or globs for transient
effects. `*` and `?` are wildcards. Square brackets are literal instance
suffixes. Use an empty list only when no interference is expected.
Keep the same expected phase in the measurement as `motionPhase`.
This is an observation of the game event, not a constant copied from the plan.

The strict sample needs an uninterrupted ten-pixel band. Panels clip the
visible band even when they cover only part of it. Missing foreground alpha,
unresolved projection, an obscuring effect, or the absence of the expected
subject calls for another visible frame in the same phase. Preserve the
original report and all existing contrast checks. A mismatch cannot clear a
previous failure. Never attach a next-frame measurement to an old image.

For an effect mixed into the sampled edge, follow the [frozen control
comparison](shadow-control.md). Capture the full image, then hide the effect,
then the shadow at the same pose. Keep the original result for independent QA.

To diagnose one existing capture, use the original key and full revision.

```powershell
python -B tools/shadow-probe.py $manifest --revision $sha --plan-key $uiKey --state $state --profile $profile --shadow $path --overlay "*/Wave*/Flash*"
```

Use the UI key digest without the count suffix. Exit 1 means further review
is required, including legacy unbound samples. Exit 2 means invalid evidence.
The diagnostic does not issue UI or game verdicts. The original full sample
and any exposed subregion retain the same threshold. A zero score means the
threshold was not exceeded, not that the two raw pixels are identical.

For new moving shadow and occlusion checks, set `frame_sync: true` in the
frozen state spec. In `--redesign` mode include the same integer `frame` in
the capture and its measurements. Add `pngSha256` to the measurements with
the lowercase SHA-256 of the original encoded PNG bytes. Emit both from one
completed render after motion/layout, with unique IDs for repeated effects and
their draw order. Do not silently overwrite same-name flashes. This binds
the files and frame IDs. It cannot prove the driver's sampling time by itself.
On a mismatch correct the capture and recheck the affected poses. For a mixed
edge, compare the actual composite with the suspect layer rendered in the same
pose and mask. Preserve existing thresholds. Do not change a frozen plan
silently or treat an inconclusive edge as either a confirmed bug or a pass.

For soft shadows include visible sprite paths ending in `/Shadow`, the source sprite rectangle
in `source`, and `ink` in the frame measurements. The lower edge check compares the median
brightness jump to 14 RGB units and three times the local texture variation. It reports the
worst location per frame. Samples behind measured modal panels are excluded. Review gradients
visually too. A clean edge check does not evaluate arbitrary lighting or detect all seams.

Для перекрывающихся спрайтов добавьте в замеры `shadowLayers`. Это словарь идентификаторов
текстур и путей к RGBA-изображениям относительно манифеста проверки. Для тени и возможных
перекрывающих слоёв укажите целочисленный `drawOrder` в порядке отрисовки. Укажите
`opaqueSprite: true` только для спрайта, выровненного по осям и отрисованного с полной
непрозрачностью слоя. В `ink` сохраните экранный прямоугольник, а в `source` четыре целых
числа в координатах атласа (x и y левого нижнего угла, ширина и высота). Проверьте порядок
и непрозрачность на том же кадре. Два пикселя за непрозрачным передним слоем или по разные
стороны его подтверждённого силуэта исключаются из сравнения. Прозрачные поля спрайта
и слои за тенью не перекрывают замеры. На каждом оставшемся непрерывном участке шириной
от десяти пикселей действуют прежние пороги контраста.

Run the additional [glyph motion check](glyph-motion.py) for light text that must stay clear
during a reward animation. Use consecutive composited PNG files named by frame number and a
clean, settled frame from the same view. Supply the line box in image pixels from the top left,
right and bottom excluded. Record the SHA, profile, timestamps and rectangle in the report.

```bash
python tools/glyph-motion.py frames --first 150 --last 179 --reference 180 --rect 0 304 500 330
```

The check compares bright text pixels (all RGB channels above 205) for changes of 18 or more in
any channel. If fewer than 85% of these pixels are stable within four units, the frame is unstable
and cannot pass. Inspect such frames and moving labels using motion traces. Inspect the worst
frame even if only one glyph was affected. Missing frames, unsuitable masks and inconsistent
dimensions block approval. Exit codes are 0 for clear, 1 for changes or instability and 2 for
invalid inputs. If all sampled frames have identical decoded pixels, the result is inconclusive
(exit 1). Widen the capture to include the effect and text together and repeat the animation.
A clean reference outside the sample interval does not establish motion. Count distinct frames
as a necessary check only. Verify that the effect itself is visible at onset, peak and completion
using event timing and visual review. This test supplements the normal full motion review.

Use `--compact` with ui-review.py to group repeated findings on stdout. Open the full HTML
report for each state and exact coordinates. Both modes have the same verdict and coverage.

## Live popup status

For an open popup with a clock or changing count, capture its opening state,
its state after a real update and the value crossing a boundary. Check ordinary
and empty variants, such as Hearts and Out of Lives. Count visible timer labels
and verify that the previous value disappears. Verify the message and action
remain visible and operable inside the safe area after the update.
When the same value appears in the HUD and a popup, capture them together at
the boundary and compare the first rendered frame that reflects the change.
Check the count labels for zero, one and a plural value in affected locales.
If the change closes the popup, inspect the entire exit until its last visible
frame. Retire or refresh stale labels at the boundary, and keep input disabled
while the outgoing panel is visible. Measure timing with frame events or buffered
capture. Synchronous image writes during the transition can delay frames.

Route opening and periodic refresh through the same status formatter. Keep
one-time side effects with opening, including showing or reporting an offer.
Assert that an ordinary refresh leaves those side effects unchanged. Use
fresh GameView frames and a focused regression on the changed popup states.
Keep earlier evidence tied to its source revision and select related
regressions based on the change. For a clock-only change, include both popup
variants and the expiry transition. Preserve the separate full release gate.

## Transient UI and protected content

Check overlay placement against visible content underneath, even while a popup disables
the underlying buttons. Include messages above booster labels and counts, tutorial callouts,
combo and score text above tile faces. Seeing an effect is only the first check.

For a new plan add `overlay_guards` to a state. For existing frozen plans supply an additional
state-to-guards JSON file with `--overlay-guards guards.json`. Keep that file and its hash with
the report and give the same guard definitions to the independent reviewer. The supplemental
check cannot replace a rule in the original plan. Example supplement:

```json
{
  "video-unavailable": {
    "TOAST-3": {
      "overlays": ["*/Toast"],
      "protect": ["*/Hint/Text", "*/Shuffle/Text", "*/Hint/Count", "*/Shuffle/Count"]
    }
  },
  "level-combo": {
    "FX-5": {"overlays": ["*/Fx_Float*"], "protect": ["*/Tile_*/Face"]}
  }
}
```

The value for a state is its inline `overlay_guards` object. Use paths from the actual
hierarchy. Each pattern is case sensitive and must match at least one region. Every matched
foreground rectangle must clear every matched protected rectangle. Select visible glyph or
sprite ink, excluding fully hidden layers. Give simultaneous labels unique names before
serializing. Add separate selectors when each of several labels is required.

GameView and final acceptance also check each guard on the rest of the matrix. On another
screen only matching regions that are visible together are compared. A missing overlay there
is fine. Every declared pattern remains mandatory in the state that defines the rule.
For example, a score effect checked on the combo screen must also clear tile faces during
the tutorial. For guarded reviews include measurements for every frame on both targets.

Set `measurements` to the JSON next to the capture, with the same filename stem. The JSON
contains `size` in pixels, optional `revision`, `state` and `profile` matching the capture,
and one entry per visible path, e.g. `"Root/Toast":{"ink":[30,240,850,338]}`. Use bottom-left
screen coordinates. Missing regions, duplicate paths and positive intersections fail the
check. Compare flagged frames visually and use motion guards for the full moving trajectory.
