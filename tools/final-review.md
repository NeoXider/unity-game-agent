# Final game review on Android

## Customer delivery

Before final acceptance and Git delivery apply [SHIP-01](mobile-build-and-size.md#customer-git-handoff).
Check every known debug entry in the project defaults and the actual player.
Add `--handoff` to the APK inspection. Keep runtime evidence with the candidate.
An internal QA build may expose test controls. Record that distinction when
reporting results. A passed internal test never substitutes for the delivery check.

Use the delivery defaults for both platforms in the paired UI plan.
Check that Debug is absent on normal startup. Try the former trigger with
a fresh profile and with saved settings from an earlier version. Record
whether the normal UI stays active and the diagnostic panel stays closed.
Exercise the panel in a separate Editor test with the test-only switch enabled.

Check these cases before freezing the plan. If an approved plan expects
Debug to open in the delivered APK, record the conflict and get the corrected
plan approved before running it. Preserve earlier results and receipts.

## Focused retesting

Apply [test selection](test-selection.md) first. Instructions for release-wide
coverage below apply only after the release gate has been deliberately selected.
Do not enqueue it after each repair. A required full independent review remains
separate from an author's verification.

Before final packaging, reconcile the independent review for the candidate with
current findings on the parent and its linked feature cards. A later finding that
reproduces on the candidate keeps that scenario open even if the broader review
passed earlier. Keep both receipts with their original scope. Record the finding's
ID, measured revision and affected profiles, reproduce the smallest failing case,
and have the affected route independently checked after the fix.

Before invoking a runner, compare the affected code, data, assets, shared
consumers and test harness with the last credible evidence. List only directly
affected, failed or missing checks. Reuse earlier results where applicable with
their original source, revision and limitations. A new commit alone does not
invalidate every independent test. A previous pass on different code cannot
be represented as a result of the current run.

Use the exact NUnit full names in the Test Runner filter. Split a long route into
a targeted scenario if a single test name would execute the full game again.
For example, a reward-panel fix needs empty, partial and full progress, overlay
transitions, affected animation, camera and hit targets. Skip unrelated campaigns,
balance simulations and unaffected gameplay. Keep the failing device and necessary
edge profiles. Save a separate selection file before the run, for example:

```json
{"playmode_cases":["Tests.ResultChest"],"reasons":{"Tests.ResultChest":"Chest alignment at full progress"}}
```

Check the actual filtered XML using
`python -B tools/playmode-scope.py targeted.xml --focused selection.json`.
This mode rejects missing and unrequested cases. It never writes a full-suite
receipt. Do not change a frozen release plan or fabricate evidence. If a separate
release gate would require more than the owner asked to run, keep that gate open
and communicate the exact limitation. Use the same change scope for independent QA.

## Release-wide workflow


Use [final-review.py](final-review.py) for requested full acceptance of a level-based game with
an installable standalone APK. Keep the approved design. Concept selection, visual approval,
technical QA, owner acceptance and publication are separate decisions. Keep existing UI-only runs
and their receipts intact. Prepare a separate final plan when their scope lacks device coverage.

## Freeze coverage before repairs

Check [the full-cycle project layout](project-structure.md#full-cycle-game-repositories).
Use the game's top level for `$game`. Confirm the committed `TZ/MVP.md` matches the accepted
workstation alias. Compare it with the owner updates and `GDD/GDD.md`. Review the recovery
index, source inventories, evidence and file sizes. Include the tested package exactly as
installed in `Reconstruction/project.json` under `android.packages`.

1. Read the approved specification (TZ), subsequent owner decisions, production level catalog
   and selected art direction. Map every in-scope clause and clarification to stable check IDs.
   Record the exact source versions with the plan. Independent QA compares the plan against these
   sources, including the actual runtime order and last level. Never infer scope from passed tests.
2. Plan [redesign checks](ui-review.md) for all states, routes and supported profiles. Include
   every [paired GameView and Android profile](ui-review.md#gameview-before-an-android-build)
   on each state with matching data and locale. Include
   supported short, tall, cutout and tablet layouts. For guides, include
   [tutorial pointer targets and hidden states](ui-review.md#tutorial-pointer).
   For rewards, cross-check all [claim routes](motion-parity.md#effects-for-every-reward).
   Run `ui-review.py review.json --redesign` and copy the printed `ui` value with its count.
   Missing captures are expected before QA.
3. Prepare `final-plan.json`. This small example illustrates the fields. Expand each area to
   actual requirements. Use exact level IDs as strings. Each generates a `level:<ID>` check.

```json
{
  "package": "com.example.game",
  "ui": "<UI plan SHA-256>:16",
  "android_profiles": ["android-short-en", "android-tall-en", "android-cutout-en", "android-tablet-en"],
  "levels": ["01", "02"],
  "checks": [
    {"id":"TZ-3.1","area":"tz","expected":"First win unlocks level 02 once"},
    {"id":"FLOW-1","area":"gameplay","expected":"Retry restores the initial legal moves"},
    {"id":"SFX-1","area":"audio","expected":"Effects mute persists across relaunch"},
    {"id":"MOVE-1","area":"animation","expected":"Cancel restores position and input"},
    {"id":"FX-1","area":"vfx","expected":"Win burst appears once above board and clears"},
    {"id":"APK-1","area":"android","expected":"Cold start, Back, resume and save reload work"},
    {"id":"BUILD-1","area":"build","expected":"Build logs and artifact match the tested revision"}
  ]
}
```

In PowerShell from the evidence directory set `$tools` to this skill's tools folder.

```powershell
python -B "$tools/final-review.py" final-plan.json --freeze --repo $game --ui-plan review.json
if ($LASTEXITCODE -ne 0) { throw "Invalid scope" }
```

Keep the printed `plan` digest as `$key` in the original brief, outside the mutable result log.
Plain `--freeze` computes the key outside Git. Include `--repo` to validate project materials and
`--ui-plan` to check the UI key, count and every state against the full editor and device inventory.
This step reads plans only. It never uses ADB or an APK. Keep at least four pairs with identical
sizes and locales within each pair. The final run checks the same inventory again. A scope change needs explicit review.
Retain the prior key and reason.

For supplemental overlay rules, calculate `(Get-FileHash guards.json -Algorithm SHA256).Hash.ToLowerInvariant()`
and record it in the brief before testing. In a new plan also set `overlay_sha256` to that value.
Use the same file with `ui-review.py --overlay-guards guards.json` in the editor cycle. Keep the
per-image measurement JSON for every state in a guarded matrix, including all Android captures.

For games with cutout support, include `"cutout_profiles": ["gameview-tall-en"]` using real profile IDs
in a new plan. Check the [measured inset](ui-review.md#cutouts-and-safe-roots) at the editor gate.
On older frozen plans supply `--cutout-profile gameview-tall-en` to both editor and final verification.
Repeat it for each additional supported profile with a measured inset. Keep any Android ID for
the device stage only. The command line can add checks to the pinned set without removing any.

If no simulator fits the original sizes, retain all pairs and include the separately frozen
[extra simulator run](ui-review.md#when-no-simulator-fits-the-frozen-sizes) in both checks
with `--cutout-review inset.json --cutout-key <extra key>`.

### Verify the queued source before launching Unity

After committing and pushing a delivery, take the full revision and branch from the
handoff. Never replace the expected revision with whatever happens to be checked out.
Run the following before starting a costly review and again before handoff.

```powershell
python -B "$tools/final-review.py" final-plan.json --freeze --repo $game --ui-plan review.json --expect-revision $queuedSha --origin-branch $branch
if ($LASTEXITCODE -ne 0) { throw "Source preflight failed" }
```

Supply the short branch name, for example `review/level-fix`. The branch option reads
the exact ref on origin without fetching, switching, pushing or launching the editor.
If omitted, the remote is unverified. The pinned preflight and final verification reject
staged, unstaged or nonignored untracked changes in Assets, Packages and ProjectSettings.
Preserve existing work and reconcile the cause before retrying. Review ignored and external
build inputs separately. A clean checkout is not proof of playability or an APK receipt.

## Unity first

Finish every page in Play Mode, including all states and profiles. Check nested tips, HUD text
metrics, icon silhouettes, counters and + badges. Fix all findings, repeat affected flows across
every consumer of shared components, and obtain an independent complete GameView pass on the
exact revision. Keep Build, Android and installed-device checks pending until then. Record the
full UI digest without its count in `$uiKey` and use the [measurement format](ui-review.md#gameview-before-an-android-build).

```powershell
python -B "$tools/ui-review.py" review.json --redesign --gameview-only --plan-key $uiKey
if ($LASTEXITCODE -ne 0) { throw "Stop before build, installation or APK testing" }
```

Verify the independent reviewer's `GameView-Review:` receipt, associated report, full digest,
total count, Unity count and actual Git HEAD. Only then proceed to the authorized build.
After a source change, recheck affected behavior in Unity first. Regain the required
exact-revision approval once the combined candidate is ready, before rebuilding.

## Comparing repeated QA cycles in LogicAtlas

For each card in a prevention ticket, run the read-only summary on the full history.
In a signed-in runner use the same Python environment as LogicAtlas (`la.Client` on
the module path, existing `LA_URL` and `LA_TOKEN`). Do not print or export credentials.
Offline, supply the JSON response from `GET /api/tasks?history=<task UUID>`. A summary
board with only the first and last events cannot establish elapsed times or recurrence.
The history may have compact fields when they include the actual column changes
and QA verdict details. If a projection omits these fields or the response is
an incomplete page, fetch the full card history for the same task and rerun only
the summary. Use this also to replace an older empty summary made from compact events.

```powershell
python -B "$tools/qa-cycles.py" --task $taskId --split-at $rolloutTime
python -B "$tools/qa-cycles.py" --history "$evidence/history.json" --split-at $rolloutTime
```

If an editor lease spent time waiting, use `python tools/qa-cycles.py --slot-log SESSION.log`
on one local NeoXider Codex session with numbered JSONL events. The summary counts known
completed polls and sums their waiting durations without exporting command lines, PIDs or
transcript text. Each reason counts probes, not seconds. Multiple reasons may overlap.
Keep this diagnostic separate from run accounting. A session can span several leases,
parallel waits can overlap and incomplete logs cannot establish the exact idle fraction.
Never attribute a whole run's token consumption to waiting on this basis.

After repeated resource waits record the checkpoint, blocked resource and measured delays
on the existing improvement ticket. Prefer scheduler-managed waiting before a fresh model
launch. Never acknowledge unfinished work, restart a live agent or disable quota reserves.

For periodic audits, request `agent_runs` with a task, an overlapping `since` in epoch seconds,
and limit 200. Process its data object before sending results to a model:

```powershell
python -B "$tools/qa-cycles.py" --runs runs.json --task-id $taskId --after-id $lastId
```

Pass through `kind`, `via`, `api_usd` and `price_source` from agent_runs, even when reducing the payload.
The `priced` object totals each price source separately within its work category.
Show the number of priced runs and `unpriced_runs`. Missing source or amount
leaves a run unpriced. An API estimate cannot establish the bill for a subscription.
Each `empty_failures` ID is a failed record with zero reported seconds and no
input, cache or output counts. Check the assignment, current model route, runner
availability, warnings and reservation history before retrying. Do not infer why
the attempt failed. Do not start a second worker while the first is queued.
If the same condition persists, route the evidence to the existing owner and
resume from the last verified checkpoint when the condition changes.

A row returned with a matching task ID can come from an indirect chat link.
Use `by_source` to separate task assignments, linked chats and unclassified work.
A chat ID takes precedence if the same run is repeated with incomplete metadata.
Missing samples do not produce a group. Missing values keep the corresponding
group totals unknown. Do not equate task time with a verified result. Check the
verdict and coverage independently, and compare only similar work.

Use a durable per-task cursor and include the previous scan interval for clock skew.
Count IDs once, including separate attempts on one job. Deduplicate IDs again when
combining tasks touched by the same chat. A linked chat may be older than the requested
window. Ignore those rows and report the exclusion count. Never add cache reads to fresh
input or reasoning to output. Keep absent counters null. Advance the cursor only after
persisting the complete delta. If the page is truncated, use a full export before advancing.

Use the actual rollout timestamp with timezone, or omit `--split-at` for one period.
Record sample sizes, median elapsed seconds, repeat and reopened IDs and the linked
skill commit on the prevention ticket outside its generated block. Use the same ID in
the next independent check. Compare equivalent work and disclose changes in scope.
A small sample or no comparable deliveries is inconclusive.

- Elapsed time spans the latest entry into work through the move into review. It includes
  waiting within that column. Unknown starts stay null. Count a submission by its end date.
  For comparisons use `within_period_count` and `within_period_median_s`, which exclude work
  already in progress at rollout.
- Legacy verdicts, blocked verdicts, released reservations and manual returns are separate.
  A release alone says nothing about whether a reviewer actually launched.
- Only a structured verdict can establish a repeat or a successful check of a specific ID.
  Reopening requires a previous explicit recheck. An unrelated PASS cannot clear an issue.
  The output is scoped to one card. For cross-card counts use the game's prevention ticket.
  This report cannot approve QA, change a card or authorize an APK.

## Prevention loop

Apply [QA-07](prevention.md) before planning and at handoff. Compare card
summaries with `prevention.py`. On returns enforce `--require-prevention`
at freeze and review. For new plans pin `require_interactions` and provide
the UI plan at freeze. A blocked review's named checks appear in
`observations` without closing their findings.

At intake, look up the latest human return and prior QA IDs for this component. Link them
to the existing check and list its other consumers before planning the affected scope.

1. Reproduce the smallest observable failure. Keep the input, expected outcome and original
   revision. Decide whether the cause belongs to the game, shared tooling or both. A style
   preference applies to its approved design. Promote the measurable failure across games.
2. The developer fixes the cause where authorized. For a missed case, add a reproducer to
   the shared check or a focused interaction to the game. Pair the previous failure with a
   good control. For false alarms, include a real defect the check must still catch.
3. Check both cases and one affected sibling at the relevant scale. For a caption, inspect
   glyph ink after font fallback, lock/count plates, cutouts, and a long localized caption.
   For a timed sequence check raw frame integrity before assessing the actual movement.
   A passing geometry check still needs direct inspection of matching frames.
4. Verify the pushed tool revision and the version that the next agent will use. Update
   the shared instruction only if the workflow changed. Record one line in the existing
   issue with ID, cause, old failure, control, game/tool revisions, evidence and next check.
   If permissions or ownership block the fix, link one actionable report to this issue.
5. Independent QA runs the scoped check on the next applicable candidate. Reopen the
   original ID if it escapes again. Keep the game outcome, tool test and human decision
   distinct. Never carry a visual pass between revisions or modify a frozen plan silently.

## Run and repair by ID

For projects with a signed APK size policy, pin `"size_budget":"70-100"` in new plans.
Use [the signed size check](mobile-build-and-size.md#5c-verify-the-exact-apk-before-handoff)
and keep the exact JSON receipt. For an existing frozen plan add `--size-budget 70-100`
at verification without changing the plan key. The verifier checks the actual byte count,
thresholds and exception before device access. Independent QA reviews the reason for
any exception and checks that required architectures, features and visual quality remain intact.

- Record each defect with check ID, steps, profile, expected and measured actual behavior, revision,
  APK hash when built, evidence and next owner. For several findings on one check use stable suffixes.
  Return all open IDs together. Repair the root cause, replay the same steps and affected neighbors
  and capture before/after. Reopen the same ID on recurrence. Tool failures follow the bounded QA
  rule. Keep blocked items open and continue unaffected work.
- Verify every level through playable input, legal completion, progression and relevant loss/retry
  paths. A catalog, solver or forced win alone cannot establish gameplay. Include Play Mode and Test
  Runner reports, actual controls, pause/restart, interrupted transitions, persistence and boundary
  levels. Measure audible output, settings, background/resume behavior and repeated events. Inspect
  animation and VFX onset, middle, end, interruption and cleanup with timed captures or traces.
- On the final source revision, check the build inputs against Git including local changes,
  BuildReport, error count and build log. Record revision and hash at build time. Save successful
  [apk-check.py output](mobile-build-and-size.md#5c-verify-the-exact-apk-before-handoff) as UTF-8
  `apk.json` with the requested package, signing and other constraints. Use the same signed file
  throughout. Install only on an authorized device, preserve saves and retain install and launch
  logs. Exercise the game on that target. Identify emulator vs physical device explicitly.
- Independent QA reruns the frozen matrix on that candidate. Rebuilds invalidate final evidence.
  Keep earlier results for diagnosis only. Each [UI capture](ui-review.md) adds `"target":"android"`
  or `"target":"gameview"` and `"apk_sha256":"<candidate hash>"`. For GameView this identifies the
  paired candidate. Use full Git HEAD in every `revision`. Re-run `ui-review.py --redesign` with the
  original UI key and inspect the paired originals and interaction traces.

Write `final-run.json` with one result per check and level. Paths resolve from its directory,
UI images from their own manifest. A single measured trace may cover multiple IDs. Point to the
individual event, timestamp or test in each note. This example omits the remaining rows.

```json
{
  "revision":"<40 lowercase hex>", "apk_sha256":"<64 lowercase hex>",
  "review":"review.json", "apk_check":"apk.json",
  "playmode":{"xml":"playmode.xml", "revision":"<40 lowercase hex>", "sha256":"<XML SHA-256>"},
  "results":[
    {"id":"level:01", "status":"pass", "revision":"<40 lowercase hex>",
     "apk_sha256":"<64 lowercase hex>", "evidence":"play.log",
     "note":"00:21 won through input, 00:25 level 02 opened"},
    {"id":"FX-1", "status":"fail", "revision":"<40 lowercase hex>",
     "apk_sha256":"<64 lowercase hex>", "evidence":"win.mp4",
     "note":"00:04 second burst on resume"}
  ]
}
```

Save the actual Unity Test Runner Play Mode NUnit XML for this revision. Compute its SHA-256
with `(Get-FileHash playmode.xml -Algorithm SHA256).Hash.ToLowerInvariant()`. Attach that report
and check that the expected suites ran. A green process exit with zero discovered cases is a
coverage defect. Check package resolution, assembly definitions and discoverability, then rerun.
Keep failed, skipped or inconclusive tests open. A standalone engine simulation is separate evidence.

## Animation evidence

Check every applicable movement against [reference motion](motion-parity.md)
before the Unity verdict and again on the final device version. Include a distinct
record for every actor and board interaction in scope. Layout checks alone do not
establish movement quality. Keep missing or inferior events open.

For new deliveries with movement or reward effects, freeze their motion key and
the approved reward inventory in the final plan. Record the route IDs and chest
or prize type from the specification and actual claim handlers before collecting
clips. A release check for a level chest and a daily task chest can use this scope.

```json
{
  "motion": {
    "key": "<key from motion-parity.py --freeze>",
    "reward_routes": {"level.chest": "chest", "daily.tasks": "chest"}
  }
}
```

Pass `--motion-plan motion-plan.json --require-motion` when freezing the final
plan, alongside any required UI and project preflight arguments. The approved
inventory must match the typed routes in the motion plan. Provide an empty map
for a scoped movement review with no reward routes. Keep earlier plan keys and
record any additional approved scope as a new plan.

During final verification add `--require-motion`. The run manifest carries
`"motion":{"plan":"motion-plan.json","report":"android-motion.json"}`.
The independent motion report identifies its reviewed revision, `target` as
`android`, and the tested `apk_sha256`. Keep the actual capture and reference
clips alongside it. The tool rechecks the frozen inventory, scope, revision,
tested APK and [runtime claims](motion-parity.md#runtime-claim-evidence).
Reuse the earlier GameView report for the Unity
decision. The final gate uses evidence from its authorized Android test. It
decodes the clips after the other offline checks pass and before device queries.

## Rewarded video boundaries in Play Mode

For capped inventory or daily rewards, check the [lifecycle traces](rewarded-boundaries.md)
as well. Include the last available grant, a full inventory, cancellation, failure, duplicate
callbacks, a persisted restart and a small clock rollback across the daily reset.

When the specification says **zero blocks all plays** and defines an offer event
at visibility, exercise caps 0 and 1 in an isolated test profile before submission.
Use the game's test ad provider, no real ads, billing or production analytics.
Keep the user profile intact and restore temporary settings. Check the first
request with a missing counter, then repeat without a reset. Start each cap with
fresh counters, enough room for both grants and all other gates satisfied.
Record actual outcomes for each profile, including a denied attempt. Complete
the stub whenever it opens. Check pause/resume, cancellation, cooldown, saved
state and the local day boundary separately.

The JSON root contains `revision` (full commit), `review` (run or review ID),
`ui` (frozen UI key) and `profiles` keyed by exact GameView ID. Generate separate
evidence for each placement. For each profile record two arrays of four rows
each, keyed by `cap` (0 or 1) and `j` (1 or 2). Example rows for one eligible play:

```json
{
  "shown": [{"frame":120,"cap":1,"j":1,"visible":true,
             "delta":["ad_rv_offer {placement=bonus}"]}],
  "cap": [{"frame":180,"cap":1,"j":1,"prev":2,"after":3,"ad":true}]
}
```

Capture the analytics delta from immediately before opening the offer through
the settled **pre-click** frame. Include the exact placement and reset the delta
for each appearance. A click-time or rolling trace does not prove an impression.
Keep the raw event, frame and input logs for independent inspection. Record
`prev` and `after` as measured integer balances and `ad` as the observed stub state.
Supply the revision, identity, placement, grant and all planned profiles from
the independently reviewed brief. Repeat --profile once per required viewport.

```powershell
python -B tools/rewarded-boundaries.py ads.json --placement bonus --reward 1 --revision $sha --review $review --ui $uiKey --profile gameview-phone --profile gameview-tablet
if ($LASTEXITCODE) { throw "Inspect blocked grants and offer timing before delivery" }
```

Exit 1 identifies behavioral failures and exit 2 invalid evidence. Expected grants
are computed independently from the cap and attempt. Never infer a pass from a
missing event log. This narrow check cannot replace a full Play Mode run or
independent review. If the title defines different cap or telemetry semantics,
use its own explicit contract.

## Preserve Play Mode coverage across repairs

Choose a previously reviewed, complete Play Mode NUnit XML as the baseline. Verify its
assembly selection and full test names against the approved scope and current project.
For a new plan merge the JSON field from the first command into the plan before freezing.
Include newly required cases, including all parameter values. Keep the approved baseline
and plan key outside the submission. Do not derive the required list from a candidate
that is still under review.

```powershell
python -B "$tools/playmode-scope.py" approved.xml --inventory
if ($LASTEXITCODE -ne 0) { throw "Invalid test inventory" }
python -B "$tools/playmode-scope.py" approved.xml --check fresh.xml
if ($LASTEXITCODE -ne 0) { throw "Incomplete Play Mode run" }
```

At an explicitly required full gate compare the final editor suite against the
baseline. During repair check only the named selection with `--focused`. Keep the
original plan unchanged. A missing, renamed or duplicated NUnit `fullname` requires
investigation. Review intentional replacements explicitly. Additional passing cases
are allowed. Preserve the expanded inventory for the next cycle. When `playmode_cases`
is frozen in a plan, final verification also checks every required name in the hashed XML.
The standalone comparison only checks coverage and outcomes. Verify the SHA, test execution
in Play Mode and independent Unity decision separately before any Android work.

## Verify and hand off

Use Python 3.9+, Pillow, Git and ADB. Set `$game` to the game checkout, `$apk` to the verified
artifact and `$serial` to the tested ADB target. Keep the game running in the foreground. Finish device prompts and return to a playable game screen before checking. A matching installation behind a system dialog cannot pass. Supply `--adb $adb` if needed.

```powershell
python -B "$tools/final-review.py" final-plan.json --plan-key $key --run final-run.json --repo $game --apk $apk --serial $serial
if ($LASTEXITCODE -ne 0) { throw "Final evidence incomplete or invalid" }
```

When using supplemental rules, append `--overlay-guards guards.json` to this final command.
For a previously frozen plan without `overlay_sha256`, also pass `--overlay-sha256 $guardHash`
from the original brief. Never regenerate the trusted digest from the received evidence.
The verifier rejects an absent file for a pinned plan and rechecks both targets.

The final command requires a shared Git and Unity root, a committed Assets tree, local tracked
Unity markers, GDD, approved TZ, recovery index, schema-1 manifest and additional text materials.
It rejects edits to these documents or tracked recovery content relative to the tested commit,
common generated cache directories and build dumps, and a missing or case-mismatched package.
Reviewers still verify completeness, relevance, size and owner approval of those materials.

The verifier checks Git HEAD, local APK CRC and SHA-256, signed receipt, every result and
nonempty evidence path, strict UI audit and live `pm path`, `sha256sum` and `pidof`. It never
installs or launches the game. Split packages and unreadable installed bytes cannot pass.
Exit 1 reports findings or blocked device checks. Exit 2 reports invalid inputs or changed scope.
Only exit 0 **during verification** prints `Final-Review:`. The count sums checks, levels,
UI state/profile pairs and one live installation check. Inspect the sources and evidence directly.
The verifier cannot establish build provenance, trace contents, player experience or reviewer identity.

Attach a Markdown audit with the exact successful `GameView-Review:`, `Final-Review:` and `UI-Review:` lines,
reviewer, device and OS, measured totals by area, per-ID results, measurements and links to the
plan, run, build/install logs, APK receipt, tests, paired frames, sound and motion evidence.
Label estimates separately. On failure attach the open ID list and latest diagnostics without a
success line. Keep raw artifacts and private device IDs local. Only a complete independent pass
without open defects goes to the owner for final acceptance.

## After owner acceptance

Repeat this step for each handoff. Final QA is read-only. A green report, an uploaded APK,
a selected design or a quiet owner cannot trigger removal.

1. Record explicit owner confirmation of completed handoff for that game and revision.
   Keep the active QA install until then. Check whether cleanup is authorized for the
   specific disposable BlueStacks instance and test installations.
2. Read `android.packages` from the accepted commit's `Reconstruction/project.json`.
   Match exact case-sensitive IDs to test install records and installed packages on
   that verified BlueStacks instance. A port, prefix, display name or package list alone
   cannot establish ownership. Never target a phone, another emulator or a different instance.
3. Preview the precise instance and obsolete IDs. Exclude active games, open tasks, current
   tests, shared IDs, requested retained builds, unknown installs and any saves to preserve.
   In case of ambiguity leave the installation intact and report why.
4. Use the authorized cleanup tool separately after checking the preview. Recheck the target
   and active work before removal. Verify each removed ID is absent and protected installs
   remain. Record removed, skipped and failed items. An already absent ID needs no further
   action. Never reset the emulator, sweep packages or clear unrelated data.
