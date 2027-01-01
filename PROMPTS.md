# Ready Prompts

Apply [test selection](tools/test-selection.md) to every prompt. Before running,
state the changed behavior, direct consumers, exact cases and GameView routes,
prior result SHA and open gaps. Explain each full run separately. Group pending
fixes before a required candidate pass. Preserve successful checks when resuming.
Never turn a focused check into an automatic whole-game queue.
QA-09. Check the same-role archives before any launch. No uncovered risk means
zero new tests. Reference the previous evidence and its SHA. Preserve profiles
and plan keys. On a timeout recover the missing scenario. Run an entire lane
only for a proven cross-system change, a specific request, or its own mandatory
stable release check. Verify the decision through verification-scope.py and
stop on needs-scope-decision. XML upload alone never triggers all Play Mode.

Action-oriented prompts for the Unity Game Agent. Replace `[...]` with your values.

## First-run and difficulty audit

Follow the mandatory tutorial branches in tools/playmode-qa-automation.md. Prove required actions
cannot be skipped by any legal input in the reachable opening set. Report the seed, actual taps,
charge, damage, transitions and counts. Keep regressions in the project. Verify real activation,
restart and the next level. Separate training runs, held-out simulations and human playtest results.
Never begin an Android build or device check for final acceptance before the independent Unity pass.

---

## Start New Game

```
Create a [genre] game: [short description].
Mechanics: [mechanic 1], [mechanic 2], [mechanic 3].
Platform: [PC / Mobile / WebGL].
Mode: [fast / standard / pro].
```

**Example:**
```
Create a 2D platformer: character runs, collects coins, avoids traps.
Mechanics: run, jump, collect items.
Platform: PC. Mode: standard.
```

---

## Continue Project

```
Continue from where we left off. Read Docs/ and pick next task from DEV_PLAN.
```

---

## Direct Task (skip full cycle)

```
Direct task: [what to do]. No full onboarding needed.
```

**Example:**
```
Direct task: add dash mechanic. On Shift — dash 3 units forward with cooldown.
Settings in ScriptableObject DashSettings.
```

---

## Add Mechanic

```
Add [mechanic]: [behavior].
Settings in ScriptableObject [SOName].
```

---

## Parallel game production through LogicAtlas

Use tools/parallel-production.md on an opted-in board. As the GDD producer, release
design, music and SFX as soon as the draft has evidence. As the developer, release
presentation against the approved contract while implementing gameplay. Reconcile
changed input stamps, preserve earlier choices and verify receipts. Only the integrator
updates the game repository. Use tools/material_transfer.py with the existing LogicAtlas
client for paged material downloads. A board revision conflict calls for rechecking
the pinned file before resuming. Independent reviewers must never modify the delivery.

---

## Prepare a five-pair selection through LogicAtlas

```
Use the assigned design job on [card]. Read tools/ui-redesign.md, Five-pair LogicAtlas selection.
Generate original art in this job. Inspect and correct all ten screens. Before uploading run
tools/concept-delivery.py [exports]. Rerun with --task [id] --receipt [receipt] --card [snapshot].
Read every attachment page at a single revision. Check the visible pair after all uploads.
For a later metadata audit use --manifest [original asset-manifest.json] --task [id] --card [snapshot].
Keep human selection separate. Do not regenerate a handed-off set during an audit.
Keep the evidence and report on this card, then hand off for human selection. No implementation.
```

---

## Redesign and verify every screen

```
Apply [approved concept] to [scope] with $unity-game-agent.
Read tools/motion-parity.md. Freeze a separate motion inventory and compare real clips of
actors, board interactions, transitions and rewards to their references. Whole-sprite transforms
are insufficient for character poses. Treat weaker or missing motion as an unresolved finding. Keep the rules and selected art direction.
Freeze the states, actions, profiles and languages from the UI inventory before capturing.
Compare visible button corner profiles across all panels. Inspect pair removal, impact, foreground order, masks and reparenting through the entire motion per tools/motion-parity.md.
Check every progress indicator per tools/progress-review.md. Inspect real crops at all fractions and sizes, including fill-to-track alignment and sliced corners.
Run tools/ui-review.py review.json --redesign. Inspect every original at 100% and compare all sizes.
For paired Android delivery, begin with --redesign --gameview-only --plan-key [UI digest].
Work page by page in Unity. Measure both the centred tip panel and its text, HUD font sizes
and baselines, visible icon silhouettes and padding for each counter or + inside its button.
Correct layout, readability, input, overlays and background scaling. Reopen each affected screen,
including other consumers of shared controls. Iterate until every state passes on the final revision.
For a framed HUD counter use counter_groups. Check visible icon and digit bounds, group centring,
gaps and padding for one and multiple rewards. Hidden items must reserve no width.
Wait for independent QA to pass all Unity profiles before any build, install or APK test.
Provide the before/after, issue IDs, interaction traces and independent QA result. Identify any blocked
route and what will unblock it. Do not count unverified cases as complete.
```

## Finish a level-based game after design approval

```
Use $unity-game-agent and tools/final-review.md for [game] with [approved specification and updates].
Open the Git top level as the Unity root. Check GDD/GDD.md, TZ/MVP.md, Reconstruction/README.md,
Reconstruction/project.json and tracked recovery sources against the tested commit. Preserve TZ aliases.
Verify exact Android package IDs. Keep caches, dumps and large temporary exports out of Git.
Preserve [selected design]. Freeze the scope before repairs. Cover every requirement and level,
functional flows, responsive UI, audio, animation and VFX. First finish every state of every page in
Unity, including tip alignment, HUD typography, icon silhouettes, counters and + badges.
For targeted fixes use tools/final-review.md#focused-retesting, preserving earlier evidence.
Only when a full release review is requested, run the complete GameView
stage with tools/ui-review.py review.json --redesign --gameview-only --plan-key [UI digest].
On Windows, verify launcher identity against the owner timestamp and runner process.
Use tools/launcher-observation.ps1 for the paired PowerShell runner. A PID alone is insufficient.
Check the computer instruction and its resource limits on assignment, transfer and resume.
On Windows use tools/unity-slot.py --wait 120 before editor launch.
For live GameView append --gameview-launch followed by the exact proposed Editor command.
Use verification-scope.py --check-queue [resolved.json] --gameview-pid [interactive Editor PID]
from the Unity root. Verify the first planned viewport before continuing. Preserve prior NUnit results.
Keep limits out of project prompts. Respect leases and one operator per project.
After memory exhaustion add --stable 30 to the 120-second probe. Keep the checkpoint and recheck ownership before opening Unity.
Before recording, run tools/evidence-preflight.py --capacity-only [pending uploads] --card [one fresh task_work_get items page] --task-id [ID].
On full cards collect every original page through next_offset=null at one revision for a read-only link and checksum preview.
Bind the preview to a fresh task_work_get with --card and --task-id. Check attached Markdown and managed documents separately. Preserve linked evidence.
Before retiring old attachments, verify downloaded replacements with --copies, the current
--card and --task-id. See tools/ui-review.md. Keep the originals on any discrepancy.
For large GameView exports, use tools/pack-review.py on the completed manifest before upload.
Retain the source and verify the full output under the same plan key.
For LogicAtlas rerun with --atlas-ready on the exact gameview-review.json before upload.
Pass --atlas-card [one fresh page] --atlas-task-id [ID] --atlas-pending [remaining developer uploads].
Recheck after uploads with a fresh page and zero pending. Use the live attachment limit,
including after project settings change. Before replacing a protected or requested build
confirm the saved version and the administrator's retention decision.
Keep two places for the independent reviewer's XML and report. When blocked, inspect the full
HTML and correct outstanding defects. Refresh capacity before handoff. Preserve linked evidence.
Attach GameView-Review. Before any Android work confirm an independent stage=unity PASS with
the review ID and exact full Git SHA. A local GameView report alone cannot authorize a build.
For LogicAtlas QA use android-qa-export.py begin with the matching studio_android.py.
Export to the prepared Gradle directory and run android-qa-export.py stage before Gradle.
Run apk-check.py --apk-build [pre-build record] with the independent approval before upload.
For an over-budget APK, break down signed bytes with apk-footprint.py and read the actual
texture formats with --textures when UnityPy is available. Verify the affected screens after tuning.
For the six-density Unity layout add --launcher-proof [source-checked launcher JSON] and verify all 18 slots.
Keep other icon layouts intact and use their own project-specific comparison.
Check the delivery receipt and server acceptance for this exact candidate before sharing it.
After a source change, recheck affected paths before rebuilding. Keep the original plan intact.
Check toast, combo and floating score ink against all visible underlying targets, including
disabled controls and tile faces. Use overlay_guards or --overlay-guards for a frozen plan.
For cutout support use --cutout-profile [actual inset profile ID] in GameView and final review.
After switching Simulator profiles or returning to ordinary GameView, check the first
fresh planned state with tools/viewport-preflight.py before repeating an expensive matrix.
Never reuse the previous profile's geometry. A failed probe requires a fresh capture.
Verify Screen.safeArea and the laid-out safe root per frame. Reject a simulator fallback to zero
insets. Select the same inset profile for independent QA. Pin cutout_profiles in new final plans.
If no cutout simulator fits the frozen viewports, add a separate --cutout-review with a pinned
--cutout-key for every state at a supported size. Keep every original pair.
For frame-bound Unity UI captures preserve the numbered frame, geometry and route.trace.json
with raycasts and actual hits. A nonempty log alone does not establish a successful interaction.
Check interrupted shadows and image edges against actual safe-area boundaries. Run glyph-motion.py
on stationary light reward text during particle flights and inspect the worst frames. Never skip
unstable frames. Recapture a static sequence with the full effect visible alongside the text.
Check the animation onset, peak and end in the event timeline even when the frame count is high.
Use --compact for UI review output and retain the full HTML report.
Save measurements for every captured state. Recheck shared overlays wherever they appear,
including tutorial, cascade and transition frames. Record the guard file SHA-256 with the brief. Pin overlay_sha256 in new final plans.
Run final-review.py final-plan.json --freeze --ui-plan review.json --repo [game] before repairs.
Before Unity QA and handoff add --expect-revision [full queued SHA] --origin-branch [branch].
Stop on source drift. Preserve edits and identify the correct delivery before proceeding.
Pass the original --overlay-guards file to the final verifier for both editor and device frames.
For older frozen plans supply --overlay-sha256 from the brief too. Keep all existing scope keys.
Declare motion_guards for all concurrent flights with distinct IDs. Where the specification
requires an opening before a reward, declare reveal_steps and capture the ordered sequence on
every profile. For frozen scopes use a supplemental audit. Missing measurements block approval.
For a returned Unity finding use tools/recheck-findings.py after the full audit, listing each
additional consumer with --consumer. Include the comparison index with the evidence.
Write UTF-8 evidence files directly, reopen them and verify localized notes after export.
If transport corrupts a finding, recover from the original observation. Preserve old reports.
Track failures by stable ID with reproduction, measurements, before/after and affected regressions.
Reopen recurring IDs. When authorized, improve the versioned skill or prompt that missed the pattern,
test the failure and fix, and push only the reviewed changes within scope. Report its remote SHA.
For LogicAtlas prevention tickets use tools/qa-cycles.py on each full card history.
For QA-08 follow [dispatch-check.md](tools/dispatch-check.md). Confirm
the job-specific model and check waits separately from runs. Move completed
materials to history only after every handoff. Require the same rendered
frame and visible shadow probe for moving occlusion checks.
For a mixed edge compare [three frozen frames](tools/shadow-control.md)
and keep the original finding for independent QA. For user previews use
[paired GameView evidence](tools/ui-review.md#player-facing-gameview)
from --player-index and check the selection with --player-revision.
Keep Debug captures in the technical report.
Apply [QA-07](tools/prevention.md). Combine the summaries with prevention.py and resolve
the earliest reproducible cause on the existing task. Add the missing check, a control
and a sibling case. Confirm the pushed version is used. On new UI plans require measured
inputs and outcomes with --require-interactions. Reviewers verify independently. With a
returned issue use --require-prevention at final freeze and verification. Inspect launcher
resources in the fresh Unity export before starting Gradle.
Preserve price_source and api_usd for --runs. Separate estimates, unknowns
and empty_failures. Confirm the lease and actual start before another dispatch.
For repeated Unity waits use qa-cycles.py --slot-log on the local session. Report only
the compact totals. Separate idle observations from actual gameplay progress.
For cost deltas use --runs with --task-id and --after-id. Enforce both the time window
and the stored run cursor before counting linked chat rows. Keep missing metrics unknown.
Preserve kind and via in agent_runs. Track by_source.chat separately from task work.
Do not treat a chat summary as a QA run or a measured delivery.
Record elapsed time, return types, counted rechecks and sample sizes outside the generated
statistics. Compare equivalent deliveries and report insufficient evidence explicitly.
When zero disables a rewarded placement and analytics require an impression on appearance,
test caps 0 and 1 twice each and log visible offers before clicks. Run tools/rewarded-boundaries.py
on every planned profile using the contract in tools/final-review.md.
Run the Unity Play Mode suite. Attach the NUnit XML, revision and file hash. Zero tests cannot pass.
Compare approved.xml --check fresh.xml with tools/playmode-scope.py before Unity handoff.
Keep all approved case names and parameters. Pin playmode_cases when freezing a new final plan.
Run independent QA on the exact final Git HEAD and APK. Attach Markdown with the successful review
lines and evidence links, or the open IDs and blockers. Keep owner acceptance and publishing separate.
After explicit owner confirmation of handoff, follow the BlueStacks cleanup steps in tools/final-review.md.
Preview obsolete test installs from android.packages on the verified instance. Protect active games,
other devices and saves. Report what was removed or retained and why.
```

## Create UI Screen

```
Create UI screen [name]: [elements].
Use [ui_toolkit / ugui]. Data in ScriptableObject UiData.
```

---

## Save System

```
Add save system: [what to save].
Reuse the project's existing save system/package first (e.g. Neo.Save SaveProvider);
otherwise JSON (Newtonsoft), path: Application.persistentDataPath.
```

---

## Debug

```
Read Unity console. Fix errors. Verify in Play Mode. Screenshot.
```

---

## Full Feature Cycle

```
Add feature [name]: [description].
1. Create SO for settings.
2. Implement logic.
3. Create UI (if ui_mode != no_ui).
4. Play Mode test + screenshot.
5. Update DEV_STATE + DEV_LOG.
```

---

## Quick Prototype

```
Quick prototype: [mechanic description].
No UI, no polish. Settings in SO. Verify it works.
Mode: fast.
```

---

## Change Mode

```
Switch mode to [fast / standard / pro]. Update DEV_CONFIG and DEV_PROFILE.json.
```

---

## Agent Memory

```
Remember: [important decision/preference/convention].
Write to Docs/AGENT_MEMORY.md.
```

---

## Run Tests (Pro)

```
Run tests for [system]. Fix failures. Report results.
```

---

## Several Agents, One Editor

```
Run [feature list] with several agents in one Unity Editor.
Check readiness (editor-broker doctor -Fix, then doctor = READY), start the session,
split the work into non-overlapping leases (programmers by assembly or feature folder,
one scene per scene builder, one screen folder per UI agent, QA without leases),
and keep tests/Play Mode in hot windows. Report the board at the end and stop the session.
```

---

## Several Editors at Once

```
Run [feature list] in [2] Unity Editors at once, one workspace per Editor.
Check disk and RAM first (unity-workspace doctor) and tell me the cost.
Give each Editor its own branch, agents and scenes; agents in the same Editor share it
through the broker. Merge the branches into the main project after QA and report.
```

---

## Scene Setup via MCP

```
Setup scene [name]: [objects needed].
Use MCP batch_execute for efficiency.
```

---

## ScriptableObject

```
Create ScriptableObject [name]: [fields with types].
Create asset in [path].
```

**Example:**
```
Create ScriptableObject EnemyData:
  string enemyName, int health, float speed, float attackDamage.
Create asset in Assets/_source/Data/Enemies/.
```

---

> **Tip:** combine prompts for your workflow. Mode defines planning depth and checks.
