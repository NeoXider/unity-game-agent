# Selecting and writing Unity tests

Use this decision before any test, screenshot queue or retry. Keep it in the
existing task or run log. A short fix needs a short entry. Use the same rule for
the author and the independent reviewer, preserving their separate duties.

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
- A focused `select` maps each exact ID to the reason it is needed. Full scope
  instead uses `"full":{"trigger":"significant","source":"schema migration diff","reason":"all save readers changed"}`.
  Other trigger values are `required-final` and `owner`. Cite the actual
  requirement. Never label an iteration as a candidate just to run everything.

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
if ($LASTEXITCODE -eq 3) { return }
if ($LASTEXITCODE -ne 0) { throw "Scope needs correction" }
$selected | Set-Content -Encoding utf8 selection.json
# Resolve the adapter's actual queue offline to a JSON list of exact leaf IDs.
python -B "$tools/verification-scope.py" plan.json inventory.json --check-queue resolved.json
if ($LASTEXITCODE -ne 0) { throw "Do not launch a different queue" }
```

Feed only the returned `routes`, `playmode_cases` or `editmode_cases` to the
adapter. The helper neither launches Unity nor grants a verdict. Exit 2 stops
invalid or expanded queues. Exit 3 means no work remains. For Editor TestRunnerApi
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
passing NUnit XML. For a failed XML, select the failures explicitly and retain
the original report. A GameView receipt points to a reviewed JSON manifest
with the same `scope_key` and a list of `verified_routes`. Only include routes
with confirmed outcome, complete evidence and valid source. A screenshot
count or route-end marker alone is insufficient. Verify provenance separately.
The key binds role, lane, revision, context and inventory. Do not use prior
receipts across reviewers or changed contexts. To repeat a recorded success
document why the proof is invalid and exclude it from the reuse set.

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
