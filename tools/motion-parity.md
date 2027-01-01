# Reference motion and visual acceptance

Use this check alongside the full GameView and device matrices. A working button,
a passing layout audit and a particle count do not establish animation quality.
Every in-scope interaction must read at least as well as the reference in motion.
Preserve the chosen art direction. Do not copy reference artwork, music or names.

## Capture and compare

1. Read the current specification, owner corrections and GDD. Pin the source build.
   Collect reference clips and frame sequences at the same state and scale. For a
   source timeline, inspect the authored poses, event keys and attachment changes
   together with observed gameplay. A last key time is not a measured runtime duration.
   A still alone cannot prove movement. Missing reference evidence stays open.
2. Freeze the event inventory per character, opponent, board action, transition and
   applicable profile before fixes. Record the expected response, timing window,
   interaction constraints, cue, contact, recovery and subsequent input. Respect the
   specification over an incompatible source behavior. Do not expand an approved
   scope merely because the source has additional features.
3. Record the integrated game at actual speed. Inspect the complete event and slow
   playback. Compare onset, anticipation, peak, reaction and return to control. Verify
   damage, score, input and sound are synchronized. Exercise interruption, repeated
   taps, pause, recovery and lower frame rates. Reject missing or weaker feedback,
   obscured UI, artifacts and stalled input. Fix the source and repeat the same cases.
4. For actors compare articulation, eye and body movement, a seamless idle loop,
   attack, impact, defeat, victory and specials. A static portrait translated, rotated,
   recolored or stretched is insufficient. Verify reactions on the correct side.
   Brief shader flashes respect the sprite alpha and restore on interruption.
5. For a board check successful and invalid moves, removal, falling, landing,
   chains, creation and activation of specials, rare combinations, character triggers
   and goal completion. Check VFX on the actual playfield. Trace effects from their
   origin to their target, including simultaneous impacts. Verify text stability,
   HUD occlusion and cleanup with the existing trajectory and glyph checks.

## Victory and reward timing

Follow [reward lighting](reward-lighting.md) through the transition, peak, grant and idle.
Check the source, near and far response, second spark wave, prize accents, quiet tail and
audio in the full UI. Inspect the weakest phase and repeat with the longest amount.

## Frame-by-frame motion for key objects

FX-09 applies to new games and future animation commissions. Keep the existing
Mahjong Pearl and Match Monkies releases on their agreed scope. This rule
does not reopen an accepted design, change a frozen plan or delay those APKs.

Storyboard and author distinct frames for opening chests and other focal
actions such as activating a hero, transforming a special piece or revealing
a major prize. List the key objects and states in the art brief. Use the
established art direction, the approved reference and a common registration
point. The designated animation artist supplies the frames and a timed preview
to the integrator. Work in parallel with UI and game logic.

For a chest, key the closed pose, latch response, compression, hinge lift,
intermediate perspective, visible interior, overshoot, recoil and settle.
Keep the base planted. Change the underside, rim occlusion, foreshortening
and shadow as the lid turns. A lid and base cut from a flat picture and
translated, scaled or rotated as two rigid pieces fail this requirement.
For other objects, plan their own poses, moving parts, inertia and silhouettes.

Use a sprite sequence or a consistently framed render from an articulated
source. Pack co-visible frames in a trimmed atlas with correct pivots and
padding. Check imported edges, texture size, memory, frame budget and
coverage on mobile. Key the flash, sound, particles and prize flight to the
actual contacts. No reward logic may depend on the last rendered frame.

Review the sequence first with decorative effects muted and then in the
complete UI. Inspect the contact sheet and actual GameView playback at speed,
frame by frame and at reduced frame rate. A bright effect hiding a rigid
two-piece motion fails. Verify stable hinges, changing silhouette and
occlusion, readable extremes, no clipping or pivot drift, and correct
skip, repeat, cancellation and reset. Link the source frames, atlas,
timing and reviewed clips to each affected event and revision.

## Effects for every reward

Before freezing a motion plan, list the distinct ways a player gets a reward.
Cross-check the spec, the actual claim handlers and the screens they enter.
Include free and video gifts, daily claims, achievements, milestones, wheel,
victory and other active routes. Record an exclusion with a source when a
feature is absent. Compare the list with the plan during independent QA.

```json
{
  "reward_routes": {
    "shop.free": {"source": "Shop.ClaimFreeGift", "kind": "prize"},
    "daily.bonus": {"source": "Calendar.ClaimBonus", "kind": "prize"},
    "level.chest": {"source": "Chest.ClaimLevel", "kind": "chest"}
  }
}
```

Add `reward_route` to every corresponding planned event and to its captured
report row. Chest events also carry `chest_route` with the same ID. Add separate
routes for variants using different claim handlers or reveal branches.
The plan checker requires every declared route to have an event. A report
must show the reveal for each actual claim. Record the real claim in
the event trace with the route and the change in balance or inventory. Watch
the item appear, move and settle, with an appropriate local effect. Check
repeat taps, cancellation and closing during the effect without a second grant.
Sample the actual claim, reveal and settled reward so different routes have their
own evidence. Repackaging a clip with the same three decoded samples supplies
the original comparison. The checker rejects that reuse across reward routes.
Use `reveal_steps` and `chest_fx` for actual chests, including lateral light and
particles. A prize without a chest can use a brief shimmer or pulse. Confirm
motion on the prize itself. Three changed frames only establish that the
recording changed. They still need visual inspection and a grant trace.

### Runtime claim evidence

Run the motion check with `--require-claim-traces` for new reward coverage.
The final motion gate uses this check. On each reviewed reward event add
`"claim_trace":{"path":"daily-claim.json","sha256":"<JSON file SHA-256>"}`.
Export the trace from the player action and the same reviewed clip.

```json
{
  "id": "run-42:claim-7",
  "target": "android",
  "revision": "<source SHA>",
  "apk_sha256": "<tested APK SHA-256>",
  "clip_sha256": "<reviewed clip SHA-256>",
  "reward_route": "daily.bonus",
  "source": "Calendar.ClaimBonus",
  "claim": {"frame": 221, "clip_seconds": 1.4, "grants": 1},
  "repeat": {"frame": 250, "grants": 0}
}
```

Count grant transactions. A single transaction may deliver several items.
Record the later attempt to claim the same reward. Use a distinct runtime
claim ID for another route. Record `clip_seconds` from the start of the actual
recording. Each selected onset-to-recovery window includes its own claim and
excludes other claims in that clip. Use `target: gameview` with the reviewed
Unity source SHA for editor proof. Keep the approved source and visit the real handler.

## Chest opening

Make every chest feel rewarding at the instant it opens. Work from the chosen
art direction and the actual grants in the approved rules. Preserve gameplay
and award probabilities. Reuse art, sounds and effect pools.

Before capture, map each way to **earn and open** a chest from the
requirements and the actual claim handlers. A shared inventory or grant
service can feed several visually different screens. Record separate events
for level completion, a daily task, the final event milestone and any other
applicable entry points. Cover the first and repeat thresholds if they take
different paths. Follow the real action from the closed chest through the
lid moving to the first visible prize. Include a sound cue or its timestamp
at release and landing. A passing reward count cannot establish the opening.

In a new motion plan, mark each such event with a distinct ID and a
`chest_route` string such as `level.first`, `level.repeat`, `daily` or
`event.final`. Use the usual `seconds` samples for closed, opening with
the lid still visible, and prize. The checker requires three different
sampled frames and flags reuse of a single opening peak from the same
recording across routes. A continuous clip may contain multiple real
openings. Inspect the lid, timing, light, sound and grants manually.
Keep existing frozen plans intact and attach any missing comparisons separately.

1. Acknowledge the tap immediately. Give the latch a short anticipation beat.
   Build a narrow seam of light. Pivot the lid with weight, recoil and settle.
2. At separation, light the inside and nearby rim. Stage a bright core in
   the gap, a broad colored halo and fanned rays behind the silhouette. Release
   a crisp expanding ring and a fountain of sparks at two depths. Vary their
   speed, scale, drift, gravity and lifetime. Add a delayed second wave. Time
   the impact sound to the opening. Keep this first peak visible on the chest.
3. Fan out icons for the actual items. Stagger travel along readable arcs.
   Carry the glow across the handoff, let the particles settle and accent the
   destination counters in sync with landing. Give doubles a distinct stronger
   beat. Show each actual quantity once. Preserve text contrast, input and
   mute controls. Keep the display clear of stacked duplicate dialogs.
4. Keep frequent board pickups local and brisk. Preserve turn timing and match
   input. Respect reduced motion where supported. Avoid global flashes,
   clipped peaks and unnecessary waits. Use bounded pools and an isolated
   visual seed. Check frame cost, overdraw and repeated opening cleanup.
5. Record the full sequence and watch it at normal speed and frame by frame.
   Compare the locked, ready, ordinary, boosted, skipped and cancelled paths
   that apply. Verify pause, Back, double tap, replay, reload and exactly one
   grant per eligible operation. Confirm zero grants on an ineligible action.
   Verify the feature's specified point of persistence independently of FX.
   Review the smallest and tallest screens, cutouts and tablet. Keep the
   [visual checks](ui-review.md#chest-light-and-particles) with the video.

## Timed action captures

Before encoding or reviewing a timed action, stop the recorder and check its raw
folder. List **every planned action** for one profile, including actions without
a completion event. A preview or a list of finished events can hide an interruption.

```powershell
python -B tools/capture-integrity.py captures/swap captures/combo --revision $sha --profile phone
if ($LASTEXITCODE) { throw "Inspect the capture report before motion review" }
```

Use this check for recorders that stop on return to idle. Each action folder
contains numbered stills from `00000.jpg` (`.jpeg` and `.png` also supported)
and one UTF-8 object per line in `times.ndjson`. Record the full Git `revision`,
`profile`, folder name as `tag`, matching `file`, integer `width` and `height`,
consecutive Unity `frame`, increasing elapsed seconds `t` and nondecreasing
game seconds `game`. Record `input` as −1 before the trigger, then keep the
trigger frame number. Capture activity after input and stop at the first frame
with both `Busy` and `Playing` continuously false for 0.15 game seconds.
Set `--settle-seconds` to the recorder's agreed interval. Inactive terminal
states need separate outcome evidence.

The JSON report lists the intact prefix and last observed state per action.
Exit 1 identifies actions to `retake` in fresh folders. Preserve `retain` entries
with their original revision and profile. Never drop malformed lines, infer a
missing state from an image or splice two attempts. Exit 2 indicates invalid
arguments. Exit 0 confirms record and image integrity only. Check the recorder's
completion receipts, outcome and motion separately. Requires Pillow.

### Archived frames

Run the same command on the action directory after archival. Keep exactly
three regular files together in each archived folder.

- `times.ndjson` holds the original, complete capture log.
- `frames.tar.zst` contains plain, regular image files in the archive root
  in log order, with no links, subfolders, extra members or extended headers.
- `frames.sha256.json` records the full `revision`, the lowercase SHA-256
  of the compressed file in `archive`, its byte length in `packed`, the sum
  of image byte lengths in `original`, and a `files` object mapping each
  logged filename to the lowercase SHA-256 of its image bytes.

The checker verifies the compressed bytes, then streams the tar headers and
decodes one image at a time in memory. It writes no extracted files. Each
encoded still and the zstd window are limited to 64 MiB apiece. Prefer Python
3.14+ with standard zstd support. An installed `zstandard` package also works.
Raw folders need neither codec. An incomplete archive, mixed raw and packed
files, an unavailable decoder or a failed check leaves the action out of
`retain`. Preserve the source and resolve packaging or decoder problems before
deciding which actions need a fresh capture.

### Sampled route clips

For a recorder that deliberately skips frames, request a separate integrity
report with the expected viewport from the review plan.

```powershell
python -B tools/capture-integrity.py clips/menu clips/calendar --revision $sha --profile phone --clip-size 1080 2520
```

Each log row must contain exactly `revision`, `profile`, `name` (the folder
name), `file`, `frame`, `t` and `game`. Image numbering stays consecutive.
Unity frame numbers and elapsed time must increase strictly. Game time may
pause. The checker verifies raw or archived images against the requested size.
Exit 1 lists invalid clips in `invalid`. Exit 0 means `clip_integrity_only`.
The report has no `retain` list. Even a cleanly truncated clip can agree with
its own log. Verify the planned route, start and end events, expected recording
boundaries and outcome separately. A route can finish after recording stops.
Use the default action check for input, continuous frames and return to idle.

## Moving pairs and contact order

Review reference gameplay frame by frame at matching states. Record the lift,
separation if present, acceleration, edge contact, impact and release. Keep both
faces recognizable. Check ordinary and last pairs, rapid successive inputs,
multi-layer crossings, edge tiles, automatic completion and interruptions.
Confirm that simultaneous animations do not lose an earlier pair or double
the score. Confirm immediate input on newly exposed tiles where specified.

The foreground pair must remain above unrelated stationary faces and their
occluding shadows. The contact flash and key fragments must also be visible.
Distinguish intentional background trails from contact accents. Recheck after
each board rebuild, sibling sort, reparent and canvas transition. Verify that
neither flying objects nor particles intercept clicks. Keep HUD and modal layers
clear and examine masks, opacity and occlusion in the recorded frames.

For a single ordered render stack use
`python -B tools/pair-order.py traces.json --revision $sha`. Provide a JSON object
with revision, profile names in `profiles`, scenario names in `cases`, and one
entry in `traces` per combination. Each entry has profile, case and frames.
Capture consecutive rendered frame numbers in `frame` and phases
`lift`, `travel`, `contact`, `release` in order. Record `board_max` as the highest
stationary board draw order (−1 if cleared) and `hud_min` as the first protected
overlay order. Record the two moving face graphics in `pair` through travel and
foreground contact graphics in `impact` at contact. Each list item has a stable
`id`, its measured integer `order` and effective boolean `raycast` flag. Supply
empty arrays when absent. Release starts after the pair has disappeared.

Use actual rendered ordering after canvas rebuild, not just sibling indices.
Do not compare local indices across separate canvases. Use resolved composite
order or record per-pixel overlap tests for separate rendering systems.
Keep a before/after recording. A passing order trace cannot establish visual quality.

## Clipping during scene changes

Capture a continuous sequence across every parent or mask change. In particular
check the instant before and after a moving reward leaves the board and enters
the results screen. Sample the highest point, maximum scale and rotation, and
any overshoot. Project visible sprite alpha, outlines, attached parts, trailing
ornaments and intentional glow into screen space, then compare to **all** ancestor
clip rectangles and the safe area including cutouts. A center point inside the
screen or a complete final pose does not establish visibility in transit. Record
minimum clearance, affected frames and layer names. Reject hard cuts, jumps and
missing frames. Adjust the trajectory, layout or dedicated effect layer while
preserving input and unrelated HUD masks. Recheck all aspect ratios in motion.

## Reproducible evidence

Prepare a separate JSON plan in the task's evidence folder. Link each reference
to the exact clip or original timeline file using SHA-256. Include hero, event
and profile in the ID when they differ. Example fields for one entry:

```json
{"events":[{"id":"hero.hit.phone","kind":"actor","scenario":"Rival lands one hit",
"reference":"Reference recording, 00:04 to 00:05","reference_sha256":"<64 lowercase hex>",
"expected":"Head recoils on impact and returns to idle. HP changes once."}]}
```

Kinds are actor, board, interface and effect. Save the frozen digest outside the
editable result. For each event, capture a short independent game video trimmed
to the interaction. The sampled times are seconds into that excerpt, at least
one 30 Hz sample apart, within 30 seconds. Use three ordered samples at onset,
peak and recovery. Supply the reference file and the game clip as paths relative
to the report. Record timing, readability, feedback and overall comparison as
equal, better, worse or unknown with a concrete written observation. Example:

```json
{"revision":"<full commit>","plan":"<frozen digest>","author":"<developer ID>",
"reviewer":"<different reviewer ID>","events":[{"id":"hero.hit.phone",
"reference_evidence":"original.mp4","clip":"capture.mp4","seconds":[0.1,0.3,0.7],
"points":[[[0,0],[100,0],[30,80],[25,30]],[[0,0],[100,0],[30,80],[48,25]],[[0,0],[100,0],[30,80],[25,30]]],
"timing":"equal","readability":"better","feedback":"equal","comparison":"equal",
"observations":"First contact at 0.30 s. Head tilts back and settles before the next turn."}]}
```

For actor rows replace example points with measured screen coordinates of the
same four named anatomical landmarks in each sample. Document the names in
observations. Choose three non-collinear anchors and a fourth point on the moving
part. Use authored bones or pixel measurements and inspect overlays manually.
The check rejects a fourth point that never moves relative to its three anchors
beyond a 0.01 normalized tolerance. If the test is inconclusive, inspect the
movement and supply more appropriate measured landmarks. Never fabricate points.

```powershell
python -B tools/motion-parity.py plan.json --freeze
python -B tools/motion-parity.py plan.json --plan-key $key --revision $sha --report results.json
if ($LASTEXITCODE) { throw "Review missing or weaker animation evidence" }
```

The check requires local FFmpeg with the framehash muxer. It reads a shared
clip once per audit while cached, then samples each event separately. Keep the
evidence folder unchanged until the audit ends. Every new invocation reads
the files again. Exit 1 flags event issues. Exit 2
means invalid scope or report. It checks files, sample changes and attestations,
not artistic merit. Camera motion can change pixels. Verify provenance, actual
reviewer independence and style manually. Never promote a successful local check
to a QA verdict. The independent reviewer records the decision in LogicAtlas.
