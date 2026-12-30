# QA-08. Inspect a moving shadow under an effect

Use [shadow-control.py](shadow-control.py) when the lower edge in the
[original UI review](ui-review.md#qa-08-verify-the-subject-in-the-captured-phase)
needs a controlled comparison. Keep the original plan, full-effects frames,
findings and [single-frame diagnostic](shadow-probe.py). The extra captures
belong to a separate diagnostic run. Never replace release evidence with them.

## Record three consecutive GameView frames

Freeze the diagnostic UI plan key before capture. Keep the reviewed Git SHA,
state, profile and size. Declare `frame_sync: true` and a `shadow_probes` entry
with the exact subject path, observed phase and nonempty `overlays` globs
covering only the transient effect. Follow the [same-frame recorder](end-of-frame-capture.md).
Use a test driver to freeze motion and toggle visibility between captures.
Keep input, cameras and unscaled effects still. Restore visibility and timing
even on failure.

| Frame | Visible layers | Example PNG under the diagnostic manifest |
|---|---|---|
| N | Full composite | `frames/contact.png` |
| N+1 | Hide just the declared effect | `frames/visible/frames/contact.png` |
| N+2 | Also hide the selected shadow | `frames/without-shadow/frames/contact.png` |

The manifest capture points to frame N and its adjacent JSON. Each control
uses the same relative image, JSON and atlas paths under its own root.
Override the two roots with `--visible` and `--without-shadow` under the run
directory. Record each PNG's original bytes and SHA-256, render frame,
viewport and measured geometry independently. Extend the recorder to include
numeric `gameTime`, observed `motionPhase` and the shadow's projected mesh
`xyuva` as rows of `[screenX, screenY, u, v, alpha]`. Use bottom-left pixel
coordinates and alpha in 0–1. The standard AddSprite alone lacks this mesh.
Record the measured `path`, positive `rendererAlpha` and `inheritedAlpha`,
and the `texture` key in `shadowLayers` with an RGBA atlas in each root.
The shadow's `source` must contain nonzero alpha and enclose its UVs.
Supply the screen-space `ink` of each effect, including layers behind the
shadow. Their combined bounds must account for every changed pixel when
the effect is hidden. Check the contribution on the sampled edge separately.

Require the same game time and phase, renderer `id`, vertices, draw order,
source, atlas bytes and remaining layer records. Only the declared removals,
frame counter and PNG digest may vary. Mesh bounds must match `ink` within
0.01 px. A missing frame or changed neighbour invalidates this comparison.

## Inspect the evidence

```powershell
python -B tools/shadow-control.py $manifest --revision $sha --plan-key $diagnosticKey --state $state --profile $profile --shadow $path
```

The command uses Python 3.9+ and Pillow, reads local evidence and prints
JSON. Follow the frame links in order. Boxes use top-left PNG coordinates
with exclusive right and bottom edges. The last two controls must differ
within an exposed lower span and nowhere outside the outward-rounded
shadow bounds. `difference.delta` gives mean absolute RGB changes by row in
a 30 × 15 px strip, from 12 rows above the edge to two below it, clipped
to the viewport. The original and exposed samples retain the UI contrast
test. The same test on the inverted absolute difference can reveal a cut
hidden by a background boundary.

Exit 2 means invalid or insufficient evidence. Exit 1 lists observations
to inspect, including original mixed samples. Exit 0 means the measurement
completed with no flags. The independent QA agent inspects these results
together with the original capture. This creates no new owner approval.
Keep the decision about the final game with its designated approver. Check the
phase against the live event trace, the actual silhouette within the bounds
and the fade in the original frames. Pixel differences cannot establish layer
ownership inside a shared rectangle, detect every partial cut, or verify
the authenticity of the capture. A zero contrast score leaves the original
review and any earlier findings in force.
