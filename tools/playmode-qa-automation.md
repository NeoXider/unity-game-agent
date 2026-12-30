# Play Mode QA Automation

Start with [scope and test authoring](test-selection.md). Play Mode tests,
GameView routes and recordings have independent costs. Choose each explicitly.
Keep a focused reproduction separate from a broad acceptance queue.

Read the sections needed for the task's driver, evidence and retry decision. A Play Mode launch plus
screenshot cannot pass interaction: drive the action through a test/scenario/input/UI path and observe
the result, or record actual human verification. Unexecuted required checks stay blocked.

## Verification Ladder

Select the smallest practical driver that proves the contract; these are capabilities, not a ladder
to climb for every task. Reuse existing drivers before adding a narrow missing seam.

| Level | Driver | Use for | Pass requires |
|---|---|---|---|
| 0 | `CompileConsole` | file-only/script sanity | compile/import complete and no new console errors |
| 1 | `PassivePlayMode` | lifecycle, startup, passive scene checks | Play Mode enters, console checked during/after |
| 2 | `ScreenshotOnly` | static visual/layout checks | screenshot reviewed by vision/agent; not enough for interactive mechanics |
| 3 | `EditModeTest` | pure logic | nonempty expected test selection runs and assertions prove the contract |
| 4 | `PlayModeTest` | runtime behavior | nonempty expected selection drives the changed runtime contract |
| 5 | `ScenarioRunner` | multi-step gameplay/UI flows | runner drives steps, asserts state, captures evidence |
| 6 | `InputInjection` | player controls/clicks | input/UI events are simulated and asserted |
| 7 | `BuildOrBrowserE2E` | WebGL/build/platform flows | built target or browser flow is exercised |
| 8 | `ManualOnly` | truly unautomatable checks | actual human verification recorded; otherwise blocked/degraded |

## Mandatory tutorial branches

Use the project's existing gameplay driver and Test Runner. First list the interactions the player must complete and the earliest action that could end the tutorial. When the rule requires using an ability, showing the prompt or filling the meter does not count as using it.

1. Reproduce the first real input from the saved starting seed. From that position enumerate legal next inputs in the engine, including swaps outside the suggested path when they are enabled. Restore identical board, inventory, progress and RNG state between attempts. For a finite small branch set test every member and assert that the set of tested IDs equals the legal set. For larger spaces record coverage and the untested boundary.
2. Check terminal ordering on each branch. Include excess damage, a full meter during a cascade, a bonus move, an opponent turn and a restart at the decision point. Assert that an early win, defeat or automatic transition cannot skip a required interaction. If the design allows an early exit, cite that decision.
3. On the real screen replay the failing inputs. Raycast the illuminated button, activate it, change or cancel a target when supported, commit a valid target and verify the effect and charge consumption exactly once. Continue through the result, reward and next playable level. Test ordinary levels separately so the tutorial fix cannot change normal victory ordering.
4. Save the initial failing seed, input coordinates, pre/post values, state sequence, full source revision and failing test. Keep that case in the project regression suite. Independent QA repeats the original inputs and the complete branch set on the corrected revision. A different seed, extra enemy health or direct calls to the ability handler cannot demonstrate that the real blocked path works.

For a difficulty target, report actual first attempts separately from deterministic solver wins. Freeze the AI strategy and training seeds before tuning the config. Evaluate on separate seeds with all unlocked choices and include failures, retries and boss groups. Record which observations still require a human playtest.

## Waiting for a shared editor

On Windows run `tools/editor-broker.ps1 memory -Json` before each launch. Wait below 4 GiB of available commit even if physical memory is free. Recheck after unrelated builds terminate. On a lost session, verify the recorded launcher and Editor are gone before allowing a retry. Preserve test XML, logs and the last clean revision. Never delete ownership records to clear a wait.

Identify the owner of the actual interactive editor by project path, the project lock and the assigned machine lease. Background batch jobs and import workers of unrelated projects can consume memory. Their process names alone do not identify an interactive editor. Respect explicit exclusivity rules, check resource headroom, and never close or take control of unrelated processes. While waiting, run independent offline checks or prepare the case inventory. Record the blocking handle, time and next action instead of repeatedly polling all processes by name.

## Required Task Decisions

The canonical work brief declares only relevant checks once:

- `Verification Driver`: one or more ladder drivers.
- `Tests Required`: `EditMode`, `PlayMode`, `Both`, or `Not Needed`.
- `Screenshot Required`: `yes`, `no`, or `on-failure`.
- `Automation Gap`: `none` or the missing hook/test/driver and owner/action.

If a feature requires player input, UI clicks, collision, spawning, scene transitions, pause, restart, or runtime state changes, `ScreenshotOnly` is not sufficient.

## Test Value Gate

Write a test only when all answers are concrete:

1. What player-facing behavior, domain invariant, serialization contract, or previously observed
   defect can regress?
2. What production action is exercised?
3. What observable output/state proves success without repeating the production algorithm?
4. Why is this cheaper and more stable than a focused Play Mode scenario, validator, compile check,
   screenshot measurement, or manual inspection?

If these cannot be answered, set `Tests Required: Not Needed` and use the appropriate verification
driver. `pro` increases evidence quality; it does not create a test quota.

Valuable tests commonly cover deterministic rules, money/reward idempotency, save/reload recovery,
state transitions, platform input, destructive regressions, and critical scene wiring.

Reject or consolidate tests that only:

- assert a class, private field, method name, folder, or default constant exists;
- use reflection to drive private implementation when a public behavior can be exercised;
- assert `DoesNotThrow`, non-null references, or exact serialized values without a meaningful outcome;
- duplicate the same contract across model, service, presenter, scene, and end-to-end fixtures;
- mirror the production algorithm as the expected-value oracle;
- test Unity, a third-party package, or framework behavior owned outside the project;
- scan source text/YAML as a Unity test when a read-only audit script can enforce the rule faster;
- lock exact RectTransform coordinates, object names, or visual composition as a substitute for
  measured multi-resolution visual QA;
- invoke an Editor builder, save/reload a user's open scene, write prefabs/assets, or otherwise mutate
  project content during a test.

Structural hygiene belongs in a read-only project audit/CI script. Visual composition belongs in
measured screenshots or a narrow invariant test (safe-area containment, no overlap, required sprite
assigned), not hundreds of pixel-lock assertions.

## Developer Responsibilities

When tests or automation pass the Test Value Gate, Developer adds the smallest seam needed:

- Existing public APIs, deterministic seed, focused fake, test prefab/scene, scenario runner, or input
  seam. Do not add an interface/service solely to make a low-value test possible.
- EditMode tests for pure logic.
- PlayMode tests for scene/runtime behavior.
- Scenario runner or custom MCP tool for multi-step flows when PlayMode tests are awkward but runtime driving is needed.

Input injection recipe (level 6) via MCP `execute_code`: uGUI buttons whose handler implements
`IPointerClickHandler` (e.g. NeoxiderPages `BtnChangePage`) have zero `onClick` listeners, so
`button.onClick.Invoke()` does nothing — simulate the click instead:

```csharp
var ped = new UnityEngine.EventSystems.PointerEventData(UnityEngine.EventSystems.EventSystem.current);
UnityEngine.EventSystems.ExecuteEvents.Execute(buttonGo, ped, UnityEngine.EventSystems.ExecuteEvents.pointerClickHandler);
```

`ExecuteEvents` bypasses the input module. To prove that real input reaches the UI (after switching
to the Input System, for drag/scroll axes, for the Back key), drive virtual Input System devices
through the real `InputSystemUIInputModule` — recipe and the two focus traps in
[input-system.md](input-system.md) "Driving the Input System from QA".

Before any tap, prove the target is hit: `EventSystem.RaycastAll` at the control's screen centre must
return the control (or a child) first. During an entrance animation an invisible control must *not*
be hit.

Developer runs relevant compile/check before source-final handoff, not a mandatory full runtime
self-QA round. Independent QA drives changed player outcomes. One assigned operator **per workspace**
serializes MCP/import/play/test/assets. Separate [isolated workspaces](parallel-editors.md) can run in
parallel. Prefer headless tests and validation builds; the specific workspace must have no interactive
Editor open, even when other workspaces have Editors running. Each process owns a separate Library
and exits after its run. Shared-source clones are test-only: never edit or save their junctioned assets.
Current scoped compile/test receipts may be cited rather than run twice. Unavailable/empty/unsupported
required selections mean blocked/degraded, not pass.

## Transient State Cannot Be Screenshotted Afterwards

A screenshot taken after a tween, particle burst, flash, or timed popup has finished proves nothing —
it shows the resting state, which looks identical whether the effect ran, ran wrongly, or never ran.
Do one of these instead:

- **Hold the state:** pause (`EditorApplication.isPaused`) or set `Time.timeScale = 0` at the moment
  of interest, capture, then resume; or drive the tween to a fixed normalised time.
- **Read the value:** assert the actual number in code (`tween.Elapsed()`, the eased position, the
  `fillAmount`, the emitted particle count, the colour channel) and report the number.

A capture whose timing is not controlled must be reported as "not verified", not as evidence.

### One-frame flashes of authoring state

A scene is saved the way it was authored: every building lit, every badge and pin on, every popup's sample
text. Code that "refreshes on open" runs after the page is already active, and a path that skips the
refresh (a first-visit card, an early return) leaves the authored state visible, sometimes only for a frame
or two, which is exactly what an owner reports as "I saw it flash". Check by reading the state
**synchronously in the same call that opens the page** (count the lit buildings, the active pins and
badges through the same eval), not by looking at a later screenshot, and paint the true state before the
page appears, not after.

## Evidence Validity And Affected Rechecks

Each result links source revision (commit plus dirty-file hashes when needed), checked scope, relevant
environment/driver and evidence. No new manifest/report framework is required; brief rows suffice.

- QA independently drives changed player outcomes; Developer's success claim is not independent proof.
- After a fix, rerun failed/affected checks and their dependencies. A changed input module invalidates
  the affected click/Back checks; an unrelated text correction need not rerun save/reward regression.
- Cite unchanged valid evidence with its original revision/scope/environment and why the current diff
  cannot invalidate it. Package/scene/data/environment changes or uncertainty require affected reruns.
- Broad suites/builds/full-game passes need architecture/protocol/package/scene/data/platform blast
  radius, release/integration context or an explicit request. Docs-only changes invoke no Unity.
- State any required checks still unverified. Existing/empty test infrastructure is not a pass.

## The QA Loop With a Tester Agent

Default: one Developer -> second independent QA -> same Developer correction -> affected QA recheck.
Use the same brief's owner sections, not duplicate QA/QA_AGENT/checklist/log trees. On failure give
one reproduction, expected/actual, revision/evidence and next owner/action. Optional Game Designer
alignment follows QA and maps the existing requirements to results; it does not rewrite the GDD.

When a release-wide pass is requested or release risk warrants it, QA covers relevant screens and
controls through real taps, complete modes, replay/persistence, reward idempotency and the applicable
[resolution matrix](../project-profiles/plain-ugui.md). Keep outstanding severity/owner questions and
evidence in the canonical record or the project's already established report. Corrections still rerun
failed/affected checks; required Critical/Major defects cannot be reported as a finished release.

### Editor hygiene during QA (all learned the hard way)

- **In a shared-editor session, tests and Play Mode go through hot windows** (`editor-broker.ps1
  request -Lane hot`): selections of one mode run in a single Test Runner execution, sessions follow
  with a time box, and unsaved scenes block the window instead of raising a modal dialog. Adapter test
  tools that save every dirty scene first are forbidden there ([shared-editor.md](shared-editor.md)).
- **Never run QA while the owner is playing in the editor.** The tester drives the same editor and
  the same save: the owner saw coins "come back" because the tester's session loaded over theirs.
  Ask, or wait until the editor is idle.
- **Use a separate save profile** for QA (a distinct PlayerPrefs/save key) and delete it afterwards;
  never write to the owner's save.
- **Never leave a scene dirty** before tests, Play Mode, or the end of a step. Opening another scene,
  entering Play Mode, or running tests with a dirty scene raises a modal "Save changes?" dialog; the
  editor's main thread blocks, and every MCP call then times out. An MCP timeout right after a scene
  edit means that dialog — the owner has to click it. Save and check `scene.isDirty == false`.
- `ScreenCapture.CaptureScreenshot` writes one file per frame; capturing twice in one eval keeps only
  the last. Space captures across frames.
- Restore what you changed for the session: Game view resolution, input settings, time scale, test
  devices, opened scenes.
- A game with a single save slot has no separate QA profile: **export the editor's PlayerPrefs store
  before QA that mutates the profile and import it back afterwards** (on Windows the key under
  `HKCU\Software\Unity\UnityEditor\<company>\<product>`; `reg export` / `reg delete` / `reg import`).
  QA that "lights the whole city" or completes 35 levels is otherwise left in the owner's save.
- **A project open in an editor cannot be opened by a batch-mode editor** (lock file). Drive the open
  editor through MCP, or ask the owner to close it; never kill their editor.
- Eval snippets: some evaluators reject a leading `using` line; fully qualify types and reach private
  fields with reflection. Evaluate in Play Mode and read results in the same call.

### Boot and smoke harnesses

A boot test that reports "0 errors" can be lying: startup code may mute logging, and teardown can throw
after the XML result is written. Restore the logging channel in the harness, run only the intended test
assembly, assert that at least one interaction was actually driven, and scan the full editor log for
exceptions after the run.

### Headless null graphics and capture sanity

- Under `-batchmode -nographics`, `SystemInfo.graphicsDeviceType` is `Null`. Factories that build cosmetic visuals may return `null` on purpose there. Every caller must guard that `null` and keep the non-visual state (position, scale, health) updating; an unguarded dereference throws once per frame per object while the client keeps running with a flood of exceptions. Cover it with a regression test that runs under `-nographics` and asserts that the state still changes.
- A screenshot that is one colour, or has only a few hundred distinct colours, warrants inspection for a hidden window, wrong camera or missing rendering. Low-colour scenes can be intentional: compare the expected content and capture path before rejecting it. An unexpectedly blank frame cannot support a visual pass; colour count alone proves neither failure nor success.
- The retained desktop project raised an OS firewall prompt on its first networked server/host launch. Expect that possibility according to the OS and firewall configuration; do not approve a firewall change for the owner without authorization. Verify whether the selected solo mode opens sockets instead of assuming it does not.

### Headless screenshots at any resolution

These captures are diagnostic only. For a required live GameView or Simulator
route, follow [interactive preflight](shared-editor.md#check-the-editor-before-gameview-capture)
before starting Unity. A valid Play Mode result from a batch Editor remains
separate from the visual check.

First look for an existing capture path (the editor MCP's game-view capture, Unity Recorder, the
Test Framework's screenshot helpers, a Device Simulator capture). Only when none can render the page at the
requested size without an editor window, consider a narrow temporary batch capture through the
assigned operator on an isolated/closed project; do not launch a competing Editor when the owner is
playing or after the retry budget is spent. An
`-executeMethod` can enter
Play Mode, switch the overlay canvas to `ScreenSpaceCamera` with the UI camera, render into a
`RenderTexture` of each requested size, call the controller's navigation methods by name, and write PNGs.
Learned the hard way: a headless editor renders only a few frames a second, so entrance tweens look
half-faded in the capture. Raise `Time.maximumDeltaTime`, wait long after navigating (10 s or more), and
navigate through another page first when the first capture of a page comes out dark. Keep the tool out of
the commit: it is scaffolding, delete it before pushing (the owner asked for exactly that).

### Fixing a visual defect: before, fix, after

When the owner points at a visual defect, capture the **before** state first (same sizes, same state,
all the cases they listed), fix, then capture **after** with the identical setup and show both. A fix
without a before capture cannot be told from a lucky frame, and the owner cannot see what changed. Name the
files by case and keep only the sheets (a contact sheet per size), not every frame.

### UI acceptance document for a human reviewer

Mockup beside the build frame, one comment field and one approve checkbox per page, and only the owner
ticks approve. Copy the mockups into the document's own screenshots folder (relative links into the art
folder do not preview). Keep intentional deviations in their own section. When a new round supersedes an
old file, carry the reviewer's comments over verbatim with their resolution before deleting it.

## Test-Run Traps

- **A zero-test run after an earlier run is a tooling trap, not a result.** With domain reload
  disabled (Enter Play Mode Options), Unity 6000.6 / Test Framework 1.8 ran tests only in the first
  Play Mode run of a batch-mode Editor session; later runs reported zero tests. Reload the domain for
  Play Mode test runs and treat an unexpected empty run as blocked.
- **Compiling is not a pass.** Count results from the run's XML (passed, failed, skipped) and name the failing tests. A test that never ran in the engine is unverified, whatever the compiler says.
- **Missing XML after a domain reload.** A transient results callback may be lost during Play Mode entry. Before retrying, look for a complete report from the same run and revision. If the required XML is absent, use Unity Test Framework's own writer at a fresh absolute path. After a safe close by the current operator and the ordinary editor preflight, run the same project in graphical Unity with `-runTests -testPlatform PlayMode -assemblyNames <assembly> -testFilter <affected-tests> -testResults <fresh.xml> -logFile <fresh.log>`. Let the test runner exit. Record the input Git SHA and XML digest. Use `python tools/playmode-scope.py <fresh.xml> --focused <delta.json>` to verify every selected full name and outcome. Keep any missing results open and retain unaffected receipts on their original revisions.
- **Edit Mode is not the runtime lifecycle.** Do not infer `OnEnable`, `OnDisable` or `OnDestroy` behavior from a plain Edit Mode test; check the component and test setup. [Edit-mode execution attributes](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/ExecuteAlways.html) affect which events execute. Prefer Play Mode for runtime lifecycle/audio routing; calling a callback directly tests that method, not Unity dispatch. The project observed `AudioMixer.SetFloat` returning false in Edit Mode; inspect exposed parameters and snapshot editing as well, since the [API reference](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Audio.AudioMixer.SetFloat.html) documents those failure conditions and recommends setting values from `Start` or later.
- **Check the effective test timeout.** A 180 s limit from a prior run is not a universal NUnit batch default. Inspect the installed Unity Test Framework/NUnit version, test attributes, runner settings and timeout failure before choosing a budget (see [NUnit timeout configuration](https://docs.nunit.org/articles/nunit/writing-tests/attributes/timeout.html)). A source-wide regex scan can exceed a configured limit on a slow disk: prefilter with a cheap string check that preserves every possible regex match, without loosening the check.
- **Budget from measured work.** Separate NUnit XML time, editor startup/import, GameView routes, captures and queue waits. Use measured route times to put the likely failing case first.
- **Select actual leaves.** Use exact discovered case names. A class or assembly filter can run the entire suite. Inspect the resolved set before launching. Preserve case arguments and escape patterns for the actual adapter.
- **Diagnose a failure from the baseline.** Inspect existing artifacts first. Only reproduce the relevant failing case if still ambiguous and safe. Never rewind a shared project or open a second copy for comparison.
- **Vendor package tests** that depend on IMGUI or a live window can fail in batch mode for reasons unrelated to the game. Name them as foreign in the report instead of ignoring the run.

## Bounded QA Attempts

QA must not get stuck repeating the same failed verification path.

- Max QA Attempts: 2 genuine failed attempts on the same required verification path.
- Attempt 1: run the declared driver/test/screenshot path and record evidence or the exact failure.
- Attempt 2: retry only after one practical corrective action inside QA scope, such as waiting for compile/import, reloading the scene, clearing stale Play Mode state, rerunning the test job, or using the approved CLI fallback.
- After attempt 2 fails/remains unavailable, return a concise fail/blocked item to Developer/operator.
  Continue only unrelated safe checks; do not invent another harness or loop metadata audits.
- Degraded Report is the legacy name for blocked verification. In the brief record attempted path,
  failure/reproduction, expected/actual, revision/evidence, unverified scope and next owner/action.
  Link a follow-up task only when existing tracking needs it; no mandatory new defect document.
- A missing/empty/unsupported required check is blocked, never pass or done. A nonapplicable check
  may be skipped with a concrete reason; it is not a failure attempt.
- Do not ask the user only because the retry limit was reached. Ask only for missing assets/credentials, destructive decisions, or product choices that cannot be inferred.

## Screenshot Evidence

For visual/UI/camera/gameplay-visible features:

1. Capture screenshot during or after the driven scenario.
2. Store the raw capture under the QA artifact directory described below.
3. Review it for nonblank output, correct scene/camera, readable UI, expected state, and no incoherent overlap.
4. Link evidence once from the work brief; existing state/index records can link that brief.

Tests that exercise visible runtime behavior should capture or trigger screenshot evidence when tooling supports it. If the test cannot capture screenshots, pair it with MCP screenshot after the same scenario or record why screenshot evidence is unavailable.

## Where QA Evidence Lives

- Raw artifacts written by runs (captures, frame dumps, test XML/logs, metrics, receipts) go to `Docs/QA/<date>-<feature>/`. The project `.gitignore` lists `/Docs/QA/`: reruns overwrite these files, and they never reach a commit or a review diff.
- The written QA audit (what ran, on which revision, results, what stays unverified, links to the local artifacts) goes to `Docs/Audit/QA/<date>-<feature>/README.md` and is committed. Expanded per-feature QA checklists live there too.
- Moving an existing project: `git mv` every report from `Docs/QA` to `Docs/Audit/QA` keeping the subfolders, recompute their relative links (artifact links now point back into `Docs/QA`), rewrite links to them from other docs, add `/Docs/QA/` to `.gitignore`, then `git rm -r --cached Docs/QA`. The files stay on disk.

## QA Rules

- QA must not mark interactive behavior `pass` from `ScreenshotOnly`.
- QA must run or verify the declared driver and required tests.
- QA must check console before, during, and after Play Mode.
- QA records a defect/automation gap with owner/action when the required driver is missing.
- QA may use vision to judge screenshots, but vision does not replace runtime input/test execution.
- QA returns a concise blocker after two failed/unavailable attempts; the required check stays unverified.

## Delegated Work: Verify Before You Believe

Two failure modes appear as soon as work is split across agents. Both were paid for in production.

**A wrong premise in the task brief propagates.** A delegated task stated that both scenes used
`StandaloneInputModule`; a grep proved the opposite (`standalone=0`, `newmodule=1`). Acting on the
brief would have disabled UI input across the whole game. Verify the factual claims in a task prompt
against the repository *before* delegating, not after the agent reports.

**Agent findings are leads, not conclusions.** In one pass, three of the reported "missing art"
defects were false: the objects carried placeholder names but held real sprites, which a guid lookup
settled in seconds. Re-check any finding that would change product behaviour, and say plainly which
of your own earlier claims a re-check overturned.

## Effects and Feel Need Visual Capture, Not Code Review

Particle and animation defects survive code review because the code is correct in isolation:

- A prewarm that silently did not apply — emitted particles reached only the top quarter of the screen.
- An authored lifetime too short for the distance travelled — the effect died mid-screen.
- Leftover state from a previous round still on screen during the next one, because the interrupt path
  stopped gracefully instead of immediately.

Capture the effect at several points in its lifetime and compare against the video reference. If a
feature has a reference recording, densities and timings are checkable numbers, not opinions.

## Economy Values Belong in Bet Multipliers

Express progressive/jackpot seeding, contributions, and thresholds as multipliers of the current bet,
never as absolute currency. Absolute values invert the intended relationship at the ends of the bet
ladder — a seed tuned at the top of the ladder consumed over 7 % of turnover at the bottom. Also
confirm what the displayed unit actually is before tuning: a config in "coins" that an adapter treats
as display dollars turns a documented ladder into a wrong one.

## Tuning a Progression Economy

State the target as a rate a player feels ("a hint every 18 levels", "coins from 15-20 levels buy 1-3
hints"), then derive the prices from it: `levels per hint = hint price / coins per win`. Put every number in
one config asset. A focused test can protect the intended derived rate/idempotency when it passes the
Test Value Gate; mirroring defaults alone is not a meaningful assertion. Record old and new values as a
table with the reason, and check every side income (daily reward, map pins, gift boxes, doubled rewards)
against the same price: a doubled coin gift should stay below one hint, one rewarded video should pay about
one hint. When the owner says "still too generous", change prices and the scarce rewards (hint boxes), not
only the headline income.
