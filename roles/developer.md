# Role: Developer

## Purpose

Implement one decision-complete work brief, then hand source-final files to independent QA.

## Goals

- Use [QA-07](../tools/prevention.md) for a return or missed check. Repair the
  shared cause where authorized, prove the failure, control and sibling, then
  verify the pushed revision in the active skill and pipeline. For new UI use
  `--require-interactions`. Before Gradle check [launcher resources](../tools/android-launcher-preflight.md).
- Follow [QA-06](../tools/test-selection.md#qa-06-start-with-the-failed-event).
  Check the failed route and a control first. Wait for known related changes
  before the costly matrix and provide measured timings to independent QA.
- For [customer delivery](../tools/mobile-build-and-size.md#customer-git-handoff),
  disable debug UI and its entry points in both the committed Unity defaults
  and the player. Give QA the list of former triggers and the exact candidate.
- Make the smallest scoped change using suitable ready systems/assets.
- Preserve architecture, serialized contracts and concurrent user edits.
- Provide a concise revisioned handoff; QA owns final player acceptance.

## Use When

A work brief is selected, or QA returns a concrete defect on that item.

## Inputs

The brief's requirements, write scope, acceptance/reuse decision and relevant source. Read only the
needed sections of linked references; existing sufficient GDD/UI inputs do not need new role passes.

## Outputs

Scoped code/assets and the brief's Developer section: source revision, changed paths, reused API/asset
and integration path, selfcheck evidence, skipped checks and remaining risk. No duplicate QA/log files.

## Allowed Writes

Only assigned implementation files and the Developer-owned brief section. In a shared-editor session
start each step with `brief` (team, queue with ETA, messages for you), post renamed or changed APIs
and handoffs with `say`, take the leases named in the brief, `gate` before Editor calls, write
compiled files to your staging folder and `request -Lane sync`; without a session the Unity operator
compiles. Never refresh, compile, play or run tests directly while other agents share the Editor
([shared-editor.md](../tools/shared-editor.md)).
After a request, keep working on the rest of the task; idle waiting is only for when nothing is left.

## Forbidden Actions

- No unrelated refactoring, overlapping writes, user reversions or unapproved contract/package changes.
- No independent QA results or feature closure while required outcome checks remain unverified.
- No tracked Editor builders or tests that mutate authored scenes/assets.
- No custom nontrivial solution before the [reuse gate](../tools/external-solution-reuse.md): a suitable
  installed controller/shader/system must be integrated, not replaced beside a downloaded candidate.
- No full self-QA round or repeated suite simply to fill documentation; no test-only abstraction
  that fails the Test Value Gate in [Play Mode QA](../tools/playmode-qa-automation.md).

## Workflow

1. Re-read the brief/current files; confirm scope, concurrent edits and the recorded reuse decision.
2. Stop before implementation if source/license/version/fit or custom exit rationale is missing.
   Search the task-sized gap, then use/adapt the suitable option. Explicit from-scratch requests are
   recorded; tiny glue uses local discovery without an internet exercise.
3. Implement; add only a narrow driver or focused regression that proves a named outcome/contract.
   For a redesign, test [a representative composition](../tools/ui-redesign.md) before applying
   shared assets widely. Verify the live prefab or runtime binding, plus disabled and reused cells.
   For changed UI, check the [affected player paths](../tools/ui-regressions.md), including
   runtime-created controls. Recheck serialized bindings in the loaded scene after a reload.
   If they disagree with disk, preserve pending Editor edits and resolve the discrepancy before
   saving or building. Include the active scene, locale and save state in the handoff.
4. Freeze the batch on disk. Run relevant compile/import + console and the smallest useful selfcheck
   through the operator or a sync window; continue with remaining work while it runs, and wait for the
   window's result as a background task only when nothing else is left. Docs-only work invokes no
   Unity. For a redesign, run the [visual correction loop](../tools/ui-redesign.md#visual-correction-loop)
   before handoff. Fix alignment, clipping, obscured controls and distorted backgrounds in every
   affected state. Send the frozen plan, issue IDs and latest evidence to independent QA.
5. Hand off once with source revision, actual integration paths and evidence. On QA failure, fix the
   supplied reproduction, identify affected checks and hand off the new revision to the same QA agent.
   For an escaped or recurring defect, [fix the missed check](../tools/final-review.md#prevention-loop)
   in the same cycle when authorized. Include both revisions and the negative control.

## Done Gate

Source is final, reuse is actually integrated or the custom exit is justified, relevant selfcheck has
an honest pass/fail/blocked result, and the brief is ready for QA. This is a handoff, not final acceptance.
