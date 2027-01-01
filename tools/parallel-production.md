# Parallel game preparation through LogicAtlas

This workflow is opt-in through the production materials template or the board's explicit
instructions. It prepares assets while GDD is under review and separates presentation work
from rules and simulation. The coordinator configures and verifies. The assigned workers
generate, check and deliver their own work on their cards.

## Completed materials

Before creating work confirm the [route and actual lease](dispatch-check.md).
When the last delivery is complete, read a new full snapshot with all
descendants. Confirm handoffs and verify that there are no open decisions,
active workers, held tasks or missing evidence. Preview the housekeeping step.

```powershell
python -B tools/parallel-production.py board.json --finish-materials $gameId
```

The proposed batch moves only the completed materials group to stage history.
Review and apply it through the same scoped dry run and confirmation as other
production batches. Child records, file links, questions and game decisions
are preserved. Future material changes reactivate the same group in the
batch that schedules the changed lane. With identical inputs leave the
group in history. Do not move a live workspace merely to change a counter.

## Execution boundaries

- One game, one Unity repository, one integration owner. Keep its assigned checkout and device
  lease. Never create an extra Unity project or relax the project's locks to increase throughput.
  Run `unity-slot.py` from the assigned repository. A matching `Reconstruction/project.json`
  game ID in another running checkout returns `game_copy_active`. Keep that Editor under its
  current owner's control and coordinate access to the assigned project through its lease.
- The **Materials** child is a work package of type project, without a Unity folder mapping,
  game source, publishing rights or its own Git repository. The built-in runner resolves the
  nearest project. Unmapped preparation jobs use their separate, already configured agent
  workspaces and job scratch directories. Check this separation before use. If the mapping,
  permissions or workspaces do not support it, keep the jobs queued and record the reason.
  Do not point two agent folders at one checkout. Do not copy source trees.
- The producer supplies a short self-contained brief, the source card ID, input commit and
  permitted evidence links. Jobs use the material in their own card, not arbitrary local paths,
  another agent's private history or a different project. No editor, Git writes to the game,
  installation, APK, payment, publishing or product acceptance in these preparation jobs.
- Available slots, per-project limits, independent reviewer requirements, holds, role access,
  model restrictions, licensing and owner approvals remain in force. Separate tasks can be
  ready together even if no agent is currently available.

## Release ready tasks

The creator of the GDD runs this step when a first usable draft exists, **before** handing it
to independent QA. Include the loop, first screens, at least one concrete interaction, the
mood and the events. The spec author repeats on changes. For an existing approved spec skip
GDD reconstruction. The developer runs the step at the start of implementation once the
specification and UI contract are known, then repeats on a selection or relevant correction.
Do not start this process from a QA lease, a pause, or a preparation worker.

Save the data object of LogicAtlas list_tasks(detail="full") as board.json. For multiple
pages combine only the same revision, include all parents and siblings and keep
next_cursor null only after the final page. Check the game, stage, worker and any existing
child work modes with workspace_get_work_mode. Never activate held work. Read the actual
card, source, permissions and branch before creating brief.json. Example values below are
illustrative. Use the actual IDs and complete commit.

```json
{
  "game": "game-card-id",
  "source": "producer-task-id",
  "revision": "0123456789abcdef0123456789abcdef01234567",
  "mode": "active",
  "loop": "Select two free pieces, remove a matching pair, open the next layer.",
  "screens": "Home and first board. Portrait. See the attached layout and route table.",
  "style": "Lacquered wood, warm light and clear numbers. Use only original art.",
  "music": "One menu loop and three gameplay loops. Support ducking and resume.",
  "mood": "Quiet and warm, distinct layers for the last twenty seconds.",
  "events": "select, invalid, pair, streak, win, reward",
  "sound": "Short clean taps and success accents. Limit rapid repeats.",
  "approved_spec": "approved TZ revision and link, required for development",
  "motion_reference": "GDD clips and timeline links, roster, expected timing and limits",
  "interface": "BoardState, ScoreChanged(int), PairRemoved(ids), time, error and empty states"
}
```

Include the actual required profile sizes, state examples and evidence links in the relevant
fields. Use an optional `excluded` object only for a documented owner or specification exclusion,
for example `{"music":"TZ section 6 excludes music"}`. Keep the old packages where they exist.

```powershell
python -B tools/parallel-production.py board.json brief.json
```

Inspect the emitted JSON. Submit only `batch` with LogicAtlas batch_tasks after checking its
targets and scope. The first call is a dry run. Verify the preview and submit the same payload
with dry_run false, confirm true and its fingerprint. Re-read state on a revision conflict.
Do not submit a null batch or independently create a second set of tasks. Record task IDs and
the input stamps on the parent. Verify that the queue leased the expected agents and each
generated file came from its assigned job. The tool does not send requests or impersonate a worker.

The game template parks tasks in project_todo. Only the design task sits inside
the decision process. Keep that process and its human-only column separate from the
audio and presentation workflow. Never skip approval or have a worker vote. The same planner can also prepare an existing
game with no materials template. Reuse an existing design choice. On changed inputs, reconcile
only affected tasks, preserving prior decisions, receipts and evidence. A task in gf_history
may be reactivated with new inputs. For a held, active or human-owned item, do not overwrite
work or change the decision. Send a scoped delta through its current card and recheck.
The input stamp binds the meaningful brief fields rather than invalidating every asset on
unrelated commits. After a change, verify the affected behavior, dependencies,
previous failures and gaps on the current revision. Apply [QA-06](test-selection.md#qa-06-start-with-the-failed-event)
before a long queue. Keep required full independent Unity QA for the stable
candidate, explicit requests and changes with significant cross-system impact.

## Deliveries and integration

- Design follows [five-pair selection](ui-redesign.md#five-pair-logicatlas-selection), with
  the owner's choice recorded on the card. Do not repeat an approved contest.
- Music and SFX use separate original generation jobs through Sound, with event mappings,
  source provenance, duration, level, loop or one-shot, overlap, transitions and playback
  checks. Respect project-specific authorized providers. Record a capability blocker when
  unavailable. Never substitute unlicensed or placeholder sound.
- The animation worker studies the source motion and timing, establishes a per-event
  parity plan and delivers pose and effect assets plus a tested playback contract.
  Before style approval, prepare movement specifications and review fixtures only.
  After integration follow the [motion comparison](motion-parity.md) procedure on
  actual recordings. A preview is not a runtime test.
- The UI worker supplies layouts, view code, event bindings and test fixtures against a stable
  interface. Without a selected style, implement the neutral presentation contract only.
  The mechanics owner supplies domain code and tests. Only the integrator applies changes
  to Assets, Packages, ProjectSettings, scenes, prefabs, serialized assets and .meta files.
- Non-design preparation workers attach the actual versioned package and a manifest with
  the assigned task, input stamp, SHA-256, event/state coverage, open limitations and checks.
  Record the handoff in gf_history. That state only signals availability for integration.
  Never mark the game ready or approved on this basis.

### Resume work from the card

At handoff, record the task and run IDs, source SHA, role, accepted plan key,
completed case IDs and links, latest blocker, and first unfinished action. A new
worker starts with that record and the delta. Read long transcripts and earlier
raw evidence only for a named gap. Reuse an existing lease or checkpoint before
retrying. Keep the independent reviewer separate from the author.

Measure elapsed queue time, active execution and review time separately, including
the reason for interruption or repeat. Keep input, cached input, output and cost
by run when the provider supplies them. At each handoff post one short update in
the project language. Start with the outcome, who acts next and their next action.
Name any open exception, including a later finding on a linked card. Link the
full record with the role, SHA and scope instead of repeating logs. If a verdict
exists, state it with its scope and limits. Distinguish author checks, independent
QA and human acceptance. Ask for a human decision only when one is pending.
Report a job's completion separately from its verdict and the owner's decision.
Measure timing and cost from the corresponding run records.
Polling, frame counts and estimated token prices do not establish progress or
actual cost.

### Receiving a large package

For LogicAtlas MCP use [material_transfer.py](material_transfer.py) from the installed
skill's tools directory inside the assigned worker's existing client. Pin the source card,
stored file URL, exact size and SHA-256 from the producer's handoff. Select a fresh private
staging path in your own scratch. Keep room for two local copies during verification.
The callback must return the full result of the supported MCP work tool, including
`ok` and any error status. Do not export credentials, proofs or file bodies to chat.

```python
from material_transfer import download

receipt = download(lambda name, args: mcp_work.call_tool(context, name, args),
                   card_id, stored_url, expected_sha256, byte_count, staging_path)
```

The helper keeps the last page proof in memory. On HTTP 409 it refreshes the card
index, checks the same URL and label, and retries the interrupted page with the
server-issued proof. If one response lacks its page proof, the helper discards
its bytes and requests that page once more without advancing the offset (at
most three such retries per file). A second omission stops the transfer.
It also stops on a missing or ambiguous item, changed bytes,
permission denial or exhausted retries. Reconcile the original producer card.
Avoid duplicate uploads, splitting packages for revision conflicts or alternate
access paths. A failed final receipt can leave a verified file at the chosen path.
Inspect the receipt status before retrying. Confirm reading separately only after
actual inspection. Treat archives as untrusted data and check their contents before
any extraction.

### Reusing an unchanged package after an input change

When the planner requests reconciliation, the original producer checks the new
brief against the delivered assets, timings and source changes. If still applicable,
attach a small additional JSON receipt listing the card ID, old and new input stamps,
archive SHA-256, checks and differences. Preserve the old manifest. The integrator
compares that receipt to the current plan and the already verified archive, includes
the receipt and its digest in the file inventory, and uses the new input stamp only
after the producer has confirmed compatibility. An input tag alone never establishes
compatibility. Resolve any missing coverage on the same task before integration.

### Integration check

Before final integration run the planner again against current state. Download the actual
attachments into a fresh staging directory, check who produced them and verify each receipt
and decision. Use one entry per lane shown in `inputs`. For an externally selected design
already tracked outside the package, verify the recorded choice, original files and URLs
separately. Compute verified status from reviewed evidence, never from a planned checklist.

```json
{"sfx":{"task":"card-id","input":"input:...","verified":true,
        "files":[{"file":"audio/sfx.zip","sha256":"full file hash"}]}}
```

```powershell
python -B tools/parallel-production.py board.json brief.json --check staging/receipts.json
if ($LASTEXITCODE) { throw "Incomplete materials. Resolve the specific discrepancy." }
```

Before publishing UI previews pin the delivered frame index, run
[verified-preview.py](verified-preview.py), and compare the individual actions
as specified in [UI review](ui-review.md#per-button-collisions). Retain separate
evidence for the designer output and the integrated runtime.

The check compares local copies to the supplied inventory. It cannot certify playback,
human choices, independent verdicts or the actual server state. Integrate in one checkout,
publish the common SHA and [verify affected integrations](test-selection.md). At a
required final gate check the agreed complete candidate in the editor and obtain
independent Unity approval before any Android work. Keep
the final device approval and publishing decisions with the authorized human.
