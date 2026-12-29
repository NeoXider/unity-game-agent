# Reward lighting in the complete game UI

Use this check for chest openings, victories, milestones and large grants. A tight
crop helps locate a seam. The decision needs the full screen in motion, with the
actual HUD, reward values, frame, background and actions visible. A shader lab or
mockup can demonstrate intent. Label it separately from Unity evidence.

## Design one sequence

For new work, start with [authored frame-by-frame motion](motion-parity.md#frame-by-frame-motion-for-key-objects).
The object must still convey the action when the glow, rays and particles are muted.

1. Choose one identifiable emitter. A chest lights through the seam as the clasp
   moves. A victory can light from the winning ticket, medal or lantern. Keep
   its center attached to that object through the transition and safe-area resize.
2. Before motion, give immediate feedback. At release, give the object weight
   through a quick lift or recoil, a bright compact core, broad falloff and
   fanned rays **behind** the silhouette. Use a short sweep across a polished
   edge. Animate the light response on nearby surfaces. Preserve the material's
   color and shape at peak intensity.
3. Stage depth through near and far sparks, a curved streak or an expanding
   ring, a second wave, then gravity and fading embers. Keep the brightest
   accents out of the caption and tap areas. Confetti follows a major win.
   Scale the response down for frequent wins and reduced motion.
4. Let each real reward arrive once. Stagger a local glint along the receiving
   slot rim or beside the corresponding result row. The count and caption stay
   readable throughout. Leave a quiet pulse around the source as actions settle.
   Match the audio cues to release and landing. Never delay input or couple
   grant, save, multiplier or progression logic to particle completion.

For Match Monkies the owner chose the combined treatment for both the
chest and victory. Use a violet halo (`#9557FF`) or blue (`#407CFF`),
cool arcs and pale glints. Confine warm gold to the seam and small highlights.
Keep a soft source and sparse sparkles after all prizes settle. Compare a
quiet frame around 2.9 seconds as well as the peak. Treat the color values
as starting points and verify the resulting colors against the actual panel.

Try a peak near 0.35–0.45 seconds, a second wave roughly
0.15–0.20 seconds later, accents about 0.14 seconds apart and a quiet tail around
1.5 seconds. Derive timing from the existing event clock. Keep each game's
approved language. For lantern art, favor warm light on paper, a narrow spill
below the lantern, glints on gilded edges and drifting sparks. Preserve silhouette,
material and palette. Do not copy another game's artwork or numbers.

## Contact shadow

Ground each raised object with a contact layer close to the visible edge and
a broader penumbra. As the lid lifts, widen and soften its cast shadow.
Keep contact under the stationary base. A floating ticket can use a gentler
shadow. Let the shadow follow the art through recoil and reuse. Keep the
direction consistent with the key light. A light inside the chest should
still illuminate the underside of the lid.

Use the real sprite alpha for irregular art and preserve holes. Account for
rotation, packing, trim and pivot. Never project the whole atlas rectangle.
For opaque rounded panels, an analytic rounded-box shadow avoids stretching
the corners. Reuse an existing compatible implementation after checking its
license. In UITK use an appropriate filter or custom UI material. Keep both
layers below the subject, clipped to their intended surface, transparent to
input, and out of label and action layers. Avoid large overlapping quads.

Compare on and off at the same frozen pose, camera, scale and particle seed.
Inspect the lower silhouette, gaps, full-lift pose, landing and idle. Fail a
floating dark oval with no local contact, a doubled outline, an opaque box,
or a stain on a label. Compare a receiver patch with an unaffected HUD or
button patch. Record the actual frames and any unmeasured mobile cost.

## Choose a compatible path

- **Screen Space Overlay.** In Built-in, normal scene lights do not reach the
  overlay. Reuse the game's UI mesh, particle atlas and additive material.
  Drive a mask or a shared shader on receivers from source position, tint and
  distance. Edge normals or a small authored height map can control rim,
  diffuse and specular response. Limit the effect by receiver and occlusion.
  Account for the sprite atlas UVs, trimming, sRGB, clipping and Canvas scaling.
- **UI Toolkit.** Use compatible USS filters for a local halo, or a supported
  UI material for a directional response. For Unity 6.6 the UI Shader Graph
  path requires URP. For a live lit insert, a camera can feed a RenderTexture
  to a VisualElement background or uGUI RawImage. Only objects within that
  scene receive its lights. Explicitly connect UI receivers outside the insert.
- **World.** For URP 2D use lit sprites, normal maps, sorting layers and
  appropriate shadow casters. For 3D use a localized light, lit materials
  and selected occluders. HDR emission and bloom can extend highlights.
  Check which surfaces actually receive light. Keep text above post-processing.

Reuse the current project stack. Avoid a pipeline migration or a permanent
full-screen pass for one popup. Bound particles, pool buffers, disable idle
layers, avoid per-frame allocations and check mobile frame time and overdraw.
Display effects must ignore raycasts. Restore all modified materials and
transforms on close, interruption and reuse.

## Focused acceptance

Capture the same revision, viewport, seed and state in the full GameView. At
normal speed inspect anticipation, peak, arrival and idle. On a pause frame
also inspect the weakest glow, the corners, the overlap of near particles and
the longest result values. Include ordinary and doubled rewards where supported.

| Check | Send back for correction | Ready for visual review |
| --- | --- | --- |
| Source and receivers | A sprite halo floats over a dark, unchanged rim | Light follows the source and near edges respond more than the far panel |
| Peak | White shape erases the reward icon or hides the amount | Icon, count and action remain distinct through the brightest frame |
| Delivery | One flash repeats across all slots or empty rewards sparkle | Each visible prize or updated row receives its own timed response |
| Exit | Particles leak into the next panel or re-opening grants twice | Skip, close, replay and reuse leave clean layers and a single eligible grant |

For a disputed light response, compare the same frozen pose with and without
the source. Move it while holding geometry still. Inspect a lit edge, an
occluded surface and an unaffected control region. A uniform increase across
all three indicates a wash. A screen-space approximation must be identified
as such. For motion capture and existing metrics follow [motion parity](motion-parity.md)
and [UI review](ui-review.md#chest-light-and-particles).

Record the source, receiver, relevant before/after timestamps, peak and idle
readability, revision, profile, and any unverified device costs. Rerun affected
scenarios and shared consumers according to [test scope](verification-scope.py).
