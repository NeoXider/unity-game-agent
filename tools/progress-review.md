# Progress bar acceptance

Inventory **every** track on every interactive and loading screen before review.
Include persistent meters, menus, chests, loading, row goals, timed combos,
results, offers, and transient HUDs. Reuse a tested bar component for the
same style. Check the visible artwork and the inside of the frame. RectTransform
bounds alone cannot catch squashed corners, floating capsules, seams or halos.

- Keep the outer track, backdrop and inner silhouette stable. Fit the fill inside
  the measured channel, respecting sprite padding, safe areas and the canvas scale.
  Use a fixed-width fill behind a mask or clip matching geometry and UVs at the
  requested fraction. Never shrink an entire rounded button to represent progress.
- For a sliced Image, compare the actual border sums divided by
  `sprite.pixelsPerUnit / canvas.referencePixelsPerUnit * pixelsPerUnitMultiplier`
  with local width and height **before** Unity compresses the borders. On a
  29-unit bar, two 48-pixel borders at 1.25 need 76.8 units. Choose actual bar
  art or a dedicated mesh. Do not mask the problem by changing the measurement.
- At zero show only the track. Tiny fills must not jump to the cap width.
  At full, fill the entire channel with even insets, clear of the rim.
  A progress change must not move icons, text, frame or endpoint decorations.
- Freeze unrelated animation and text for paired pixel checks only. Also inspect
  the real gameplay at 1× and frame by frame through increment, payout and reset.
  Compare fresh full screens and enlarged crops across all target profiles.
  Check both light and dark states and verify numeric progress agrees with the fill.
  Capture at 0, 1, 25, 40, 50, 99 and 100 percent plus actual in-game thresholds.
  Any unsupported, missing or visually inferior case remains open.

## Horizontal left-to-right evidence

Use Python with NumPy and Pillow. Provide a pinned delivery SHA, an inventory of
bars and profiles, and a case for each combination. Use identically sized PNG
crops at native GameView resolution including the outer background and frame.
The mask is a separate black and white reference of the intended **inner**
channel, derived from approved design or measured rim geometry. Do not
generate it from the candidate fill.
Each white pixel represents visible capacity. Use a high-contrast empty/full
pair. Capture just the progress artwork without moving labels or particles.
List every sliced layer's measured dimensions, border and effective PPU.
Use an empty slices array only if no layer is sliced.

```json
{
  "revision":"<40-character Git SHA>",
  "bars":["home-chest"],
  "profiles":["phone"],
  "cases":[{
    "bar":"home-chest","profile":"phone",
    "mask":"inner.png",
    "slices":[{"width":310,"height":29,"border":[8,8,8,8],"ppu":1}],
    "frames":{"0":"0.png","1":"1.png","25":"25.png","40":"40.png",
              "50":"50.png","99":"99.png","100":"100.png"}
  }]
}
```

```powershell
python -B tools/progress-review.py bars.json --revision $sha
if ($LASTEXITCODE) { throw "Check bar evidence and fix the source" }
```

The check compares each capture to the empty state using a 12/255 RGB-channel
change threshold and one pixel of antialiasing tolerance. It flags holes,
overshoot, recession, changes beyond the track and collapsing sliced borders.
For each measurable column before the fill edge, it also flags a loss of more
than a quarter of the intended height when more than one row is missing.
This keeps a one-pixel raster allowance and catches collapsed fills on slim
HUD, chest and daily goal tracks.
It cannot verify that an empty track is beautiful or that all states were listed.
For vertical, radial, segmented, moving-background or custom gauges, supply
equivalent direction-specific tests and visual evidence. Always verify the actual
GameView. A passing measurement alone does not grant acceptance.
