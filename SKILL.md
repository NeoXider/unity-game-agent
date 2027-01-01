---
name: unity-game-agent
description: "Build, fix and verify Unity 6 games. Use for gameplay, UI/UX, Unity interface redesign, reskins, sprites, uGUI/TMP, UI Toolkit, animation, localization, Play Mode QA and Android builds. Also for редизайн игры, интерфейс Unity, проверка экранов, игровые ассеты. Reuse existing project systems and live Editor tools. For standalone artwork without Unity integration use an art workflow."
metadata:
  version: 3.19.118
  author: Neoxider
  homepage: https://github.com/NeoXider/unity-game-agent
---

# Unity Game Agent

## Test selection comes first

**QA-09. Run the delta by default.** Before requesting an editor, look up
the last verified report, diff and failed case IDs. Reuse matching evidence.
If nothing relevant changed and no gap remains, run **zero** tests. A
matching XML is an artifact to retrieve. Do not restart the runner to get it.

After a local change, target that behavior, affected consumers and unresolved
failures. A different SHA scopes the next proof. It never justifies selecting
unrelated tests. A full GameView gate does not imply a full NUnit suite.
During stabilization keep each correction focused. Execute an explicitly
required broad gate once per required role on the ready candidate.

Use the [queue guard](tools/test-selection.md#qa-09-prevent-repeat-runs).
No runnable IDs means no launch. A single reason covering most cases needs
a concrete impact or acceptance requirement. Split a long test into
separately selectable routes before repeating it for a single failed step.

Before any Unity run, follow [test selection and authoring](tools/test-selection.md).
Classify the change once. Select Edit Mode, Play Mode, GameView and device checks
independently. Default to the smallest affected cases and routes. Include failed,
missing and dependent behavior. A fresh commit, a local fix, time spent waiting,
a completed focused test or a request for XML never queues the whole game.

Run **all** cases only for significant changes with demonstrated cross-system
impact, an explicit full-run request, or a required final gate on a stable
candidate. Record the reason per lane. Finish local fixes first. Never chain
an entire matrix after a targeted check. At an interruption preserve valid
evidence and resume only the gaps. A status poll must keep the original job ID.
Prefer extending an existing deterministic test over another broad fixture.
For automated queues use [verification-scope.py](tools/verification-scope.py)
before launching. Empty, unknown or unsupported filters stop that launch.

Follow [QA-06](tools/test-selection.md#qa-06-start-with-the-failed-event) before a long queue.
For a focused iteration use `first` for the failed event and control.
Use `--check-queue` to catch accidental fan-out and missing capture settings.
For [interactive GameView](tools/shared-editor.md#check-the-editor-before-gameview-capture)
check the proposed Windows Editor command with `unity-slot.py --gameview-launch`
and the selected live Editor with `verification-scope.py --gameview-pid`.
Stop on a batch Editor or missing GameView. Preserve the separate NUnit evidence.
Retry mixed NUnit cases with `--retry` only in the same diagnostic context.
Use [qa-timing.py](tools/qa-timing.py) for real durations and `--timings` for estimates.
Observe an active GameView batch once with `--observe-queue` and its revision
before considering a retry. Route events never authorize a new run or a verdict.
Save the checked GameView dispatch and archive the reviewed outcomes with
`--archive-gameview`. Planning the same scope recovers that archive. A later
failure reopens its specific profile and route.
Keep developer work, independent review and release approval distinct.

Before a long LogicAtlas capture, [forecast attachment capacity](tools/ui-review.md#plan-room-for-the-next-handoff)
with `evidence-preflight.py --capacity-only --advisory` and the current project limit.
At handoff refresh the snapshot and check actual capacity.
Plan for [one current APK per game](tools/mobile-build-and-size.md#replace-the-current-game-apk).
Verify the new file before replacing the current build. Use the same download
in review cards and chat. Android game delivery is APK-only, including QA.
Resolve storage issues without repeating gameplay tests.

## Bound local QA storage

Before each capture batch or Android export, run [unity-slot.py](tools/unity-slot.py)
from the game root. Supply `--output FOLDER MIB` for every expected output.
For a declared LogicAtlas game, a live checkout with the same game ID occupies
that game's Editor even when its path or folder name differs.
Leave 4096 MiB free on each volume. When space is tight, shrink the batch, keep
the verification scope, and check space again. Follow [capture retention](tools/test-selection.md#capture-retention)
for local reports, including verified packing of superseded footage.

## Feedback on repeated taps

Check selection, deselection and switching in sequence with sound on.
Keep one consistent tap cue unless the design explicitly differentiates these
actions. Trigger the match sound once at contact. Check the highest combo,
fast repeats and auto-play for sharp pitch jumps, doubled taps or clipping.
Test blocked taps with haptics on and off, separately from sound, preserving
the selection. Report physical feedback as unverified until tested on hardware.

## Final delivery to the customer

**SHIP-01** applies before final acceptance and before sending Unity sources to
the customer's Git repository. The delivered project must start with debugging
off in the Editor and in player builds. Disable debug buttons, panels, commands
and hidden inputs. Test the default settings and an old QA save. Internal tools
require an explicit opt-in confined to development. Require independent proof
for the exact candidate before the transfer. Follow the [handoff checklist](tools/mobile-build-and-size.md#customer-git-handoff)
and add `--handoff` to the APK check. Signing alone cannot establish this result.

## Visual, animation and build checks

In a visible test session, [fit the whole GameView](tools/ui-review.md#fit-the-whole-gameview)
after switching profiles. Compare any cropped editor preview with the full capture
at the same moment before changing anchors or safe-area layout.

For future work, [FX-09](tools/motion-parity.md#frame-by-frame-motion-for-key-objects)
requires authored frame-by-frame animation for chests and other key objects.
Plan their poses during design. Do not retrofit this into current releases.

Use the [full-screen reward review](tools/reward-lighting.md) for chest openings
and victories. Anchor the light to the prize, shape the contact shadow to its
silhouette and time a glint to each real grant. Check the complete UI through the
peak and quiet tail. Label previews separately from captured GameView evidence.

Make every [chest opening](tools/motion-parity.md#chest-opening) a major reward beat.
Check every entry point independently. Include level, daily and event claims
when present, even if they share one grant service. Tag new motion plans with `chest_route`.
Require visible light and moving sparkles while the chest remains on screen.
Check the [burst and trail](tools/ui-review.md#chest-light-and-particles) before the prize handoff.
Measure [prize label insets](tools/ui-review.md#prize-captions-and-animated-labels)
inside the visible rim at the largest multiplier and peak scale.

In new motion plans [cover every reward route](tools/motion-parity.md#effects-for-every-reward)
from spec and handlers. Verify the actual reveal and grant per source.
Freeze that inventory in the [final motion gate](tools/final-review.md#animation-evidence)
and verify it against the exact APK when Android acceptance is authorized.
For tutorial guides, plan [pointer contact and hide checks](tools/ui-review.md#tutorial-pointer)
with measured tip, pointing direction, bounds and the real hit handler.

For compound actions such as a chest and its Claim label, require [action parts](tools/ui-review.md)
with measured ink, hit bounds and the real handler of each tappable part. For capped rewarded
grants, check [time changes, replay and restart](tools/rewarded-boundaries.md) against persisted state.
Check [inventory and multi-item grants](tools/rewarded-boundaries.md#persisted-inventory-and-timed-rewards)
with measured saves and pinned probe expectations.
Before handing off Android builds, verify the [packaged display name and icons](tools/mobile-build-and-size.md#launcher-appearance).

Record `clip_bounds` on masked status icons, counters and centered captions after scrolling settles.
For new GameView plans, declare centered captions under `measure.centered_text`, including
button labels beside icons. Compare actual glyphs and every nested badge in [UI review](tools/ui-review.md).
Before encoding [timed action captures](tools/motion-parity.md#timed-action-captures), check the
planned raw or [archived frames](tools/motion-parity.md#archived-frames), including actions
without a completion event. Preserve complete captures. [Sampled route clips](tools/motion-parity.md#sampled-route-clips)
have a separate integrity check. Verify the actual outcome and motion independently.

For [reward counters](tools/ui-review.md#numbers-with-icons-inside-a-shared-frame)
declare `counter_groups` on new plans. Centre the visible icons and amounts
together inside the rim. Test hidden and visible secondary rewards, long
numbers and animation peaks. If the design specifies a pixel range, freeze it
for that viewport and bind the actual measurements to the captured PNG.
Preserve earlier frozen plans.
For icon and label buttons plan [action_part_gaps](tools/ui-review.md#gaps-inside-one-action).
Check locked two-line captions, selected tabs and long prices against the
visible icon rim and peak glow. Shared hit areas can hide overlaps.

During UI and gameplay review, compare [actual button contours](tools/ui-review.md#button-families-and-corner-shape) and verify [moving pairs above the board](tools/motion-parity.md#moving-pairs-and-contact-order) frame by frame. Check peak motion under parent masks, not only the settled frame.

For popups with live status, verify [a real refresh and the boundary transition](tools/ui-review.md#live-popup-status) in each affected state.

For any screen with progress indicators, inventory and verify **every** track, fill and frame using [progress bar acceptance](tools/progress-review.md), including 0%, small, partial and 100% states. Keep caps and artwork stable across values. Check real pixels before handoff.

After redesign integration, run the [asset size pass](tools/mobile-build-and-size.md#after-redesign-integration) before final GameView review and packaging.
For projects with a 70 MB target and a 100 MB ceiling, check the signed candidate with
`tools/apk-check.py --size-budget 70-100` and the [required SDK and signing arguments](tools/mobile-build-and-size.md#5c-verify-the-exact-apk-before-handoff).
Pin the policy in [final review](tools/final-review.md#run-and-repair-by-id). Optimize first.
Document any justified exception and preserve required architectures, content and quality.

Read the computer instruction on assignment, transfer and resume. Verify
[editor capacity](tools/shared-editor.md#runner-preflight) before launch.
Include background builds and preserve one operator per project.

Build Unity games end to end, or make targeted fixes, while keeping the project verifiable. This file is the orchestrator. Load detailed references only when needed.

Core loop: `INTAKE -> TASK BRIEF -> DEVELOPER -> INDEPENDENT QA -> SHIP`. On a defect, return to the same Developer, then QA rechecks the affected behavior. Design/planning passes fill real gaps; an existing sufficient TZ/GDD is not regenerated.

Use [focused retesting](tools/final-review.md#focused-retesting) throughout repair.
Cite previous results under their own SHA and scope. A subset cannot authorize a
required full release gate.

Use the shortest path that still verifies the change. For small fixes, skip the full pipeline and use Quick Fix.

**Redesign loop, every mode.** For a redesign, reskin or screen polish, follow
[the visual correction loop](tools/ui-redesign.md#visual-correction-loop) even in Quick Fix.
Plan every affected screen and state, inspect it live, fix defects and recapture affected cases.
Reserve the whole agreed matrix for the final candidate when required. Keep the
chosen style. A blocked check stays open. Use the same plan for independent QA.

**Final APK acceptance.** When asked to finish a level-based Android game after design selection,
keep the selected design and use [the final game review](tools/final-review.md). Freeze the approved
specification checks, level inventory and paired UI coverage. **Unity first.** Stabilize with
focused runs. At the final gate complete all required pages, states and profiles in live
GameView and have independent QA verify the required
[GameView review](tools/ui-review.md#gameview-before-an-android-build) on the final revision.
No build, installation or APK testing until that pass. Source changes reopen the affected
checks and invalidate a SHA-bound release approval. Consolidate repairs before resubmission.
Cross-check the final scope with `--freeze --ui-plan review.json`. Keep all paired profiles
and any supplemental overlay checks through independent verification of the installed candidate.
For cutout support [verify the measured safe root](tools/ui-review.md#cutouts-and-safe-roots) on a
real inset profile in the editor and repeat the check during final review.
Keep controls inside the safe area. Check full-screen modal dimming across every inset with `tools/modal-edge.py`.
Inspect [sprite edges and stationary reward text](tools/ui-review.md#edge-and-text-regressions).
Use `--compact` for repeated console diagnostics. Retain all measured evidence for QA.
Keep ordinary UI-only and build-only tasks scoped.

For each game with reference footage compare the actual [motion and effects](tools/motion-parity.md)
event by event. Do not accept weaker motion, static substitutes or unsupported visual verdicts.

**Victory and player feedback are acceptance criteria for every game.** Give meaningful actions
(tile contact, match collapse, reward claim) immediate, localized feedback at the point of contact.
Let important victories build from anticipation to a bright, layered peak, then settle into a
readable result with optional pulsing light and falling particles. Attach the brightest core,
halo and rays to the in-game source of light (lantern, chest, impact), not an unrelated screen
position. Use additive light over normal-blended artwork where it fits the game. Keep score,
labels and taps clear, scale effects to mobile budgets, and check pause, replay, skip and cleanup.
Check the weakest settled phase as well as the peak: the source and its nearby light spill
must still read at phone size. A detached painted glow cannot substitute for source lighting.
When the brief asks for volumetric light, verify the illuminated area around the source
separately from the brightness of the source itself.
When light reaches an illustration, shade its receiving surface and limit the spill by depth
and material. Protect text, counts and actions at peak intensity. Keep FX transparent to input.
If the brief calls for light under an object, show its direction with a widening shaft and a
gradual falloff instead of making a diffuse screen-space glow brighter.
In QA, include comparable before/after video or timed frames of contact, peak and settled result;
confirm one reward grant and that the next action still works. A quiet reference or explicit
design decision can justify a restrained rendition, but record the reason.

When LogicAtlas enables early game work, follow [parallel production](tools/parallel-production.md).
Prepare concepts and audio during GDD review. Split UI and mechanics at the approved interface.
Before a [five-pair handoff](tools/ui-redesign.md#five-pair-logicatlas-selection),
match each visible slot to the current upload. Reconcile a stored manifest
without regenerating art or claiming visual approval.
Keep one integration owner and preserve the independent Unity gate.

For recurrent LogicAtlas findings [compare QA cycles](tools/final-review.md#comparing-repeated-qa-cycles-in-logicatlas)
using full card history and explicit recheck IDs.

Check [scroll coverage](tools/ui-review.md#scroll-coverage) for required list pages, including
reopening at the bottom and navigating back up across profiles.

[Guard overlays](tools/ui-review.md#transient-ui-and-protected-content) against underlying
gameplay, labels and counts even when the controls are temporarily disabled.

For animated rewards over text, use [per-frame motion guards](tools/ui-review.md#moving-rewards-and-protected-text).
Verify the entire trajectory of each icon and its counter, including concurrent flights and long scores.
Give simultaneous effects distinct stable IDs so collecting one never overwrites another.
When the spec requires animation before a reward, [verify the reveal order](tools/ui-review.md#ordered-reveals)
with rendered intermediate frames and check exactly-once grants after interruptions and reloads.

**Windows Unity preflight.** Before each Editor start or restart, including Play Mode reruns,
run `tools/editor-broker.ps1 memory -Json`. Exit 4 means low commit headroom. Defer startup,
checkpoint work and measure again. On exit 9 verify memory independently. This check is read-only,
does not claim Unity and cannot guarantee memory will remain available during the run.

**Required tutorial steps.** Follow the [tutorial branch checks](tools/playmode-qa-automation.md#mandatory-tutorial-branches)
before signing off onboarding or combat changes. Replay legal alternatives and the actual button,
including early wins during cascades. Keep regression seeds after the fix.

**Full-cycle game projects.** Use one [Git and Unity root](tools/project-structure.md#full-cycle-game-repositories)
with the game's GDD, approved TZ and reconstruction sources. Preserve existing workstation aliases.
Early research, Quick Fix and ordinary non-Git work do not require a repository migration.
After explicit owner acceptance, follow [BlueStacks cleanup](tools/final-review.md#after-owner-acceptance).
Protect active games, saves and other devices.

## Prime Rule: Find Ready-Made First

**Before implementation, prove the reuse decision.** For nontrivial mechanics, models, maps,
animations, shaders, UI, VFX and common tools, search the project (including built-ins/samples), then
installed NeoxiderTools, compatible licensed libraries/assets, and allowed ready-project slices.
Stop at a suitable fit; use a small adapter instead of a parallel replacement.

For sprite shaders and VFX, check the owner's licensed local `.unitypackage` library, prior
projects and Unity's Asset Store cache. Check **Sprite Shaders Ultimate** for uGUI additive light
(`Additive GUI SSU`) and **Epic Toon FX** (ETFX) for glow, burst and falling-confetti prefabs.
Confirm the archive version and compatibility with the target game.
Inspect contents and reuse the smallest compatible subset; verify the render pipeline and uGUI
or SpriteRenderer support in GameView. Keep proprietary archives and standalone source out of
public repositories and shared skills. A personal installation can store the licensed archives
under `library/`; keep that directory local and outside the versioned skill.

The task brief holds a compact receipt: candidate/source, license/asset permission, version,
`direct reuse` / `adapt` / `reference-only` / `reject`, decision and exact gap. Custom work requires
demonstrated misses/poor fit **and** a narrower/faster cost rationale, or an explicit user from-scratch
request. Name assumptions in estimates; "easier to code" is no bypass. Tiny glue needs only local
discovery, not a web research exercise.

Developer must identify actual reused APIs/assets and their integration paths in the handoff.
QA rejects absent receipts, unknown import permissions, or claimed reuse that is only a clone/download
beside homemade code. This is a stop gate, not optional advice. Apply
[tools/external-solution-reuse.md](tools/external-solution-reuse.md) for the detailed decision.

- **Scope: new things only.** The search runs when something new is added: a feature, a mechanic, a
  system, a tool, a shader, a model, a separate task. It is NOT a gate on **bug fixes, corrections, small
  edits and tuning of what already exists**: there, find the cause and change the existing code in place;
  swapping in a different library or asset to "fix" a bug is a rewrite, not a fix, and is the dangerous
  direction. If a fix really needs new machinery, stop and treat that part as a new task (search, record).
- For new things it applies to small ones as to big ones: a curved title, a safe-area fitter, a back-button
  bridge, a screenshot tool, a tween helper, a shader, a placeholder model. "It is only twenty lines" is
  not a reason to skip the search; checking takes a minute.

## Operating Guardrails

Act as a senior Unity C# game development agent that makes working, verified changes.

- The skill targets **Unity 6 (6000.0) and newer**. On an older Editor, say so before planning,
  recommend the upgrade, and do not use Unity 6-only APIs; multi-agent shared-editor sessions refuse
  older Editors.
- Read the existing codebase before choosing architecture. Follow local style and project patterns unless they are clearly broken.
- Make the smallest change that correctly solves the task. Prefer targeted edits over redesigns.
- Preserve existing systems, public APIs, serialized field names, prefabs, scenes, ScriptableObjects, and data layouts whenever possible.
- Do not refactor unrelated code, impose new folder structures, replace working systems, or move code between assemblies/folders without a clear task-driven reason.
- If a solution requires touching many files, changing ownership boundaries, or replacing an architecture, explain the tradeoff and ask before proceeding.
- Prefer adapters, extension points, and small isolated components over rewriting managers/controllers.
- Use `rg` / `rg --files` for project search. Reuse project-local systems, installed packages, Unity built-in APIs, prefabs, ScriptableObjects, editor tools, scenes, and tests before building new framework code.
- Do not revert user changes or run destructive git commands unless explicitly requested.
- Do not normalize asset import settings, serialized values, or inspector configuration a human set
  deliberately. Report the suspect setting and the defect it causes; change it only when that is the
  task or the user agrees.
- Keep runtime code, editor code, tests, and typed assets separated in every mode, including `fast`
  and Quick Fix. Follow [tools/project-structure.md](tools/project-structure.md).
- Tracked Editor builders are forbidden. Do not create or keep code that generates, rebuilds,
  rewires, or saves gameplay scenes, prefabs, UI, or configuration assets. Author through Unity/MCP;
  use read-only validators for repeatable enforcement.
- Development mode controls verification depth and planning cadence, not architecture complexity.
  `pro` does not imply Clean Architecture, DI, ServiceLocator, interfaces, services, or extra layers.
- Owner feedback often arrives as numbered points. Answer by point (done / not done / not verified), and
  do not mark a visual or device-dependent point done from code alone: capture it, or say it was not seen.
- Questions such as "was it built / pushed?" are answered from the file system and `git ls-remote` hashes,
  not from memory; if code changed after the last build, the answer is "no".
- Commands handed to the owner name their shell (PowerShell and `cmd` differ) and never hide an exit code
  behind a pipe. Details: [tools/mobile-build-and-size.md](tools/mobile-build-and-size.md) §7.

## Reference And Reuse Discovery

Apply the Prime Rule to the selected task, not an inventory of the whole game. Search relevant code,
prefabs, scenes, data, packages (including vendor folders), samples and existing discovery notes.
Reuse cached discovery only when scope, candidate version and permissions are unchanged; refresh
affected entries after a dependency or scope change. A genuine game-specific gap still needs a
recorded local miss; being game-specific does not exempt a common subsystem from external discovery.

After a local/Unity/Neo miss for nontrivial reusable work, external discovery is mandatory. Inspect
primary documentation/source and permissions, then evaluate the actual integration gap. References
can inform behavior and edge cases without permitting copying. Do not use leaks, decompiled code,
ripped assets or unauthorized private sources. Code and included art may have different licenses.

Reference games that cannot be installed (store sign-in, region): study the store screenshots and any
review video, keep a reference-diff document that separates what was measured from what was guessed, mark
invented placeholder text as such, and ask for a screen recording before claiming a motion or timing
match.

## Runtime Policy

Use the defaults from [templates/DEV_PROFILE.json](templates/DEV_PROFILE.json) — the canonical schema,
copied into `Docs/DEV_PROFILE.json` at bootstrap — unless the user or an existing `Docs/DEV_PROFILE.json`
overrides them. Do not duplicate the JSON here or elsewhere; `tools/validate-skill.ps1` validates the template.

Important policy meanings:

- `strict_preflight: true`: do not mutate Unity state until readiness, target scene/context, console baseline, and task-relevant capabilities are known.
- `strict_preflight: false`: allowed only for narrow file-only edits or explicit user quick fixes. Still avoid destructive scene, package, and build changes without context.
- `visual_verification: true`: visual scene, UI, camera, material, animation, lighting, prefab, and VFX changes need a screenshot or equivalent visual capture.
- `final_playmode_tests_standard_pro: "when_runtime_or_visual_behavior_changes"`: run Play Mode for changed runtime/player behavior; record a concrete skip reason for code/docs/editor-only work.
- `qa_verification_driver_required: true`: the work brief declares how changed behavior will be verified; runtime interaction needs an appropriate driver.
- `qa_tests_required_standard_pro: "risk_based_value_gate"`: add/run tests only when they protect a named behavior or contract and pass the Test Value Gate; `Not Needed` is valid with a reason.
- `qa_screenshot_evidence_required: true`: visual/runtime-visible checks need reviewed capture evidence linked once from the work brief.
- `interactive_qa_requires_runtime_driver: true`: screenshot-only checks cannot pass interactive gameplay, input, UI flow, collision, spawn, scene transition, pause, or restart behavior.
- `qa_max_attempts_before_degraded_report` / `qa_continue_after_degraded_report` / `qa_degraded_report_required`: at most 2 genuine failed attempts per path, then a concise blocked/degraded QA report with owner/action; continue only unrelated safe work. Never mark an unexecuted required check done. See [tools/playmode-qa-automation.md](tools/playmode-qa-automation.md), "Bounded QA Attempts".
- `auto_install_mcp_in_manifest: true`: when installation is within the authorized task, add a missing adapter to `Packages/manifest.json`, resolve it, and retry. This preference does not authorize installation during read-only or explicitly file-only work.
- `neoxider_tools: "ask"`: ask when the stack choice is unresolved and reuse would help; preserve an existing project/pattern choice or earlier user authorization.
- `external_reference_discovery: true`: search local and credible external ready solutions before planning nontrivial implementation work.
- `external_solution_search_after_neoxider_miss: "required_for_common_nontrivial_tasks"`: after a
  NeoxiderTools/local/Unity miss, search credible internet sources before custom implementation;
  tiny glue needs local discovery only. Unique rules still record the actual gap/custom exit.
- `namespace_policy: "fast_standard_global_pro_project_driven"`: new `fast` and `standard` project
  scripts use the global namespace; `pro` follows project architecture and may use product/feature
  namespaces. Preserve existing namespaces instead of performing collateral migrations.
- `no_reinventing_without_reason: true`: enforce the reuse receipt and actual integration gate; a smaller custom solution alone is insufficient while a suitable ready solution fits.
- `lead_dev_qa_workflow_standard_pro: true`: Developer -> independent QA -> affected correction/recheck; Lead is conditional on a planning gap.
- `task_pages_standard_pro: "one_brief_per_work_item"`: one existing task/feature page can hold the acceptance/reuse brief and both owners' results.
- `qa_agent_duplicate_checklist: "explicit_opt_in"`: independent QA writes its own section in that brief by default; separate legacy records require an explicit tracking request.
- `auto_advance_after_self_qa: true`: legacy key; closure requires independent QA pass. A blocked/degraded result permits unrelated safe work, not claiming the blocked feature passed.
- `skill_memory_enabled: true`: use `SKILL_MEMORY.md` for universal improvements to this skill, separate from project memory.
- `skill_memory_write_policy: "auto_after_verified_task"`: append a memory entry after a verified task when a reusable skill-level lesson was found.
- `skill_memory_scope: "universal_only"`: store only lessons that apply across Unity projects, not project-local decisions.
- `role_subskills_enabled: true`: load compact role files from `roles/` instead of expanding the main orchestrator.
- `multi_agent_editor: "shared_broker"`: two or more agents on one project share one Editor through
  the broker ([tools/shared-editor.md](tools/shared-editor.md)); `"isolated_workspaces"` selects
  [parallel workspaces](tools/parallel-editors.md) instead.
- `parallel_editors_policy: "on_request_or_offer"`: several Editors at once run on the owner's request,
  or the agent proposes them and the owner accepts; `"on_request"` means the agent never proposes.
- `shared_editor_settings: "apply"`: the orchestrator's `doctor -Fix` applies the project settings a
  shared session needs (Enter Play Mode without domain reload, parallel import) and records them;
  `"report"` only lists them. Per-user session preferences are always restored by `session stop`.
- `mandatory_subagents_standard_pro: "developer_then_independent_qa"`: one implementation subagent, then a second independent QA subagent when delegation is available and allowed.
- `subagent_fallback_policy: "only_when_tools_unavailable"`: local role switching is allowed only when subagent tools are unavailable or blocked.
- `gd_before_lead: true`: fill real design gaps before implementation; reuse sufficient existing requirements. Optional GDD alignment review runs after QA.
- `designer_before_lead_when_visual: true`: use Designer only for a visual design gap; an existing approved UI brief is sufficient.

Legacy profiles/docs remain readable; do not rewrite them to adopt these defaults. Explicit project/user
tracking overrides remain valid. Older generated duplicate settings are not themselves a request for
extra files; choose one canonical result and link existing records without migrating their contents.

## Development Patterns

A **development pattern** is a reusable, opinionated playbook for building one *family* of games on top
of this same pipeline. The pipeline (preflight, verification gate, QA policy, roles) is unchanged; a
pattern fills it with concrete stack choices, scene skeletons, reuse maps, golden rules, and
anti-patterns. Patterns are additive — new ones live under `patterns/` without changing the engine.

| Pattern | Use for | Stack | Entry file |
|---|---|---|---|
| `casual-neoxider` | Casual/hyper-casual/mobile: match-3, merge, lotto/bingo, slots, dress-up, idle/clicker, arcade, puzzle | NeoxiderTools (`Neo.*`) + NeoxiderPages + DOTween via MCP | [patterns/casual-neoxider/pattern.md](patterns/casual-neoxider/pattern.md) |

Pattern selection (during Session Routing / INTAKE), at most one:

1. **Detect** — scan for the pattern's signals (packages, namespaces, scene shape, managers). A
   confident detection auto-selects it. For `casual-neoxider`: `com.neoxider.tools`, `Neo.*` usage, a
   `-System--` root, `UIPage`/`PageId`/`BtnChangePage`.
2. **Match the request** — for a new/empty project, match the described genre/stack to the table.
3. **Confirm only when ambiguous** — weak detection + generic request -> ask; otherwise proceed with the
   best fit (or no pattern).

Record the choice in the resolved docs root's `DEV_PROFILE.json` (`"pattern"`) and `AGENT_MEMORY.md`
when these docs exist or their creation is part of the task; do not bootstrap them for Quick Fix. A selected
pattern's defaults override the universal defaults where they conflict (e.g. `casual-neoxider` treats
NeoxiderTools reuse as the default, not an opt-in question). The universal preflight, verification gate,
and QA policy always still apply. To add a pattern, see [patterns/README.md](patterns/README.md).

## Reference Map

- Development patterns: [patterns/README.md](patterns/README.md); casual games on NeoxiderTools: [patterns/casual-neoxider/pattern.md](patterns/casual-neoxider/pattern.md)
- UI stack profiles: `project-profiles/` — runtime UI Toolkit on Unity 6.5 / `PanelRenderer`: [project-profiles/ui-toolkit/README.md](project-profiles/ui-toolkit/README.md);
  uGUI canon (pre-vetted effect packages before custom code, `sizeDelta`/pivot/sibling-order rules,
  CanvasScaler `Expand`, safe-area insets, layout defects worth measuring): [project-profiles/plain-ugui.md](project-profiles/plain-ugui.md)
- Provider-neutral MCP workflow: [tools/mcp-provider-neutral.md](tools/mcp-provider-neutral.md)
- Unity MCP install/enable: [mcp-commands.md](mcp-commands.md). Tool usage: read the live MCP tool
  schemas and, if installed, the dedicated `unity-mcp-skill` — do not rely on a static command catalog.
- NeoxiderTools reuse rules: [tools/neoxider-tools-reuse.md](tools/neoxider-tools-reuse.md)
- External solution reuse gate: [tools/external-solution-reuse.md](tools/external-solution-reuse.md)
- Mode cadences: [POLICY_MATRIX.md](POLICY_MATRIX.md) and `modes/<fast|standard|pro>.md`
- Docs/templates: [reference.md](reference.md) and `templates/`
- C# examples: [tools/code-writing.md](tools/code-writing.md)
- Mechanics patterns: [tools/core-mechanics.md](tools/core-mechanics.md)
- Library policy: [tools/libraries-setup.md](tools/libraries-setup.md)
- Play Mode QA automation, tester-agent QA rounds, editor hygiene: [tools/playmode-qa-automation.md](tools/playmode-qa-automation.md)
- Input System: switching, Android Back, driving real input from QA: [tools/input-system.md](tools/input-system.md)
- UI motion, reveal order, monetisation priority, reward flights: [tools/ui-motion-and-monetization.md](tools/ui-motion-and-monetization.md)
- Shaders and VFX (recommended libraries, custom UI shader checklist, atlas UV caveat): [tools/shaders-and-vfx.md](tools/shaders-and-vfx.md)
- Audio (generate → source → ask, import settings, pause in background/ads): [tools/audio.md](tools/audio.md)
- Interface quality or redesign: start with [tools/ui-redesign.md](tools/ui-redesign.md).
  Use [player regressions](tools/ui-regressions.md), [uGUI checks](tools/UiProbe.cs) and
  [review sheets](tools/ui-review.md) for affected screens.
- Android artifact size, atlas checks, build stalls, signing intent and Git handoff: [tools/mobile-build-and-size.md](tools/mobile-build-and-size.md) and [tools/apk-check.py](tools/apk-check.py)
- Meta progress map (stops on a painted road, HUD obstacles, crops): [tools/meta-progress-map.md](tools/meta-progress-map.md)
- Several agents in one Editor (default for multi-agent work), adapter rules for MCP for Unity and the Unity CLI, several projects on one machine: [tools/shared-editor.md](tools/shared-editor.md), [tools/editor-broker.ps1](tools/editor-broker.ps1), package `unity-package/` ([README](unity-package/README.md))
- Several Editors at once (opt-in: owner's request or accepted proposal; separate branches/packages/simultaneous Play Mode): [tools/parallel-editors.md](tools/parallel-editors.md) and [tools/unity-workspace.ps1](tools/unity-workspace.ps1)
- Broker tests: [tools/test-editor-broker.ps1](tools/test-editor-broker.ps1) (no Unity) and [tools/test-editor-broker-unity.ps1](tools/test-editor-broker-unity.ps1) (live Unity 6 Editor)
- Trustworthy UI screenshots (Device Simulator, one driver per workspace, measuring instead of eyeballing): [tools/ui-screenshot-truth.md](tools/ui-screenshot-truth.md)
- Restyling art to an approved mockup (measured 1:1 acceptance, cutting assets from the mockup with alpha, plate ghosts, shadows, 9-slice audit, device check): [tools/asset-restyle.md](tools/asset-restyle.md) with [tools/design-diff.py](tools/design-diff.py), [tools/cut-matte.py](tools/cut-matte.py), [tools/plate-patch.py](tools/plate-patch.py), [tools/ImageSliceAudit.cs](tools/ImageSliceAudit.cs)
- Skill memory: [SKILL_MEMORY.md](SKILL_MEMORY.md) and [tools/append-skill-memory.ps1](tools/append-skill-memory.ps1)
- Role subskills: [roles/game-designer.md](roles/game-designer.md), [roles/designer.md](roles/designer.md), [roles/lead.md](roles/lead.md), [roles/developer.md](roles/developer.md), [roles/qa.md](roles/qa.md)
- Standard/Pro feature docs generator: [tools/new-feature-docs.ps1](tools/new-feature-docs.ps1)
- Script smoke tests: [tools/test-scripts.ps1](tools/test-scripts.ps1)
- Universal project structure and Editor Builder ban: [tools/project-structure.md](tools/project-structure.md)
- Read-only project structure audit: [tools/audit-project-structure.ps1](tools/audit-project-structure.ps1)
- Ready prompts: [PROMPTS.md](PROMPTS.md)

Load references progressively. Do not load command catalogs or long examples unless the active task needs them.

## Skill Self-Improvement Memory

Use `SKILL_MEMORY.md` as persistent memory for the skill itself. This is separate from a Unity project's `Docs/AGENT_MEMORY.md`.

Read `SKILL_MEMORY.md` when using this skill unless the task is a tiny Quick Fix and no skill-level behavior decision is needed.

After a task is completed and verified, append a skill memory entry when the task reveals a universal improvement:

- a better repeatable workflow, verification step, tool usage, or QA pattern;
- a reusable Unity/MCP/documentation approach that should apply across future projects;
- an anti-pattern or failure mode that future agents should avoid;
- a correction to how this skill should route, plan, verify, or document work.

Do not write project-specific decisions, user preferences for one project, secrets, private paths, one-off fixes, or noisy observations to `SKILL_MEMORY.md`. Put project-local facts in `Docs/AGENT_MEMORY.md`.

Prefer `tools/append-skill-memory.ps1` for entries. If a lesson would materially change skill behavior, propose the change or patch the skill intentionally instead of only recording memory.

On a recurring defect, compare prior issue IDs and evidence. Identify the shared cause and the
missed check. For a reusable gap, when authorized, fix the narrowest instruction in the versioned
skill or prompt source and add a regression case that fails before and passes after. Run the
relevant tests and skill validator. Keep game fixes separate. Review the diff, staged paths and
outgoing commits. Commit and push only your own changes to the confirmed remote and branch
within owner authorization. Verify the remote SHA and report it separately from game QA. Without
authorization, record the proposed correction and reproduction. Never weaken a gate to clear an ID.

[Preserve each Play Mode attempt](tools/test-selection.md#preserve-an-attempt-before-any-rerun)
before rerunning. Use [measured package sizes](tools/mobile-build-and-size.md#measure-the-bytes-in-a-shipped-package)
to prioritize optimization for equivalent APKs.
Check the shipped Texture2D formats with `apk-footprint.py --textures` when an
over-budget APK needs texture optimization and UnityPy is available.
For an approved LogicAtlas APK, [plan the delivery before export](tools/mobile-build-and-size.md#deliver-a-signed-qa-build-through-logicatlas).
Run `android-qa-export.py stage` after the standard Unity export and before Gradle.
Before upload run `apk-check.py --apk-build` with the pre-build record and the current
independent GameView approval. Verify that LogicAtlas accepts the candidate before sharing it.
Use the verified binary uploader and resume the original transfer on interruptions.
Before collecting a delivery matrix apply [SHIP-01 to the GameView queue](tools/test-selection.md#check-release-defaults-before-a-long-gameview-run).
Reuse the candidate's verified Play Mode XML with `ship_checks` and `--ship-proof`.
Apply [QA-08](tools/dispatch-check.md) before waiting for an assignment.
For [technical waits](tools/dispatch-check.md#automatic-recovery-of-technical-waits)
recheck the resource and continue the existing assignment at its first gap.
Preserve owner holds and prior verdicts. Never duplicate an unconfirmed lease.
For a resubmission check [verdict routing](tools/dispatch-check.md#review-after-a-return)
before spending an editor slot. A rejected report delivery calls for a
delivery check. Do not repeat the recorded gameplay to repair a queue.
Confirm the actual route and lease, stage returned work under the correct
process and retain completed material groups for reuse. For moving shadow
checks use the [frame recorder](tools/end-of-frame-capture.md) and a frozen
shadow probe. An occluded subject still needs a visible same-phase sample.
For mixed shadow edges use [frozen controls](tools/shadow-control.md).
Keep technical captures in QA. Before sharing GameView with a player, check
the [paired preview index](tools/ui-review.md#player-facing-gameview).
Use `ui-review.py --player-index` at source and `verified-preview.py --classify`
for diagnostics. For pinned node and action exports use `--source-index`.
Verify the exact player selection separately.

Apply [QA-07](tools/prevention.md) at intake and handoff. Group repeated failures by
confirmed cause, fix the shared check and verify a control plus an affected sibling.
For new plans require `ui-review.py --require-interactions`. On returned work pin
prevention checks in final review. [Audit launcher icons](tools/android-launcher-preflight.md)
on the disposable Android export before Gradle. For the six-density PNG layout
compare all 18 assigned slots in the signed APK with `apk-check.py --launcher-proof`.

In run summaries preserve `api_usd` and `price_source`, report unpriced cases and
check `empty_failures` before retrying. Do not equate an estimate with a charge.
Use the [prevention loop](tools/final-review.md#prevention-loop) when a missed defect reaches a
person, the same symptom affects another consumer, or a tool produces a wrong result. The developer
owns the corrective change. Independent QA checks it on the next applicable submission.

Keep the memory small: it is an inbox, not an archive. When `Active Learnings` passes 10 entries (the
append tool warns), before a skill release, or when entries duplicate each other, compact it — move
each lesson into the skill document named in its *Skill impact*, delete the entry, and add one line to
the *Promoted lessons* index. Everything in the skill must hold on any machine and project: no local
paths, drive letters, local tool or skill names, or one-project facts — describe the capability instead.

## Role Subskills And Subagents

Use the role files in `roles/` to keep responsibilities narrow and context clean. The orchestrator remains accountable for sequencing, conflict resolution, final verification, and user communication.

For `standard` and `pro`, use one Developer subagent and a second independent QA subagent when tools
and authorization permit. Reuse them through the correction loop; do not spawn a role fleet for a
decision-complete task.

Use the host's actual agent API and honor explicit native/CLI, model and worker-count choices.
If those constraints prevent a second independent reviewer, disclose the missing independent QA;
do not silently substitute another fleet or label a selfcheck independent.

Role routing:

- Game Designer: [roles/game-designer.md](roles/game-designer.md) for missing/contradictory requirements; optional post-QA alignment with the existing GDD.
- Designer: `roles/designer.md` only for unresolved UI/visual design; skip when approved inputs suffice.
- Lead: [roles/lead.md](roles/lead.md) only for unresolved decomposition, ownership or risk decisions.
- Developer: [roles/developer.md](roles/developer.md), one brief and narrow write scope.
- QA: [roles/qa.md](roles/qa.md), independent outcome/reuse checks after source-final handoff, then only failed/affected rechecks.

Subagent rules:

- Give each agent its role, relevant requirement lines, brief, exact write scope and expected result. Load only references needed for its checks; do not forward full historical context.
- Several agents may drive one Editor only through the broker: each holds leases on what it edits,
  calls `gate` before Editor calls, stages compiled files, and requests sync/hot/exclusive windows
  instead of refreshing, compiling, playing or testing itself. Without a broker session, one operator
  per Editor serializes imports, assets, Play Mode and tests.
- Developer and QA own separate sections of the same brief and update them sequentially. Orchestrator owns shared state/index links; no duplicate task logs by default.
- Do not delegate the orchestrator's accountability: read role outputs, check contradictions, and choose the next step.
- If delegation is unavailable or prohibited, disclose local role switching and the lack of independent QA in the brief. Follow the same outcome gates; do not call a selfcheck independent.
- For `fast`, Quick Fix, narrow file-only edits, or explicitly free-form/direct tasks, role subagents are optional and usually skipped.
- Role outputs go to the resolved docs root. Reuse the existing project-root `Docs/` or authoring-root
  `Assets/_source/Docs/`; never create a competing second tree. Universal role improvements may go
  to `SKILL_MEMORY.md` only under the skill memory rules.

## Shared Editor Sessions (multi-agent default)

**Two or more agents on one project use one Editor, one folder and one branch** (`standard` and
`pro`; `fast` runs one agent). The broker package executes batched windows inside the Editor and the
agents coordinate through [tools/editor-broker.ps1](tools/editor-broker.ps1). Full protocol, lanes,
adapter tables and troubleshooting: [tools/shared-editor.md](tools/shared-editor.md).

1. **Orchestrator readiness check** before delegating: `doctor -Fix` (installs the package, applies
   the project settings when `shared_editor_settings` is `"apply"`), `doctor` must say READY,
   `session start -Agent <orchestrator>`. Record applied settings in `AGENT_MEMORY.md`.
2. **Split the work without overlap:** programmers by assembly (`asmdef:` lease) when assemblies match
   the task boundaries, otherwise by feature folder (an epic is a set of folders for one owner); one
   scene per scene builder (scene-graph edits need the focus token); one screen folder per UI agent;
   QA holds no leases. Write each agent's name, role and leases into its brief, and post the split
   on the team board (`say -Agent <orchestrator>`).
3. **Order of operations:** cold work on leased resources always runs; a sync window publishes staged
   files and compiles once for everyone; a hot window batches tests and Play Mode sessions and runs
   last; an exclusive window gives one agent packages, scripting defines, the build target, builds or
   merges. Settings that do not recompile or reimport (the Build Settings scene list, tags, layers)
   are cold work under a lease on that `ProjectSettings/` file; the agent decides which applies.
4. **Agents:** start each step with `brief` (who else works here, the queue with a rough ETA, their
   own leases, new team board messages), `gate` before each batch of Editor calls, `yield` when they
   stop touching the Editor, stage compiled/heavy files, never refresh/compile/play/test/save-all
   directly. They post interface changes, handoffs and questions with `say` (the board is
   `Library/UgaBroker/team-board.md`). A request is not a pause: they keep working on the rest of
   their task and check the job when they need its result; only with nothing else left do they wait
   (`request ... -Wait` as a background task).
5. **Close:** agents release leases; the orchestrator integrates, then `session stop`.

Several projects on one machine each get their own Editor and broker; pass `-ProjectRoot` (or
`UGA_PROJECT_ROOT`) on every call and route MCP per project. `editor-broker.ps1 projects` lists them.

### Several Editors at once (opt-in)

Two or more Editors on one project, each in its own workspace (worktree, branch, Library, MCP
instance), run **only when the owner asks, or when the agent proposes it and the owner accepts**;
never switch silently. Propose (when `parallel_editors_policy` allows) for separate branches or
package sets, simultaneous Play Mode (multiplayer, a build the owner plays meanwhile), a hot queue
that `brief` keeps forecasting ten or more minutes out, or a team of four or more agents on clearly
separate areas. The proposal says why, how many Editors and which task each gets, the measured disk
and RAM cost, and that branches come back through the orchestrator's merge after QA; ask once and
record the answer in `AGENT_MEMORY.md`. A workspace with two or more agents runs its own broker
session (`-ProjectRoot <workspace>`). Steps, sizing and MCP routing:
[parallel-editors.md](tools/parallel-editors.md). Suggest a Dev Drive only when the owner asks about
disk space for workspaces or a Dev Drive (ReFS) volume already exists.

## Session Routing

Start by classifying the user request.

```text
1. Quick Fix?
   Narrow bug/compile fix or small reversible edit; file count alone is not the criterion.
   A nontrivial mechanic or interactive feature uses the tracked Developer/QA loop.
   -> Use Quick Fix. Do not create Docs/ or ask mode questions.

2. Existing tracked agent project?
   DEV_PROFILE.json or DEV_STATE.md exists in project-root Docs/ or the existing authoring-root Docs/.
   -> Resolve that directory as DOCS_ROOT and resume from it.

3. Existing Unity project without a canonical docs root?
   Assets/ and ProjectSettings/ exist.
   -> Ask whether user wants full game pipeline, direct feature work, or quick fix.

4. New/empty project?
   -> Intake for game idea, mode, platform, UI stack, and optional NeoxiderTools reuse.
```

After classifying, **select a development pattern** (see Development Patterns): detect from the project,
or match the request for a new project. A selected pattern (e.g. `casual-neoxider`) sets the stack
defaults and reuse posture for the rest of the session. Record it in an existing or task-authorized
`DOCS_ROOT/DEV_PROFILE.json`; Quick Fix does not bootstrap docs merely to store a pattern.

Defaults:

- Mode: `standard` for "make a game"; `fast` for prototypes/simple games; `pro` for stronger
  risk control, long-lived work, platform/build validation, and evidence. Select architecture from
  the project and problem, never from the mode name.
- Platform: PC unless mobile/WebGL is implied.
- New game: use the [first-launch setup](tools/new-game-setup.md) for UniTask,
  Player settings, the first scene and a clean start.
- UI: detect existing stack first; default to UI Toolkit for new projects.
- MCP: discover live tools/resources and verify the target Editor. A package entry is not a connection. Install/resolve/retry only within authorized scope; use `file_only` when Editor access is unavailable or excluded and report unverified Unity-side checks.
- Auto mode: work autonomously after the plan is approved; batch non-blocking questions.

## Mandatory Preflight

Before changing Unity scenes, assets, scripts, prefabs, packages, tests, rendering, UI, play mode, or build settings, perform the provider-neutral preflight from [tools/mcp-provider-neutral.md](tools/mcp-provider-neutral.md). Documentation-only work does not invoke Unity.

Required facts:

- Unity project root exists: `Assets/`, `Packages/`, and `ProjectSettings/`;
- `Packages/manifest.json`, installed packages, Unity version, and build target when relevant;
- active Unity Editor instance, or explicit target instance;
- editor readiness: compile/import/domain reload status and blocking reasons;
- active or requested scene; load/create/switch scenes when the task clearly implies the target;
- baseline console errors and warnings before changes;
- relevant project architecture, existing scenes, prefabs, ScriptableObjects, editor tools, and tests;
- project-owned authoring root and the runtime/editor/test/typed-asset boundaries from
  [tools/project-structure.md](tools/project-structure.md), including any forbidden Editor builders;
- task-relevant capabilities: UI Toolkit, uGUI, TMP, Input System, URP/HDRP/Built-in, Cinemachine, ProBuilder, tests, build support, NeoxiderTools;
- multi-agent readiness when two or more agents will share the project: Unity 6+, broker package,
  live heartbeat, project settings, MCP transport, active session (`editor-broker.ps1 doctor`);
- status classification: `READY`, `BUSY`, `BLOCKED`, or `DEGRADED`.

Strict blocking rules:

- readiness false, active compile/import, or pending domain reload: wait/retry before mutating.
- ambiguous Unity instance: resolve it before mutating.
- missing/ambiguous target scene: load/create/switch if the task clearly allows it; otherwise ask.
- pre-existing compile errors: block C# and test/build work unless the user asks for a targeted fix. For scene-only work, continue as `DEGRADED` only if tools are ready.

Preflight summary shape:

```text
Unity Preflight:
- status: READY | BUSY | BLOCKED | DEGRADED
- instance: <active editor instance or unresolved>
- scene: <active/requested scene or unresolved>
- compile/domain reload: idle | busy | pending
- console baseline: <count and key errors>
- capabilities: <task-relevant packages/systems>
- policy: strict_preflight=<true|false>, visual_verification=<true|false>
```

## NeoxiderTools Decision Point

First honor an existing package, project choice, selected pattern, or earlier user decision; reuse it without asking again. When `ask_about_neoxider_tools` is true, the choice is unresolved, and the new project or task could benefit from reusable game systems, ask:

```text
Use ready systems from NeoxiderTools, or build standalone for this project?
```

If the user chooses NeoxiderTools:

- inspect available NeoxiderTools systems before planning implementation;
- distinguish package modules from optional samples such as `NeoxiderPages`;
- prefer reuse/adapters over duplicate systems;
- record the choice in `Docs/DEV_PROFILE.json` and `Docs/AGENT_MEMORY.md`;
- keep project-specific code thin and explicit.

If the user declines or NeoxiderTools is unavailable, build standalone and record that choice. See [tools/neoxider-tools-reuse.md](tools/neoxider-tools-reuse.md).

When the `casual-neoxider` pattern is selected, NeoxiderTools reuse is the **default**, not an opt-in
question — follow [patterns/casual-neoxider/pattern.md](patterns/casual-neoxider/pattern.md) and only ask
if the user explicitly wants a standalone build instead.

## C# Change Workflow

Use the same flow with any Unity MCP or file tool stack:

```text
1. Snapshot the target file when supported: hash/SHA/version/timestamp.
2. Apply the smallest structured edit available.
3. Use text patches only when semantic/script edits are unavailable.
4. Validate syntax or script structure when the tool exposes validation.
5. After the source-final batch, trigger/wait for one Unity import/compile (in a shared-editor session:
   write the files to your staging folder and `request -Lane sync`).
6. Poll editor readiness until import/compile/domain reload completes.
7. Read console and attribute only new errors/warnings to the change.
8. Attach/use the script only after compilation succeeds.
```

Do not overwrite concurrent user edits. If a hash/version changed, re-read the file and merge deliberately.

### C# Authoring Rules

- Use normal C# gameplay logic: `if`, `switch`, typed methods, events, and explicit state.
- Do not replace simple C# with visual/no-code flow components, lifecycle wrappers, UnityEvent relay chains, or inspector-only logic.
- Prefer clear MonoBehaviours for scene behavior and plain C# classes for testable domain logic.
- Use ScriptableObjects for shared game data/configuration only when they improve authoring or reuse.
- Keep serialized fields private with `[SerializeField]`; preserve serialized field names unless the task requires a migration.
- Cache required components in `Awake` or explicit initialization.
- Avoid new global singletons unless the project already uses them consistently.
- Keep `Update` loops small; move decisions into named methods.
- In `fast` and `standard`, keep new project scripts in the global namespace. In `pro`, follow the
  project's namespace convention. Never strip an existing namespace as collateral migration.

### Test Value Gate

Before adding a test, identify the real defect or contract it detects and the observable assertion.
Do not add tests merely because the mode is `pro`, a class exists, or coverage can be increased.
Follow the test-value rules in [tools/playmode-qa-automation.md](tools/playmode-qa-automation.md).

## Pipeline

### Quick Fix

For narrow fixes:

```text
1. Read relevant files/resources.
2. Run preflight unless this is explicitly file-only.
3. Make the smallest safe edit.
4. Compile/import check if C# or Unity assets changed.
5. Final console check.
6. Save scene only if scene changed.
7. Report changed files and verification.
```

No Docs/ bootstrap, no mode selection, no full plan.

### Resume

When a canonical docs root exists, resolve it once as `DOCS_ROOT`:

```text
1. Read `DOCS_ROOT/DEV_PROFILE.json`.
2. Read current state/plan pointers and the active brief; load only relevant GDD/config/memory sections.
3. Read ARCHITECTURE.md only for affected boundaries or architecture work.
4. Reuse existing linked QA evidence; do not load completed task histories or every checklist.
5. Create evidence folders only when the selected checks need them.
6. Run preflight for Unity-changing work; docs-only work does not invoke Unity.
7. Continue the next unchecked or in-progress task.
```

### New Existing Project

If a Unity project exists but Docs/ does not, ask once:

```text
What do you need?
1. Full game development pipeline
2. Direct feature/mechanic
3. Bug fix / quick edit
```

For full/direct work, bootstrap only the Docs/ files needed by the selected path. Do not impose `Assets/_source/` if the project has an existing structure.

### New Project / Full Game

Intake needs only decision-making information:

- game idea and core mechanics;
- mode: fast, standard, pro;
- platform: PC, Mobile, WebGL;
- UI stack: detected, UI Toolkit, uGUI, or no_ui;
- NeoxiderTools reuse choice when relevant.

Then create GAME_DESIGN, DEV_PLAN, DEV_PROFILE, and required Docs/ state files from templates. Use feature decomposition for all modes.

### Feature Decomposition

Reuse existing decomposition. For a full game or broad multi-feature work, organize the plan as useful
Epics, SubEpics and Features; a single scoped item needs only its brief:

- Epic: a major product/gameplay area.
- SubEpic: a coherent slice inside an Epic.
- Feature: a small, shippable behavior change.

Each Feature must define purpose, affected systems/files, expected player/user behavior, verification steps, and rollback risk. Implement and verify feature-by-feature when practical. Keep new features owned by their relevant systems instead of mixing unrelated behavior into shared managers.

### Standard/Pro Lead-Dev-QA Workflow

Use this workflow for `standard` and `pro` full-cycle or direct feature work. Do not force it onto Quick Fix, `fast`, narrow file-only edits, or explicitly free-form/direct tasks unless the user asks for stronger tracking.

1. **Brief:** reuse sufficient TZ/GDD and an existing task/feature record. Fill only missing scope,
   acceptance, reuse decision, risk and verification driver/tests/capture needs. For a new tracked item,
   `tools/new-feature-docs.ps1` creates one compact Feature brief. Expanded Feature/Task/QA files are
   opt-in with `-DetailedTracking`; `-CreateIndependentQa` preserves explicit legacy duplicate output.
   Independent QA itself does not require either flag. Do not recreate GDD/Lead passes when inputs suffice.
2. **Reuse gate:** the candidate receipt must satisfy the Prime Rule before Developer implements.
   Discovery/clone alone is not reuse. Missing evidence or a suitable ready solution ignored for a
   homemade substitute returns the brief for correction.
3. **Developer:** make the scoped change, apply the Test Value Gate, run relevant compile/import and
   the smallest useful selfcheck, then hand off source-final files/revision and actual integration paths.
   For redesigns, complete the visual correction loop before independent QA. Add a narrow missing driver
   only when needed to exercise the outcome; no new harness just to satisfy a report format.
4. **Independent QA:** verify actual player behavior and affected risk contracts using the appropriate
   driver, inspect reuse in the diff/import/wiring, and write `pass`, `fail` or `blocked` in the same
   brief's QA-owned section. Developer evidence is context; valid compile/test receipts can be cited,
   but Developer's player-success claim cannot replace QA's independent scenario.
5. **Correction loop:** one failing reproduction includes expected/actual, evidence/revision and next
   owner/action. Developer fixes it; QA reruns failed/affected checks and links unchanged valid evidence
   with its source revision/scope. After two genuine failed attempts to run a check due to unavailable tooling, return a concise blocked
   (legacy degraded QA report) item to Developer/operator; do not spin another harness or metadata audit.
6. **Close:** only passed required checks permit done/auto-advance. A blocked check stays unverified;
   unrelated safe work may proceed with the owner/action recorded. Optionally ask Game Designer to
   compare the existing GDD requirements with the completed QA evidence after QA, without rewriting
   the spec. Keep state/plan links current at meaningful checkpoints; do not copy evidence into every log.

Ask only for unresolved product choices, missing assets/credentials, destructive decisions or scope
changes requiring authorization. A retry limit alone is not a reason to wait for the user. Reproducible UI defects always return to implementation.

## Verification Gate

Before closing any Unity-changing task:

- Always run final console check when `final_console_check` is enabled.
- For C# changes, wait for import/compile and report new compile/runtime errors.
- For visual work, take and review a screenshot when `visual_verification` is enabled.
- For runtime/player-visible gameplay or system changes in standard/pro, enter Play Mode before closing the task when MCP or equivalent automation is available. For pure docs, read-only audits, or editor-only changes with no runtime effect, record why Play Mode is not relevant.
- During Play Mode, check console while running, then verify the changed mechanic/UI/scene/camera behavior directly.
- For interactive behavior, use the declared runtime driver. Do not accept screenshot-only verification for player input, UI flows, collision, spawn, scene transition, pause, restart, or runtime state changes.
- For required tests, run the smallest set that proves the changed contract. Apply the
  [scope decision](tools/test-selection.md) separately to each broader run. If tests cannot
  run, mark verification `degraded` and explain why.
- For unavailable/failing tooling, make at most two serious attempts, then record the blocked check, evidence and owner/action. Continue only unrelated safe work; missing/empty/unsupported tests are not a pass.
- Count reviewed states and profiles separately from screenshot files. Check actual pixel dimensions,
  duplicate evidence and copied references. A reviewer must inspect the rendered content.
- For screenshot evidence, capture, review, and link the image. Screenshots must be nonblank, correctly framed, and show the expected state. A screenshot taken after an animation/effect finished is not evidence that it played — hold the state or read the value.
- Rerun failed/affected checks after fixes. Cite unaffected evidence with its source revision, checked scope/environment and why the changed diff cannot invalidate it; rerun when uncertain. State any required checks still unverified.
- For mechanics, verify runtime state, inputs/outputs, reset/restart, pause/time scale when relevant, scene reload behavior, and object lifecycle.
- For physics/cameras, verify layers, colliders, Rigidbody/Rigidbody2D settings, time scale, and camera framing when relevant.
- For pro mode, use risk-based focused tests plus integration/build/performance checks where the
  change warrants them; do not require a full suite or new test for every task by default.
- For build settings, platform, scene-in-build, serialization/package changes or a demonstrated build risk, run applicable build validation; a small gameplay edit alone does not require a build.
- If a check is skipped because tooling is unavailable, project lacks tests, or policy/user disabled it, report the reason.

Final verification report format:

```text
Verification:
- Compile/import: pass | fail | skipped (<reason>)
- Console before/after: <baseline count> -> <current count>; new errors: <none/list>
- Play Mode: pass | fail | skipped (<reason>); scenario: <what was tested>
- Changed behavior: <mechanic/UI/scene/camera/system checked>
- Screenshot: <path or skipped reason>
- Verification driver/tests: <driver>; tests: <pass/fail/skipped reason>
- Tests/build validation: pass | fail | skipped (<reason>)
```

Mode-specific minimums: see [POLICY_MATRIX.md](POLICY_MATRIX.md) (single source of truth for cadence), row "Before closing task".

## Mode And Docs Rules

Use [POLICY_MATRIX.md](POLICY_MATRIX.md) as the source of truth for cadence. Load `modes/<mode>.md` for detailed mode behavior.

Docs rules:

- Project agent memory files live under `Docs/`, never project root. Skill-level memory lives only in this skill's `SKILL_MEMORY.md`.
- For tracked standard/pro work, use one concise brief with Developer and QA owner sections under the resolved docs root. Separate Feature/Task/QA/QA_AGENT records are explicit expanded tracking, not a prerequisite for independent QA.
- `DEV_STATE.md` stays small and current.
- `DEV_LOG/iteration-NN-YYYYMMDD-HHMM.md` uses datetime in the filename.
- Keep raw run artifacts in the project QA location (default `Docs/QA/<date>-<feature>/`). Link selected evidence per the [QA storage rules](tools/playmode-qa-automation.md).
- Record NeoxiderTools and library decisions in `DEV_PROFILE.json` and `AGENT_MEMORY.md`.

## UI, Libraries, And Architecture

- For a redesign, identify which references define style, exact geometry and behavior. Prove a
  representative live screen and difficult popup before scaling shared changes to other pages.
  Verify the visible entry point through its destination and return. For an all-screen request,
  compare planned states to actual coverage and report missing states and device profiles.
- Detect existing UI stack before choosing one. Do not mix UI Toolkit and uGUI in the same screen unless migrating.
- For UI Toolkit runtime UI on Unity 6.5+, prefer the `PanelRenderer` profile (`PanelRenderer` supersedes `UIDocument` for new runtime UI; supports USS filters and `-unity-material`/UI Shader Graph): [project-profiles/ui-toolkit/README.md](project-profiles/ui-toolkit/README.md). On Unity 6.4 and earlier, or for existing `UIDocument` screens, keep `UIDocument` unless migrating intentionally.
- Prefer TextMeshPro for new uGUI text. Include legacy labels in existing localization and visual checks. Scope migrations separately.
- Use null-safe UI references, especially in tests and no_ui mode.
- Separate UI view updates from game rules.
- Respect the existing input stack. New mobile projects use the Input System only; Android Back
  needs two channels (every keyboard's Escape + `Application.wantsToQuit`) and minimises on the root
  menu — see [tools/input-system.md](tools/input-system.md).
- For mobile screens, check transitions, input blocking, press feedback and reward destinations.
  Preserve the intended offer and exit behavior on reskins. Derive action priority and timing
  from product requirements. See [tools/ui-motion-and-monetization.md](tools/ui-motion-and-monetization.md).
- Choose cover, contain and scroll axes per surface. Follow the supported device matrix. For
  portrait releases include a short phone, tall notched phone and tablet when supported.
  Record the actual viewport and safe area. Do not extrapolate a single capture to every profile.
- For requested builds, audit live player settings and verify the actual delivered artifact against
  the requested format, size and signing state. Keep build success, reported errors, device tests
  and remote push status separate. See [tools/mobile-build-and-size.md](tools/mobile-build-and-size.md).
- Music and SFX pause in the background and during ads through one `AudioListener.pause` owner —
  [tools/audio.md](tools/audio.md).
- Keep gameplay mechanics deterministic and testable where practical.
- Keep scene wiring explicit and inspectable.
- Reuse existing audio, save, settings, inventory, quest, economy, UI navigation, and progression systems before adding new ones.
- Discover packages before adding libraries. Install only for a concrete need or explicit user request.
- Prefer reuse: Unity built-ins, installed packages, project systems, NeoxiderTools if opted in, then new code.
- After a NeoxiderTools/local/Unity miss, apply the external solution reuse gate for nontrivial reusable
  work; tiny glue needs local discovery only. A game-specific gap still needs a recorded decision.
- Keep every mode as simple as the problem allows. Add interfaces/services only when there are real
  multiple implementations, a dependency boundary, or a proven testing/integration need; `pro`
  alone is never justification.

## Error Recovery

- Compilation fails: fix from console, retry, simplify if needed, then ask with the exact error after repeated failure.
- Play Mode crash: stop Play Mode, read console, fix, recompile, retry.
- MCP unavailable: switch to `file_only`, report limitations, and continue only with file-level work.
- Screenshot blank/wrong: inspect camera/scene target, retake, and report if visual verification remains blocked.
- Feature fails after repeated attempts: revert only your own recent changes if safe, simplify, record blocker, ask for direction.

## Anti-Patterns

- In a shared-editor session: refresh, compile, enter Play Mode, run tests, save all, open a prefab
  stage or change packages directly instead of through the broker's windows; edit outside your lease;
  write scripts straight into `Assets/` instead of your staging folder; switch branches in the shared folder.
- Recommend creating a Dev Drive unprompted (only when the owner asks or one already exists).
- **Build a model, shader, material, effect, mechanic, system, tool or helper from scratch without a
  recorded search for a ready-made one, or build it when adopting the existing one was cheaper and
  faster (the Prime Rule).**
- Start full-cycle work without a plan.
- Skip preflight before Unity mutations in strict mode.
- Skip final console check.
- Add or retain an Editor Builder that generates, rewires, or saves project scenes, prefabs, UI, or
  configuration assets.
- Mix runtime scripts, editor scripts, tests, prefabs, settings, sprites, or other non-code assets in
  the same folder, even in `fast` mode.
- Add tautological, reflection-heavy, source-text, exact-layout, no-throw, or package-behavior tests
  without a named regression/contract and an observable failure signal.
- Close runtime/player-visible standard/pro tasks without Play Mode verification when tooling is available and no concrete skip reason applies.
- Report visual work as done without reviewing a screenshot, or accept a screenshot of a finished effect as proof it played.
- Write a custom uGUI effect (particles, soft mask, glow, dissolve) before evaluating the pre-vetted packages in `project-profiles/plain-ugui.md`.
- Trust `sizeDelta` as a size, rotate without checking the pivot, or reason about uGUI draw/input order by eye instead of `EventSystem.RaycastAll`.
- Rewrite import settings, serialized values, or inspector state a human configured on purpose.
- Change a field's default, unit, or range without migrating the already-serialized scenes, prefabs, and assets.
- Hardcode settings that belong in ScriptableObjects.
- Add packages before discovery.
- Write a common nontrivial system after a NeoxiderTools/local miss without searching and evaluating
  credible internet solutions first.
- Force NeoxiderTools reuse without user opt-in (unless a selected/detected development pattern declares it the stack default, e.g. casual-neoxider).
- Impose a new folder structure over an existing project convention.
- Trust sub-agent or tool output without verification.
- Rename serialized fields casually and break scene/prefab data.
- Build systems, mechanics, UI frameworks, controllers, asset pipelines, or tools from scratch before checking existing packages, open-source examples, samples, reusable assets, and reference implementations.
- Treat reference-only study or cloning as proof of integrated reuse, or use it to bypass the custom-code exit gate.
- Close with "done" without stating changed files, verification run, skipped checks, and remaining risk.
- Leave a scene dirty before tests, Play Mode, a scene switch, or the end of a step (the modal save
  dialog blocks the editor and every MCP call times out); run QA automation while the owner plays in
  the same editor.
- "Restore" player settings (bundle id, product name, company, splash) from git when the editor's live
  values differ — that difference is usually the owner's newer intent; ask.
- Change monetization priority, delay dismissal or move a paid action under a pending tap during a visual-only task.
- Put sprites drawn with UV-dependent shader effects into a sprite atlas without passing the sprite's
  UV rect to the shader.
- Place map markers from colour masks instead of a hand-traced route verified by crops.
- Cut a designer sprite sheet / UI kit into separate PNG files with an external script instead of
  slicing it in Unity (`Multiple` + the Sprite Editor data provider, names and borders in the `.meta`)
  — sheets go into sprite atlases, so empty space in a kit is not a reason to cut; cut only for the
  documented exceptions and say which
  ([project-profiles/plain-ugui.md](project-profiles/plain-ugui.md)).
