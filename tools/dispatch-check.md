# QA-08. Confirm the assignment before waiting

Observe an existing assignment with [dispatch-check.py](dispatch-check.py).
Use the authenticated runner's configured LogicAtlas Python adapter and environment.
The tool reads the board summary, profile and live server evidence. It does not send messages,
change permissions, alter routes, start work or record a verdict.

```powershell
python -B tools/dispatch-check.py --task $taskId --candidate $agentId --intent functional
python -B tools/dispatch-check.py --task $taskId --intent polish
python -B tools/dispatch-check.py --task $taskId --job $jobId --intent polish
```

Choose the intent from the agreed scope, independently of routing labels. Use
`functional` for an isolated behavior fix, `design` for concept or implementation,
`polish` for post-design integration and `final` for the final game loop.
Use `--snapshot` with a local object containing a full `task` and the public
`profile` fields from `agent_profile_get` for offline preflight only.
Keep tokens, prompts and conversation content out of snapshots.

## Before assigning

- Verify the project's decision, stage, active card and applicable owner.
  On a board with per-task design routes, `gf:design`, `gf:polish` and
  `gf:final` select that route in the work and review columns. An isolated
  logic defect can wait for an unrelated quota when it inherits one of these.
  Confirm the intended job and routing in the effective profile.
  Correct only a demonstrated classification mistake on a card you can edit.
  Never remove project, review, creative, resource or hold requirements to
  work around a limitation. A real design or polish task stays on its route.
- After approved design implementation put active final rework under the
  game's existing polish process. Use the template's work and QA columns
  (`doing`, `qa`) with `gf:polish`. Keep the applicable `gf:final`,
  `qa-loop`, `gf:unity-first` controls and existing decisions. Do not treat
  a signed playtest, a component fix, an empty material container or a
  closed technical request as the current production phase. Review the
  [completed materials procedure](parallel-production.md#completed-materials).
  Check the resulting game overview and the active leaf. Do not mark
  development, design or human approval complete to move a project right.
- On handoff check for an external claim still held on the review card.
  Re-read the task before acting. Confirm a distinct reviewer and current
  reservation. If the server requires a human decision, preserve the hold.

## After assigning

- Confirm the task ID, agent, job and fresh lease. `queued` and `resource-wait`
  do not prove a model started. Wait on that same job and work on unrelated
  authorized checks. Never repeat the assignment because observation expired.
- The `retry` reason and time apply to the observed task. Attempt entries include
  the server's `reason_code` and `next_action`. `queued-after-route-failure` means
  this same job is still pending after a provider refused the last attempt and
  the server reports no next retry time. Use that job ID and the typed failure when
  checking the scheduler. Keep an authorized retry or recovery on the same job.
  `completed-checklist-on-retry` identifies a possible delivery hold. If there is
  confirmed work left, record that work in the existing checklist without reopening
  finished checks. Verify the same job after the change.
- `active_dispatch` belongs only to the first displayed lease. Verify actual
  engine, model and effort against the requested profile. If routes differ or
  identity is ambiguous, reconcile them before crediting work. Check the
  process output and checkpoint before accepting results. For design verify
  actual image generation and every required file as well.
- On a reserved review use the reviewer's ID and the review activity. Do not
  credit work to the previous owner. When the profile is hidden or permissions
  are missing, report the missing evidence and preserve the assignment.
- `observed_wait_s` is the time from the assignment to its earliest observed
  attempt, excluding a preceding provider's runtime when that record is in
  the response. An incomplete response does not establish the full delay.
  A failed or limited attempt and a later lease can share one job ID.
- Inspect the end of a run separately from its deliveries. A cancelled wrapper
  can leave verified XML, a signed report or a completed transfer. Check the
  actual artifacts, reviewer and status. An independent component result does
  not grant release approval. An unreserved note cannot replace a required
  reserved verdict. No fresh run, expired heartbeat or missing evidence is
  sufficient reason by itself to retry.

## Automatic recovery of technical waits

`resource-wait` covers the computer, Unity project, editor slot, memory,
ownership probe and work folder. Let the runner recheck that resource.
`awaiting-heartbeat` means the server has already leased this assignment.
For `runner-recheck`, `reserved` and `awaiting-reviewer`, follow the existing
retry or review. Do not issue another assignment. A reply in a task thread
does not count as a worker. With no renewal in the first three quarters of
a lease, `check-heartbeat` asks for reconciliation. It does not revoke a lease.

On release of a resource, re-read the card, computer, job and checkpoint.
Use `unity-slot.py --wait 120` from the project for a bounded observation
and verify ownership again. If the only missing step is GameView, run its
interactive preflight. Reuse valid NUnit results. A queue, update, quota
window or unavailable editor needs a readiness signal, not a new owner
question or permanent `blocked` tag. Keep the previous verdict.

After a confirmed terminal result, compare actual artifacts, the original
review ID and source revision. For an authorized continuation without a
worker, reservation, retry, queued job or hold, use the server's existing
resume operation once per checkpoint. Verify a new heartbeat and first tool.
If a runner retains an abandoned project lock, let its recovery reconcile
the job, process **and** editor before releasing the exact lease. Never
unlink locks manually. A missing heartbeat or `no-current-lease` is
insufficient. Preserve owner questions, approvals, pauses and defect holds.
If the same checkpoint fails again, attach the cause to its existing issue.

## QA under a feature

`feature-qa` identifies a task, subtask or bug whose nearest work ancestor
is a feature and that has no active reviewer or queue entry of its own.
On LogicAtlas 2.0.21 the automatic and named queues can skip that child even
when its preflight says `awaiting_reservation`. Check the actual review scope
before resubmitting. Keep child work under the feature for a feature review.
If the workflow requires a separate review, follow an authorized path in
the same process and retain the feature link, candidate, author, evidence
and release dependency. Review the move preview before changing scope.
Verify the resulting reservation and first heartbeat. A diagnostic never
authorizes moving an approved card or bypassing the parent review.

## Review after a return

Compare the previous review queue, submitted revision, open finding IDs,
current reservation and proposed verdict destinations before a long run.
Use the server's review preflight when available. In the normal MCP context
compare `card.column`, `qa_review.column`, and `card.qa_loop.queue` with
`previous_id` and `previous_status`. A reservation can be issued even when a
previous failure belongs to a different stage. Confirm that the submitted
correction is linked to that failure. Verify the exact required set of IDs,
frozen plan keys, independent reviewer, and the next human gate. Preserve
additional changes in the report. Never omit an unresolved issue.

If the server rejects a completed submission, keep the original reservation
ID, SHA, XML, GameView results, report ID and hashes. Record the response
and reread the task before retrying. Do not change the workflow, omit a
human approval, rewrite evidence or impersonate the reviewer. On supported
servers let the same independent reviewer recover the undelivered decision
only when the original evidence still matches. Do not recover a pass by
inference. A changed source or invalid artifact needs a separate assessment.

Exit 0 means a clean routing preflight or a live observed lease. Exit 1 signals
a flag, wait or unconfirmed execution. Exit 2 means invalid or unavailable
inputs. None of these grants permission to build or release.
