# Asset Restyle To An Approved Mockup

How to replace a game's art with an approved design and prove the result matches it. Distilled from the
Block Puzzle MVP restyle (2026-11-20): five worker rounds, the first three judged by eye and rejected by the
owner, the last two measured and accepted. Follow the measured path from the start.

## 1. Pick and freeze one reference

- First classify the [requested redesign](ui-redesign.md). This guide covers an approved layout.
  For style-only references, derive the visual rules and create original assets. Never cut out
  items that the owner asked you to replace with new designs.
- Reuse the owner's approved image and design state when available. Create concept variants only
  if the direction is unresolved and the request calls for exploration. Use approved tools and
  keep private source images local unless the owner authorized transfer.
- Record the chosen target for each state. Where multiple screenshots document different states,
  keep their distinct roles. Resolve missing features through the GDD or existing requirements.

## 2. Measure, do not eyeball

Use [design-diff.py](design-diff.py) on a capture whose game state equals the mockup state (same board,
tray, scores, progress). Make the capture fixture reproduce that state before anything else.

```bash
python tools/design-diff.py Docs/QA/restyle/after/game.png \
  --ref approved-game.png --regions regions.json --out Docs/QA/restyle/diff
```

- Supply project-specific regions and a matching viewport. The bundled defaults (shift <= 3 px,
  MAE <= 14, SSIM >= 0.80) are one project's starting values. Validate tolerances against known
  good and bad frames. Different aspect ratios need their own layout expectations.
  It also writes a 50/50 blend, a heatmap and `reference | shot` crops per region.
- Regions cover every element: plaques, buttons, progress, frame top/left/bottom, cells, tray, and three
  background strips. Without regions you only get one blurry global number.
- Self-check with an identical frame and a known defect. The affected region must fail. Unchanged
  regions can legitimately pass both times. Review excluded and moving elements separately.
- Freeze the tool and thresholds; workers may read it, not edit it. The coordinator reruns it on the
  final capture independently of the worker's report.
- The metric covers only screens that have a mockup. Every other page gets 100 % crops (step 6).

Numbers from the restyle: drawn look-alikes reached SSIM 0.37-0.62; assets cut from the mockup reached
0.84-0.99 with 0 px shift.

## 3. Cut the assets from the mockup itself

If the mockup is the owner's own art and its resolution is close to the target viewport (941x1672 for a
900x1600 target here), slicing it beats any redraw:

- Normalise the mockup to the target viewport once and cut from that copy: board frame (9-slice),
  empty cell, filled tile with its contact shadow, tray tile with its drop shadow, plaques, buttons,
  progress groove, icons, background.
- Erase baked digits and labels by cloning the surrounding brushed metal / slate / wood; real text stays
  TMP. Never bake text into a texture.
- Stage palettes: recolour the one cut tile, so bevel, grain and shadow stay identical across stages.
  Check every stage against the empty cells and the background (a grey "walnut" vanished in the tray).
- Font: shortlist OFL fonts with Cyrillic/needed scripts, render the mockup's digits with each, pick by
  SSIM on the plaque regions (Bitter ExtraBold won here at 0.918 / 0.965). Check the license file: a
  candidate that turned out Apache was dropped under an OFL-only rule. Add the notice to the project's
  third-party file. Keep CJK fallbacks.
- Small round icons (medals, badges) cut from the mockup are only ~140 px and look muddy when shown at
  ~170 px, with remnants of whatever icon was erased. Render them procedurally at 4x supersampling
  (512 px final): ring with bevel and directional light, dark face with fine grain, vector glyph on top.
- Mockup resolution caps sharpness on 1080x2400 screens (~1.4x upscale). Note it; upscale with a proper
  upscaler later rather than repainting.
- Every piece that sits on the background (plaques, buttons, bars, badges) must be cut WITH ALPHA: the
  piece opaque, everything around it transparent. A rectangle cut keeps the mockup's wood around the
  piece. That wood never matches the game plate (which was inpainted under the UI), so the rectangle's
  edges show as a frame and vertical lines between plaques; a runtime shadow on such a sprite is also a
  rectangle. The design diff does NOT catch it: in the mockup state the rectangle holds the mockup's own
  wood, so the region scores high (that is how 0.84-0.99 hid it here; the owner found it on the phone).
- Matte with [cut-matte.py](cut-matte.py): measure the outline on the lit top/left edges (pixel profiles,
  a 5-8x grid crop) and describe it as primitives (chamfered/rounded rect, circle, polygon for an arch).
  GrabCut and colour-distance segmentation failed: the shaded bottom/right bevel is as dark as the wood
  shadow and a brass rim has the hue of oak, so they cut the rim off. Let the runtime shadow follow the
  new alpha instead of the mockup's darkened wood.
- After matting, patch the plate under the former rectangles too (the inpainted patches are now exposed,
  section 4), and run `cut-matte.py --audit <art root>`: only intentionally full-bleed sprites (board
  frame, grid tiles) may remain on the list.

## 4. Background plates cut from the mockup leave ghosts

The game background is the mockup with the UI removed. Areas under elements that never change are
harmless, but anything under DYNAMIC content (tray pieces, counters) shows the inpaint patches as soon as
the content differs from the mockup state. The diff will not catch this, because in the reference state
the same pieces cover the patches.

- The same applies under every static piece once it is matted: the plate here had a darker rectangle
  under each plaque and the gear, with a light strip between them. Patch those footprints as well.
- Check by capturing a different game state and boosting contrast (x2.2) on the tray band, and look at
  the plate alone with its low frequencies boosted (blur sigma 12, x6 around the mean): rectangles pop out.
- Fix with [plate-patch.py](plate-patch.py): replace only the footprints of the mockup's dynamic items
  (bounding boxes + padding, plus the drop-shadow offset) with tone-matched clean texture, keeping the
  mockup's low-frequency shading, feathered edges.
- There is a tension with the metric: wider patches hide ghosts better but change grain and lower the
  tray SSIM (pad 30 -> 0.79 fail, pad 20 -> 0.825 pass, steps gone). Sweep the padding and take the
  smallest that removes visible steps while still passing.

## 5. Shadows

- Big UI (plaques, buttons, panels, frame, cards): a blurred runtime shadow. mob-sakai UIEffect v5
  (`com.coffee.ui-effect`, MIT, git URL `...UIEffect.git?path=Packages/src#<tag>`) is the vetted choice; the
  paid True Shadow is not needed.
- Many repeated elements (64 board cells, tray blocks): bake the contact shadow into the tile art or use one
  pre-blurred shadow sprite; per-element runtime blur on dozens of images is not worth it on 2 GB phones.
  The dragged piece gets a larger offset/blur (lifted).
- Verify a shadow darkens: compare the same pixels with the effect on and off. Here a colour-space mistake
  made UIEffect shadows LIGHTEN slate, so "shadows were added" while nothing was visible.
- Judge at 100 % next to the mockup (warm black ~#140A05, 75-85 % core, 4-8 px offset at 900x1600).
  Thumbnails hid that the shadows were too weak; the owner caught it, the coordinator did not.
- Remove runtime shadows that duplicate shadows already baked into cut assets.
- UIEffect adds its settings asset to Player Settings > Preloaded Assets on import. Keep that entry (it
  carries the shader variants into the build); if ProjectSettings.asset has the owner's uncommitted edits,
  ask before touching it. Confirm the build log compiles `Hidden/UI/Default (UIEffect)` for the target API.

## 6. Popups and every other page

- Every Image that is not drawn at its sprite's native aspect must be Sliced (or Tiled for texture fills)
  with borders that fully contain corner plates and rivets. "Sliced" with zero borders stretches exactly like
  Simple; it was the cause of oval rivets and smeared slate here.
- Run the editor audit [ImageSliceAudit.cs](ImageSliceAudit.cs) (copy into an `Editor` folder, set the art
  root): it lists Images on the art root whose rect aspect differs from the sprite by >2 % without real
  borders, compressed borders, and textures that must tile. Acceptance is an empty list in Edit and Play Mode.
- Replacing a texture with a different size: if the sprite is `spriteMode: 2` (Multiple), the `.meta` keeps
  the old explicit rect (144x144 kept showing only a corner of a 512 texture). Update the rect or the sprite.
- Derive modal materials, type, close placement and content margins from the current game's
  shared controls. Reserve space for both title and close action. Check the visible header and
  footer as well as the root centre, and block input behind the topmost dialog.
- Coordinator review: 100 % crops of every popup's corners and buttons, all pages in one pass, one
  consolidated defect list to the worker. Piecemeal fixes from the owner's screenshots are a review failure.

## 7. Device check before handing over an APK

- Batchmode build with a static method (`BuildPipeline.BuildPlayer`, scenes from `EditorBuildSettings`,
  `buildAppBundle = false`, non-development so no watermark); see [mobile-build-and-size.md](mobile-build-and-size.md).
- Check [visible routes and state transitions](ui-regressions.md) after the reskin. A high pixel
  score cannot show which action a basket icon triggers.
- For an authorized install, confirm an installable signed artifact first. Preserve existing
  installs and saves. Use an isolated device/profile for first-run checks. An unsigned handoff
  stops at [file verification](mobile-build-and-size.md#5c-verify-the-exact-apk-before-handoff).
- Walk the real flow: onboarding, tutorial skip, game, a real drag (on Android 9 BlueStacks chained swipes
  lift the finger; use one long `swipe` for drags), settings, end game, letter, result.
- Rerun the diff on a device frame for regions that do not depend on the game state (frame, background,
  settings button).

## 8. Orchestration that kept the pace

- Keep the same visual decisions and baseline across review rounds. Reuse the assigned
  implementation and QA owners where available. Record changes to the target explicitly.
- Every round's brief names: the measure and its pass line, owned files, files that must keep their SHA-256
  (owner's uncommitted edits), "no commit", and the evidence to return (diff table, audit list, crops).
- Keep a notes file updated after every step so a crash (it happened: `0xC0000409` under memory pressure)
  resumes without loss.
- Keep before/after links, comparisons, checks and remaining gaps in the project QA brief. Store
  raw evidence in the [QA artifact location](playmode-qa-automation.md).
