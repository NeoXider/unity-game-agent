# Selecting and writing Unity tests

Use this decision before any test, screenshot queue or retry. Keep it in the
existing task or run log. A short fix needs a short entry. Use the same rule for
the author and the independent reviewer, preserving their separate duties.

Review [QA-07](prevention.md) when a failure was missed or repeated. Add the
smallest failing route first. Bind the control and affected sibling to the same
source without repeating a completed route in another queue.

## QA-09. Prevent repeat runs

Before opening Unity or starting a test adapter, read the diff, the last
matching receipts and the specific defect. Make the smallest plan that can
settle the open question. Record the source of each prior result, its commit,
the role, the exact difference and what remains uncertain.

| Situation | Next action |
|---|---|
| Same outcome already checked in the exact context | Reuse the receipt. No new launch. |
| New comment, upload failure, wrong link, missing handoff | Recover or check the artifact. Do not run game tests for paperwork. |
| Local correction on another SHA | Use the earlier evidence to select affected behavior. Verify the delta on the new code. Keep prior results attributed to their own SHA. |
| Capture driver failed on the last move of one tablet fight | Preserve completed fights. Verify the failing move and only the shortest required setup on that profile. |
| Debug control exposed in a normal session | Check ordinary startup, previous settings, old triggers and restart. Keep the deliberate debug exercise separate. |
| Long tester contains unrelated cases | Add a filter or isolate a runnable scenario and its setup. A suite name cannot substitute for a case filter. |
| Final review | Wait for settled changes. For each required role run the exact gate once. A required full visual plan does not authorize an unrelated full Play Mode run. |

Archive each settled Play Mode callback before another can overwrite it. The CLI
looks up successful XML receipts in `archives` beside the plan and one level
above. It accepts both `<key>/<digest>/receipt.json` and
`<group>/<key>/<digest>/receipt.json`. Use repeatable `--history DIR` to
include an archive elsewhere. Use trusted task-owned evidence only. Keep the
same context across retries and include environment and dirty-input digests
in it. Keep complete discovered inventories. Neither a new queue filename
nor fresh commentary changes a context. Use `--prior` for explicit receipts,
including [reviewed GameView outcomes](#reviewed-gameview-outcomes). On a mixed XML supply `--retry`
or select individual failed and missing cases. A later or unordered failure
reopens that case until a proven newer success. A damaged matching archive
stops planning. Preserve it for diagnosis. Do not expand to the full suite.

If the plan returns `nothing-to-launch`, cite the evidence and continue.
The `remaining` mode selects gaps and does not prove a full pass. Do not
reuse a result across roles, environments or commits. If a changed harness
actually invalidates an earlier result, record that fact and bind its new
identity only to the affected verification context.

### When the queue is unusually broad

`needs-scope-decision` provides no executable queue. This occurs for a full
inventory or when the same normalized explanation selects a strict majority
of the inventory and at least three remaining cases. Treat this as a prompt
to narrow the plan. Do not split the same run into batches or paraphrase a
generic reason to avoid the check. Cover every real dependency.

For a genuine exception, use the existing `full` object or, for a named
`select`, a `broad` object. Include the exact `source`, a `reason` explaining
why less will not work, and the proposed `decision.selection_key` as
`selection_key`. The key binds the pending IDs, inventory, role, lane,
revision and context. Verify the source yourself. The tool checks structure,
not the truth of a claim. Use one of these documented grounds.

| trigger | Additional fields | Evidence |
|---|---|---|
| `significant` | `systems` | At least two distinct impacted systems and a concrete diff explaining their reach. |
| `required-final` | `stable: true`, `requirement` | The explicit requirement for this role and lane on the settled candidate. A request to attach XML is insufficient. |
| `owner` | `request` | The owner's explicit request for this scope. |

The worker resolves the scope using existing evidence. No new human approval
is required for a justified plan. Recheck the resolved exact queue before
launch. Use archive-only flags only to preserve an actual settled XML.
Maintain independent release checks, prior findings and the approved matrix.

Before a Windows visual queue, use the [Editor and process checks](shared-editor.md#check-the-editor-before-gameview-capture).
Plan with no live process. Check the currently assigned PID only when dispatching
pending GameView work. Keep unrelated unit tests and receipt recovery offline.

## Check release defaults before a long GameView run

For a delivery candidate apply [SHIP-01](mobile-build-and-size.md#customer-git-handoff)
before collecting the screen matrix. Include the real startup and hidden-trigger
cases in the same Play Mode run you already need. A green suite can still omit
the test for a debug panel enabled in the shipped defaults.

For a new delivery GameView queue add `ship_checks` to its verification plan,
listing the exact NUnit full names covering normal startup, former triggers,
saved settings, and relaunch. Use the names from discovery. A single case can
cover several of these checks. Keep this operational queue separate from the
approved UI matrix. Do not change an accepted UI key or reuse another role's run.
Before freezing the paired matrix, check the [diagnostic states](final-review.md#customer-delivery)
with the delivery defaults. Keep the Editor-only positive check separate.

1. Plan before launch. Without proof, the result is `needs-ship-proof`,
   with a `scope_key` and no executable routes.
2. Use the actual passing XML from this role, runner context and Git revision.
   Supply a receipt with the GameView scope key, `role`, `revision`,
   `lane: "playmode"`, `evidence: "PlayMode-<full SHA>.xml"` and `sha256`.
   The filename, declarations and hash verify consistency. Independently
   confirm provenance from the job, checked-out code, save state and log.
   Never rename an earlier XML as proof for a later build.
3. Check the queue before launching. Missing cases, a failed or skipped
   suite, a stale receipt or an empty XML stop the capture. None of these
   checks credits even one GameView route. Review the remaining controls
   in the actual packaged build within the authorized scope.

```powershell
python -B "$tools/verification-scope.py" gameview.json routes.json --ship-proof receipt.json --check-queue resolved.json --gameview-pid $editorPid
```

## QA-06. Start with the failed event

Separate the time spent waiting for Unity from startup, tests, capture,
analysis, packaging and upload. Use the same evidence window throughout.
A runner failure, a failed assertion and a QA verdict are three different
events. Report all three separately. Use the checks below on the existing card.

1. Before using an Editor slot, compare the frozen plan and input SHA with the
   current candidate. Check the original issue IDs and expected event paths,
   earlier work, pending art/code changes, clean checkout, task owner, review
   eligibility, open child cards, disk and output paths. Record profile and
   role. A finished contribution or role update alone does not require tests.
   If a worker received only a role acknowledgement, preserve independence
   and return a short acknowledgement without reloading the full dossier.
2. Reproduce the smallest observable risk first. For rewards, enumerate all
   routes to the prize, including the first unlock, later thresholds, tasks,
   streaks, events, normal and doubled claims. Verify the opening happens
   before the prize and sample sounds at the actual contact or landing.
   Check the triggering event, input, and persistence. A screen count cannot
   prove the event. For overlays, compare synchronized image, geometry and
   layer order before changing artwork. A questionable capture calls for the
   specific state and profile to be recorded again with diagnostic layers.
3. Isolate fixture state, including first-visit popups, between profiles.
   Inspect audio listeners and event systems after a scene change. Use a
   bounded wait for the visible transition. Never lower quality thresholds to
   make a failing run green. For restore errors preserve the failed sample.
4. Commit related repairs together when ready, then verify the affected paths.
   Keep the required final run and independent QA on the stable candidate.
   A required fresh full run, a different SHA, a different verifier or a changed
   environment cannot inherit partial passes. Keep probes separate from the
   frozen final proof. Do not start a full roster or an entire matrix on every
   local correction. Use the existing full-run criteria.
5. On a zero-duration failure without model use, verify dispatch, work mode,
   routing and editor ownership. Retry only after recording what changed.
   If it repeats, stop automatic resubmission from the worker, report the
   original job ID and blocker. For a Git checkpoint error inspect branch,
   status and remote SHA first. Do not rerun Unity to repair a receipt.
   A stale upload revision requires rereading the card and checking the file
   digest before another request. Never bypass a hold or human decision.

### Stage a focused queue

In a focused plan, `first` is an optional proper subset of the selected IDs.
Use it for a short reproduction plus its control ahead of a costly iteration.
The planner returns only these pending IDs and lists the others in `deferred`.
Validate the adapter with `--check-queue` before launch. The expanded queue is
rejected. Inspect the first result and submit its passing `--prior` receipt
on the same plan to reveal the remaining work. No subsequent run starts by
itself. Neither `first` nor `--retry` is allowed on a full plan.

```json
{
  "lane": "playmode",
  "role": "author",
  "revision": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "context": "game/owner/Unity-version/target/driver/profile/clean",
  "select": {
    "Tests.OpenPrize": "reproduce missing animation",
    "Tests.CancelPrize": "negative control",
    "Tests.AffectedScreens": "shared reward layout"
  },
  "first": ["Tests.OpenPrize", "Tests.CancelPrize"],
  "requires_env": {"Tests.OpenPrize": ["REWARD_CAPTURE_DIR"]}
}
```

Declare environment variable names for cases that would skip without them.
Run the queue check in the actual launcher environment. It checks nonempty values
only for the current batch and prints no values. Validate writable paths and
visible GameView requirements separately. Record any material context change.

### Observe active GameView work

```powershell
python -B "$tools/qa-timing.py" $main --observe-queue $routeList --revision $sha
```

For one active batch, supply the matching full Git SHA and a JSON array
of exact `gameview-profile/route` names. Use `started.json` and the
per-profile `events.ndjson` with ordered sequence numbers, UTC timestamps
and group names. The snapshot reports groups with an end event, open
routes, new starts for previously ended routes, unseen names, error events
and the five largest totals across profiles. An unfinished log line in
a live batch stays out until the writer terminates it. The time union
includes only complete route intervals. Individual totals can overlap.

A route failure or unfinished route at batch end marks the batch interrupted
even with an empty outer error. Check `faulted_routes` and `open_routes`.
A queue can span multiple batches. Unseen names in this folder can be in a
separate cutout or focused run. Check the planned batch boundary, worker
status and output before any retry. End events do not prove successful input
or visual coverage. Use the normal completed-batch command below for timings
and never use an observation to close QA.

### Measure and estimate

```powershell
python -B "$tools/qa-timing.py" run.xml $main $inset | Set-Content -Encoding utf8 timing.json
if ($LASTEXITCODE) { throw "Invalid timing evidence" }
python -B "$tools/verification-scope.py" plan.json inventory.json --timings timing.json --check-queue resolved.json
```

Pass only real NUnit XML files and completed batch folders. A batch has
`started.json` and `ended.json` with the same revision, UTC timestamps in
`utc` and a final `error` field. Optional `gameview-*/events.ndjson` records
`route-begin` and `route-end` with `group` and `utc`. Keep one game per timing
file. Duplicate inputs count once. Use `covered_s` for the interval union.
`interrupted_s` is already part of GameView time. A matrix inside NUnit and
its nested captures are not separate bills. Time outside measured intervals
is unclassified unless another log establishes its purpose.

`estimate.known_median_sum_s` sums historical medians for the pending exact IDs.
Report the unknown count, slow cases and separately measured setup, waiting,
independent review, packaging and handoff. This estimates serial execution.
Only passed NUnit leaves and completed route intervals contribute to case medians.
A timing record never supplies coverage. Update a forecast when a stage slips.
If a deadline is shorter than those stages, state this immediately. Distinguish
an explicitly authorized preview from acceptance and retain all open findings.

### Retry a mixed NUnit attempt

If only a few focused cases failed, skipped or were inconclusive, supply the
same receipt shape as `--prior` using `--retry` instead. Use the original
scope key and the digest of the complete original XML. Keep its file unchanged.
Only retry in the same context after fixing the execution prerequisite. Changed
code or fixtures need a fresh plan based on the diff. The XML must describe
the exact pending batch, with consistent outcome counts and no suite-level
error. The result is a diagnostic filter. Never merge XML, infer a complete
verdict or submit a partial result as final evidence. A failed stage remains
open until each required result has been checked.

### Preserve an attempt before any rerun

An Editor callback can write to an earlier output again after domain reload.
Use a fresh directory per attempt, unregister only the callback owned by this
fixture and copy the completed XML before scheduling another attempt.
Confirm the active [view and render target](ui-screenshot-truth.md#capture-method)
first. Reread the view after each switch.

Repeat the exact planner arguments for that launch, including the same
`--check-queue`, role, prior receipts and retry inputs. Add the archive flags.
This does not launch tests.

```powershell
python -B tools/verification-scope.py plan.json inventory.json --check-queue resolved.json --archive-xml $result --archive-dir $evidence
```

Use a separate evidence directory outside Assets and outside the callback's
output. The command writes a content-addressed XML and receipt. An identical
attempt reuses the existing files. A collision blocks the operation. Exit 0
means a valid passing test selection was preserved. Exit 1 keeps diagnostic
output only. Exit 2 rejects invalid evidence, including empty, partial or
unrequested cases. Verify the role, exact source SHA, fresh timestamps and
run ID against the original launcher records. Do not archive a previous
profile's XML under a new scope. A receipt is not a QA verdict.

Use the archived receipt as `--prior` only for the same role and context.
Use `--retry` for a valid mixed focused result. Never join a partial run
to manufacture a full one. If a callback has already overwritten evidence,
restore a verified copy or repeat only the missing coverage.

### Record the handoff

Write one compact line in the existing card or report per attempt. Include
job ID, role, source SHA, case or profile/route count, first failed issue,
timestamps, stage durations and evidence links. Include fresh input, cache,
output and cost source when available. Keep estimates separate from charges.
A missing metric is unknown, not zero. Do not include raw transcripts.

## Capture retention

Estimate each output before opening Unity. Count one frame per recorded sample
and include audio, the export and the temporary space for encoding. Check the
expected peak on all volumes from the working project, for example
`python tools/unity-slot.py --output C:/QA-Temp 8192 --output . 2048`.
The probe combines reservations on each volume and keeps 4096 MiB free by
default. On `low_disk_mib` stop the next batch, reduce its peak storage or choose
a permitted output volume. Keep the same required checks. Recheck between
profiles and clips. Avoid an all-night stack of raw captures.

Use one authoritative copy of each file. Put compact final video, selected
images, Markdown, timing, hashes, XML and test context outside disposable
folders. Link the original in reports. When a batch finishes, check the video
through the last frame and confirm remote receipts by hash before retiring
anything. Do not copy every frame for a new report. Preserve failed, incomplete
and active investigations. Mark active evidence with `.keep` at the task root.

In NeoXider, use the task scratch in Temp or the ignored project scratch.
Store a full GameView report in `LA-<card>-<40-character SHA>/raw/`, with
`gameview-review.json` in that directory or in `paired/`. Keep the optional
cutout matrix in `cutout/`. Store consecutive numbered JPEG/PNG sequences
with their `times.ndjson`. A later complete report for the same card lets
`neoxider temp rotate TASK` pack the older footage losslessly. Keep only
unneeded regenerable image or video copies in `disposable/qa-media/`.
An active worker can inspect completed children. Review the plan before
confirming a digest. Never remove an entire scratch directory to fit a build.

## Decide the scope before starting Unity

1. Read the current request, approved requirements, open defect IDs, diff since
   the last relevant evidence, dependencies and pending work. Include uncommitted
   assets, configuration, localization, shared prefabs, test fixtures and harness
   changes. Record the original commit, environment and evidence location.
2. Pick the least expensive proof of each changed **observable outcome**. Include
   the original failure, a control, dependent callers and unverified cases. Group
   similar states under a single setup. Drive the most likely failure before
   collecting long videos. Stop expanding a failing route and return the evidence.
3. Choose each lane separately. A Play Mode XML and an interactive GameView
   walkthrough have different coverage and often very different runtimes.
   Completing one never starts another. An XML upload, a new SHA, a checkpoint,
   a changed title, a review comment or a new chat cannot justify a full rerun.
4. Predict time from earlier measured setup and case durations. Group fixes
   affecting the same component before the next expensive pass. Compare the
   resolved runner names and route queue to the intended set. If a filter is
   empty, unsupported, expands unexpectedly or points to a different project,
   stop that launch. Narrow the adapter or split the long test first.
5. Keep the affected checks open until observed. Report the exact subset, the
   failures, omissions and upcoming required gates. Record elapsed time separately
   for startup/import, NUnit, interactive routes, capture/encoding and waiting.
   Do not add concurrent intervals or infer cost savings from case counts.

| Change or risk | Start here | Broaden when |
|---|---|---|
| Documentation, report packaging, file names outside runtime | Links, schema, diff or archive checks | The change also affects a runtime input |
| Economy, timer, save or level arithmetic | Deterministic Edit Mode cases around the boundary | A Unity callback, persistence path, migration or actual input is involved |
| Animation, VFX or a localized label | One reproducible GameView route on the failing device class, motion at peak and rest | Include shared consumers, edge aspect ratios, longest text, cutout or reduced motion as applicable |
| Input, lifecycle, scene or prefab wiring | Exact Play Mode case and affected action, including interruption and recovery | The change reaches other modes, scene loads or independent systems |
| Test-only or driver repair | Failing test, positive and negative control, smallest route covering the driver | The harness previously invalidated additional evidence |
| Shared theme, font, layout primitive, render path or audio mixer | Enumerate consumers and exercise the impacted states | Confirmed global reach may justify all visual or audio routes without unrelated simulation tests |
| Shared save schema, core board rules, engine/package upgrade, scene bootstrap or broad integration | Verify the migration or cross-system boundary first | Full relevant lane if the impact genuinely spans systems or cannot be bounded after inspection |
| Accepted final release candidate | Check pending changes, dependencies, open defects, approvals and available storage | Execute the required frozen gate on the prepared source, once per required role |

### Full run decision

Record **which lane**, **why narrower checks cannot cover the risk** and **where
the requirement comes from**. Full coverage is appropriate for a significant
change with demonstrated broad impact, a direct request for that coverage, or
an existing final acceptance requirement on a stable candidate. A final run
requires the intended changes to be integrated, targeted regressions green and
no known open repair or pending material that will invalidate the run.

For a small fix found during final review, pause at a safe checkpoint. Repair
and verify the affected route first. Group remaining known fixes. Preserve the
frozen release plan. If a new source revision invalidates a mandatory release
receipt, schedule that gate once the next candidate is stable. A partial result
cannot stand in for a required full result or independent QA. Carry an earlier
result only as historical evidence under its original SHA.

### Example from a chest correction

A multiplier touches a reward plate. Start with the longest label, x1 and x2,
peak scale and settled cards, shared label users and the relevant screen sizes.
Do not start onboarding, the campaign, battle roster and shop as a side effect.
When the **board** chest changes, add the pickup cell before contact, at contact,
at impact and during cleanup. Check that the normal gem renderer never replaces
the bonus item. Exercise adjacent collection, sound, exactly one pickup and
uninterrupted input. If persistence changed, also verify the save and reload.
Drive the common input path once and collect multiple assertions along it.

## Preflight for automated queues

Use [verification-scope.py](verification-scope.py) for scripted queues. Keep the
complete discovered inventory as a separate input, independent of the requested
subset. Use the project's existing manifest or export a list. A focused check
with no relevant NUnit cases should use a different applicable driver. Never
pass an empty filter to Unity.

- One plan covers one lane (`editmode`, `playmode` or `gameview`). Record
  `role` as `author` or `independent`. The context must identify the project,
  actual verifier, target, settings, driver and frozen plan. Include a content
  digest for any local edits and change it when inputs change. Use a clean
  commit for release evidence.
- The inventory is a JSON list of all exact IDs or an object under
  `playmode_cases`, `editmode_cases` or `gameview_cases`. An approved NUnit
  XML is also accepted as a starting inventory. Compare it with current discovery
  before use. Include new, renamed and parameterized cases. A GameView ID pairs
  a profile with one independently launchable route, e.g. `gameview-phone/chest`.
- A focused `select` maps each exact ID to the reason it is needed.
  For an exceptional broad request see [QA-09](#qa-09-prevent-repeat-runs).
  To obtain the decision key for a mandatory suite, first submit a plan with
  `full` containing its trigger, source and reason. Complete the documented
  decision only if the whole lane is required.

```json
{
  "lane":"gameview",
  "role":"author",
  "revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "context":"gameA/author1/android-editor/en/plan7/driver2",
  "select":{
    "gameview-phone/chest":"Reproduce the clipped multiplier",
    "gameview-tablet/chest":"Shared plate and width constraint"
  }
}
```

```powershell
$tools = "path/to/unity-game-agent/tools"
$selected = python -B "$tools/verification-scope.py" plan.json inventory.json
if ($LASTEXITCODE -eq 3) { $selected | ConvertFrom-Json | Select-Object status,decision,covered; return }
if ($LASTEXITCODE -ne 0) { throw "Scope needs correction" }
$selected | Set-Content -Encoding utf8 selection.json
# Resolve the adapter's actual queue offline to a JSON list of exact leaf IDs.
# At dispatch pass the assigned interactive Editor PID for live Windows GameView.
$live = @()
if (($selected | ConvertFrom-Json).lane -eq 'gameview' -and $env:OS -eq 'Windows_NT') {
    $live = @('--gameview-pid', $editorPid)
}
python -B "$tools/verification-scope.py" plan.json inventory.json --check-queue resolved.json @live
if ($LASTEXITCODE -ne 0) { throw "Do not launch a different queue" }
```

Feed only the returned `routes`, `playmode_cases` or `editmode_cases` to the
adapter. The helper neither launches Unity nor grants a verdict. Exit 2 stops
invalid or expanded queues. For exit 3, read `status` for the reason the queue is empty.
For Editor TestRunnerApi
use the installed version's exact-name selector, for example `Filter.testNames`
with full case names from current discovery. A namespace, assembly or fixture
may match every test in a project. With regex adapters escape and anchor each
full name, including case arguments. Verify the resolved set. A named suite that
internally walks the entire game needs a route selector or a smaller fixture.

After a focused NUnit run compare the actual XML, including unrequested cases.

```powershell
python -B "$tools/playmode-scope.py" actual.xml --focused selection.json
if ($LASTEXITCODE -ne 0) { throw "Incomplete or expanded test execution" }
```

For GameView compare the actual route starts, completion markers, assertions,
profile, frames and input traces with the planned pairs. Split an incidental
setup action from a replay of every branch. Keep screenshots on meaningful
transitions, failures and acceptance states. Keep continuous frames for motion.

## Resume without starting over

Poll the original job ID and check its actual status, logs, XML or event ledger
before retrying a timeout. An empty callback or slow upload requires evidence
recovery first. Do not retry a live job. On interruption keep completed,
verified steps, restore an isolated checkpoint and request only missing, failed
or invalidated cases. Never concatenate attempts to simulate continuous motion.
If re-entry needs a short setup prefix, run just that prefix.

For same-scope reuse pass `--prior receipt.json` on both preflight calls above.
Repeat for multiple verified receipts. A receipt contains `scope_key` from the
original plan output, `evidence` relative to the receipt and `sha256` of that
file. Keep the evidence and receipt together. A test receipt points to a
passing NUnit XML. For a mixed focused XML use the diagnostic `--retry` rule
above or select failures explicitly and retain the original report.
The key binds role, lane, revision, context and inventory. Do not use prior
receipts across reviewers or changed contexts. To repeat a recorded success
document why the proof is invalid and exclude it from the reuse set.

### Reviewed GameView outcomes

At dispatch save the successful JSON output of `--check-queue`. Use the live
Editor check required for your assigned run. A planning preview can help select
routes. Use one checked dispatch for each run and record its `dispatch_id` in
the batch start record when launching it. The ID changes even if the exact same
queue is dispatched again.

For a live dispatch with `--ship-proof`, launch the queue from the approved
Unity repository. The preflight compares its current Git revision and checks
`Assets`, `Packages` and `ProjectSettings` for local changes before binding the
Editor. If the check reports changed inputs, reconcile them under the assigned
lease before capturing final evidence. Planning and same-context evidence
reuse stay read-only and do not need a live source check.

```powershell
python -B "$tools/verification-scope.py" plan.json inventory.json --check-queue resolved.json --gameview-pid $editorPid | Set-Content -Encoding utf8 dispatch.json
if ($LASTEXITCODE) { throw "Check the planned GameView queue and Editor" }
```

For each reviewed attempt keep one small manifest with the original `scope_key`,
the recorded `dispatch_id`, the actual start and end of the run and exact
profile/route identifiers. A terminated run without a batch end record can use
the same run's terminal timestamp from the runner. Keep that record with the
evidence. Include only outcomes corroborated by the frames, assertions and
input or motion traces for the same revision and role. Leave interrupted routes
without a verified outcome unlisted.

```json
{
  "scope_key": "<key from the original profile/route plan>",
  "dispatch_id": "<ID the runner recorded when launching the checked queue>",
  "started_utc": "2026-12-31T12:00:00Z",
  "ended_utc": "2026-12-31T12:05:00Z",
  "verified_routes": ["gameview-phone/battle-ticket-count"],
  "failed_routes": ["gameview-tablet/battle-ticket-count"]
}
```

Save the outcomes after review, including the verified subset of an interrupted
run. The archiver checks identity, timing and routes against the saved dispatch.
It publishes one immutable manifest and receipt per dispatch. Use it with the
Editor closed if the run has already ended.
If the main and cutout batches share one dispatch, combine their reviewed
outcomes into a single manifest covering the actual interval for that dispatch.
For separate checkpoints check each batch's exact selection against the same
full inventory and save a separate dispatch before launching it.

```powershell
python -B "$tools/verification-scope.py" plan.json inventory.json --archive-gameview review.json --dispatch-report dispatch.json --archive-dir archives
if ($LASTEXITCODE -gt 1) { throw "Check the dispatch and reviewed outcomes" }
```

An archive exit of 0 covers the original dispatch. Exit 1 saves the manifest
with `pending_routes` for the failed or unfinished checks in that dispatch.
The next plan looks for `archives` beside the plan file and one level above.
For another approved location pass `--history <directory>` on planning and
dispatch. Existing receipts from elsewhere still work through `--prior`.
The archive holds the manifest and receipt. Keep the referenced frames and
traces with the original evidence.

Planning lists outstanding failures in `unresolved_routes` and the selected
ones in `reopened`. It retains coverage for the unaffected profiles. Read
`nothing-to-launch` as an empty current selection and carry any remaining
`unresolved_routes` into the handoff and release gate. A valid passing recheck
must start after the conflicting failure ended. Use trusted batch timestamps
with a timezone. Legacy passes without an ordered time pair supply coverage
until a reviewed failure reopens the route.

## Authoring tests that stay cheap and useful

- Search by player outcome, component and historic defect ID before writing a
  case. Extend an existing boundary or parameterized test if it already owns
  the behavior. One failure should identify the broken contract and input.
- Prefer deterministic model tests for pure rules. Inject a clock, seed,
  persistence boundary or external service fake only where needed. Use a
  runtime test for a Unity-specific contract. Reserve live GameView for layout,
  animation, input routing and integration. Avoid duplicating one assertion at
  every layer.
- Arrange minimal state through supported fixtures. Act through the production
  entry point. Assert observable state against an independent expectation.
  Include a failing example and a good control. Use the actual save on reload.
  Exercise retry, cancellation or interruption where these affect the outcome.
- Use condition-based waits with deadlines. For animation record the relevant
  phase or cycle, including low frame rate. A fixed sleep followed by a single
  sampled pixel is fragile. On failure report seed, profile, expected and actual
  values, last transition and artifact path.
- Keep fixtures order-independent. In teardown restore time scale, random
  state, callbacks, active scene, test saves, preferences and any simulated
  profile changed by the fixture. Avoid writes to real saves or tracked assets.
- Isolate slow campaigns, roster permutations, exhaustive matrices and long
  recordings behind explicit selectable IDs. Separate fixture setup from
  scenario selection. Reuse an editor session where safe. Share immutable data
  while resetting mutable state for every case.
- Prefer one precise regression over synthetic test counts. Reject reflection
  checks of private names, source string scans, tests of constants and
  assertions that copy the implementation. Apply the
  [test value gate](playmode-qa-automation.md#test-value-gate).
