# Unity UI design and restyle pass

Use this for a new visual direction, a full reskin, a release-wide review or repeated layout
defects. For a small fix, use only the affected component and regression checks. Follow project
constraints. Reuse an existing brief or write the missing decisions in [UI Brief](../templates/UI_BRIEF.md).

## Five-pair LogicAtlas selection

On a board requesting five menu/gameplay concepts, the assigned designer
generates the original art inside the job, checks every pair at phone size and
full resolution, then publishes the report on that card. The coordinator checks
the actual route, job and results. Respect the board's model and effort settings.
Record the task ID, job, generator, original asset hashes and planned state.
Keep sources and the editable layout with that job. Work from the card and the
approved project sources. Do not collect other agents' sessions or scratch files.

Use a separate directory for the current ten exports, named
`concept-1-menu.png` and `concept-1-gameplay.png` through pair 5. From the skill root:

```powershell
python -B tools/concept-delivery.py $exports
if ($LASTEXITCODE) { throw "Fix the concept images" }
```

Upload using LogicAtlas `tasks deliver <id> concepts <exports>`. Save the JSON
object with `task` and `attachments` as receipt.json. Read a fresh `task_work_get`
items response into card.json, including the task ID, revision, counters, hashes,
sizes and offsets. If paged, save all original responses in order as one JSON
array through `next_offset=null`. Keep the same board revision. Verify before handoff:

```powershell
python -B tools/concept-delivery.py $exports --task $id --receipt receipt.json --card card.json
if ($LASTEXITCODE) { throw "Check this delivery on the current card" }
```

A re-encoded duplicate can have a different file hash and still fail the pixel
comparison. Older attachments may remain alongside the current delivery.
The last stored image in each numbered menu or gameplay slot must match the
receipt by URL, name, bytes and SHA-256. A later replacement in a different
supported image format still supersedes the older upload. An earlier matching
attachment cannot satisfy the current slot.
Validate current URLs and names, then confirm generator provenance and inspect
all states visually. The receipt check does not verify who generated the pictures,
game rules, legibility, server-side freshness or human approval. On a return,
revise the requested items and follow the board's fresh delivery policy.
Early exploration stays separate from implementation until the required product decisions.

### Recheck a stored concept set

When only checking an existing handoff, download the current
`asset-manifest.json` from this card with its original bytes. Use the current
complete attachment snapshot. For supported manifests the task ID is in
`task` or `task_id`, and the ten rows are in `files` or `frames`. Each row must
identify the file name, URL, SHA-256, byte count and dimensions.

```powershell
python -B tools/concept-delivery.py --manifest asset-manifest.json --task $id --card card.json
if ($LASTEXITCODE) { throw "Check the current card, source manifest and selected uploads" }
```

This read-only metadata check can find broken bindings without downloading
the ten pictures again. It cannot verify the rendered pixels, generator,
visual quality or the owner's choice. Retain the designer's original pixel
review and actual job evidence. Review changed images at full resolution.

## Visual correction loop

Apply [test selection](test-selection.md) to each correction. Steps 2–5 run
only affected cases and their consumers. Consolidate corrections before step 6.
A fresh commit or completion of a single route does not trigger step 6.

A design is ready for human acceptance only when all required states on the candidate revision
have been inspected and there are no unresolved visual or interaction defects. Apply this to
each affected page, modal and transient overlay. Only the owner can change the accepted scope.

1. **Freeze coverage.** Use the approved concept, specification and screen inventory. Record routes,
   states, real actions and destinations in [the review plan](ui-review.md). Include a short phone,
   the tallest supported phone and a tablet for a portrait mobile game, plus safe insets and long
   supported translations. Exercise first visit, return, loading, empty, locked, disabled, selected,
   overflow and reward states where applicable. Keep blocked entries in the plan.
2. **Capture and inspect.** For paired Android acceptance, finish one page and all its states at
   a time in live GameView. Defer APK work until independent Unity QA passes. Examine actual-size
   originals and a side-by-side sheet with the same state and data across profiles. Verify hierarchy,
   contrast, spacing and visual balance against the selected concept. Match a common grid, optical
   centres and text baselines. Measure rendered glyphs, icon silhouettes, padding and hit targets
   after layout settles. Reject clipped, tiny or overlapping text, uneven repeated controls,
   misaligned prices or badges, and notifications covering a counter, input target or navigation.
   Test progress at 0, near zero, half, near full and full. Check both ends inside the frame.
3. **Preserve artwork.** Apply one uniform scale to each illustration and logo. Use cover plus
   focal crop for bleed, contain for a protected illustration, and separate anchored layers or an
   alternate composition when both cannot fit. Never stretch art to fill a new aspect ratio. Measure
   the actual rendered artwork before clipping, including parent transforms and UV crop. Compare a
   circular or square landmark across profiles. Check titles, faces, horizon and padding after crop.
   Keep intentional nine-slice chrome separate from undistorted artwork.
4. **Exercise input and motion.** Click through visible controls, verify the picked object, resulting
   state, return route and reopened state. Inspect animation start, midpoint, finish and interruption.
   Trigger a toast over the busiest screen. Keep it inside the safe area clear of the HUD.
5. **Correct and repeat.** Give each finding a stable ID, failing route, profile, measurement and
   before frame. Fix the root cause. Reopen the same state, capture the after frame and repeat the
   action. Recheck every consumer of changed typography, anchors, shared controls or art. A fix can
   introduce a new defect. Repeat as long as defects remain. Never drop a failing profile to get green.
6. **Independent final pass.** Run the full frozen matrix on the exact final revision, including rare
   windows. For paired Android delivery, first run [all Unity cases](ui-review.md#gameview-before-an-android-build)
   and verify their originals and traces independently before building. After installation, run
   `ui-review.py --redesign` for the whole matrix and inspect both targets independently. Return
   defects to the developer. If a tool, asset or decision blocks a check, report the exact blocker
   and resume from that state once cleared. Attempt limits for tools never waive design defects.

## 1. Decide what the reference controls

| Request | Preserve | Validate |
|---|---|---|
| New original art in a reference style | Lighting, material, shape family, edge softness, mood and hierarchy. Invent new silhouettes, labels, patterns and illustrations. | Compare the family at actual play size. Check readability, identity and consistency on the game background. |
| Faithful rendering of an approved screen | Approved composition, geometry, typography, assets and state. Use authorized source art. | [Region comparison](asset-restyle.md) on matching captures plus real interaction tests. |
| Existing game needs polish | Its rules, save format, intended navigation, terminology and established visual language. | Before/after on the same troublesome states, including alternate paths and cancellation. |

Separate the reference for appearance from the GDD's behavior and layout requirements. Record
which one owns each contested decision. Follow explicit updates from the owner. When a style
frame is supplied, use it directly. Do not require another round of concepts or copy literal
products from it. Keep private reference material local unless the owner authorizes sharing.

## 2. Establish the baseline and component family

- Trace the route from the actual startup scene through the live canvas or panel. Include prefab
  variants, runtime-created windows, pooled cells, addressable content and overlays hidden at
  startup. Locate the real font/material, icon binding, input handler and localization source.
  Compare disk and loaded references before replacing anything. Check that the selected build
  uses this scene and these assets.
- Pull a few measurable rules from the reference. Record the design frame and safe margins, text
  sizes at play scale, row rhythm, corners, bevels, lighting direction, shadow footprint and accent
  use. Identify the primary action, secondary actions and navigation. In a busy board, quiet the
  background so the interactable silhouettes stand out. Check in grayscale and at phone size.
- Establish one example per repeated family on a **real playable screen** before mass editing:
  one full gameplay composition, a dense home or shop, and a difficult modal. For a product shelf,
  include the busiest board, a back row, two similar items, a selected item and a locked slot.
  Work through one difficult translation and a short viewport first. Fix the shared cause before
  propagating the pattern. This is an internal check unless the owner asked for approval.
- Keep a reversible source-to-runtime map. Preserve stable IDs, pivots, Pixels Per Unit, borders,
  slice names, references and sorting unless a measured change is required. A new export folder
  alone does not switch the game. Keep source masters, previews and retired art out of runtime
  loading paths where appropriate. Search for old keys and verify the actual loaded sprites.

## 3. Compose and polish

| Surface | Decisions and visible failure checks |
|---|---|
| Background and board | Specify cover, crop or contain by layer. Extend decorative bleed independently of the safe UI. Verify no exposed edge, stretched focal subject, baked label or ghost under a moving object. Keep the shelf contact line consistent while objects move. |
| Product sprites | Compare the alpha silhouette, common baseline, perspective, light direction and shadow on light, dark and gameplay backgrounds. Inspect the smallest actual footprint and near-neighbour pairs. Fail clipped edges, color-only distinctions and recognizability that relies on text. If requested, deliver individual transparent files, manifest and contact sheet separately from runtime atlases. |
| Buttons and toggles | Draw a shared frame with stable borders. Keep hit area, visual surface and icon as separate layers. Match the visible glyph mass and baseline. Reserve room for mute strikes, checkmarks, badges and counts. Use position or shape as well as color for state. Compare Settings and Pause side by side. |
| Dialogs | Compute the usable parent first. Compose header, close affordance, scrollable content and pinned actions inside one root. Reserve symmetric space around a centred title for the close action. Allow for the ribbon, margins and shadows when checking visual balance. Block taps through the dimmer, including during transitions. Dismiss only the intended layer and restore the correct page and focus. |
| Text | Use live localized labels. Separate heading, body, reward number and button styles. Check glyphs, outline and fallback materials with actual values. Reserve numeric width for the largest counter. Reflow or grow the container before shrinking below the readable minimum. Never silently ellipsize an action, price or level number. |
| Motion | Inspect start, midpoint, settled state and interruption. Separate the layout owner from press/entrance animation. Visual effects must return position, scale, tint, alpha, selection and raycasts to a valid state. A reused cell must look correct the second time. |

A unique illustration can have a bespoke composition. Move repeated layout decisions to existing
shared controls, style classes, theme assets or a single layout helper. Avoid accumulating screen-
specific offsets to hide an error in the common safe frame. For UI Toolkit inspect resolved geometry
after layout and the actual picked element. For uGUI see [UiProbe.cs](UiProbe.cs) below.

## 4. Review the whole requested flow

1. Plan the required states **before capture**. Include normal, empty, long-value, disabled, locked,
   completed, first-run and returning states where relevant. Include active motion and settled frames
   separately. Check the target form factors and languages, especially a narrow phone, asymmetric
   cutout, tablet and the longest supported strings. Document omissions. Keep the approved baseline.
2. Follow [capture guidance](ui-screenshot-truth.md) and [player regressions](ui-regressions.md).
   Capture production scale. Reopen after scene reload and check the built target when requested
   and available. Verify the actual action, landing state and return path for each visible icon.
3. Review at two scales. A contact sheet exposes inconsistent hierarchy, palette, offsets and icon
   weights. Actual-size inspection exposes halos, broken slices, clipped glyphs and price collisions.
   Review the pressed, muted, selected and disabled variants. Record each issue with a failing route
   and evidence. Rerun every affected consumer when changing a shared frame.
4. Use [the review manifest](ui-review.md) for redesigns. A static render,
   screenshot count or diff score alone cannot certify interaction, visual polish or device support.
   Report what ran and where, with links to the relevant before/after and remaining gaps.

## Optional uGUI checks in Play Mode

Copy [UiProbe.cs](UiProbe.cs) into the project's **test assembly only** if it already references
uGUI and TMP. Pass the actual live objects after layout and entrance motion settle. Example:

```csharp
UiProbe.Inside(closeRect, Screen.safeArea);
UiProbe.Centered(cardRect, UiProbe.Bounds(safeFrame), tolerance: 2f);
UiProbe.AlignedRow(2f, soundRect, vibrationRect, musicRect);
UiProbe.TextFits(title, minFontSize: 28f);
UiProbe.Hit(storeButton, UiProbe.Bounds(basketIcon).center);
```

Import `UnityGameAgent.Tests`. The optional [contract tests](UiProbeTests.cs) belong in an
isolated Play Mode test assembly with an empty test scene. Run `UnityGameAgent.Tests.UiProbeTests`.
Use project tolerances, intentional equal-size rows in left-to-right
order and a known camera on the primary display. Check tap points inside each visible affordance.
These assertions detect geometry, TMP overflow and occlusion. They do not measure icon alpha,
glyph contrast, clipping by every mask or click results. Follow with real input and assert the
destination. Never save test helpers into gameplay scenes or ship them with the player.
