# QA-07. Repair escaped defects and verify the next delivery

For a human return, repeated QA finding or false validator result, start on the
existing task with [QA-06](test-selection.md#qa-06-start-with-the-failed-event).
Respect ownership, pauses, independent review and frozen plans.

## At intake

Read the feedback, specification and source evidence. Reproduce the first
failing action on the old revision and check the current candidate. Distinguish
a defect, a gap in the evidence and a design choice.

Collect one complete [QA summary](final-review.md#comparing-repeated-qa-cycles-in-logicatlas)
per source card in an authorized runner session or use local history files.
For a return in the current GameView scope, archive the reviewed outcomes from
each attempt with the [verification planner](test-selection.md#reviewed-gameview-outcomes)
and rerun the failing profile and its affected neighbors.
Use UTF-8 output, for example in PowerShell 7.

```powershell
python -B tools/qa-cycles.py --task $cardA > first.json
python -B tools/qa-cycles.py --task $cardB > second.json
python -B tools/prevention.py first.json second.json
python -B tools/prevention.py first.json second.json --routes routes.json --require-routing
```

Compare examples before merging. The same label can refer to a different
component on another card and its meaning can drift on the same card.
For confirmed common causes add a mapping to the team's existing registry.
Use the task IDs from the summaries. Preserve ambiguous originals and clarify
them on the existing card. Route each cause to an accountable owner with one
existing ticket and a concrete reproduction. Create a task only when needed
and authorized.

```json
[
  {
    "cause": "timed-entry",
    "sources": ["card-a/draw-1", "card-b/event-9"],
    "owner": "economy",
    "ticket": "PROJECT-42",
    "reproduce": "Tap a still-visible purchase at the closing second and inspect balance and entry date"
  }
]
```

The command is read-only. Exit 2 means invalid evidence. Exit 1 means missing
routing when required. Exit 0 confirms the analysis ran. Only an authorized
reviewer can approve a game. Identical reviews count once. Unrelated or legacy
verdicts cannot clear an ID. A blocked review can document one recheck but
cannot clear a finding. Reopening requires a subsequent failure of a previously
checked ID on the same card. Reconcile human feedback separately using the
original links. Never infer a server verdict from a comment.

## Repair in the same assignment

- The integrator fixes game behavior. The owner of a missed shared check adds
  a regression and updates the versioned tool, instruction or workflow where
  authorized. QA supplies the failing input and stays independent. Escalate
  specific missing rights, dependencies or owner decisions.
- Prove that the new check catches the old defect, a good control still
  passes, and another consumer of the same component is covered. For a false
  alarm, preserve a true positive. Use existing evidence when valid.
- Record the original issue, failing and control results, affected sibling,
  commit, pushed remote revision, and version read by the next runner. Check
  effective inherited and stage instructions. On the next applicable delivery
  independently verify the reproduction and reopen the same issue on a new
  failure. Keep the tool result separate from the game verdict.
- For timed rewards verify the last second, exact cutoff, stale tap, day roll,
  rollback, background, missed days, persistence, win and loss, cap and zero
  eligibility. Verify the configured grants and sum, matching UI, analytics
  and notifications. Use an uncapped, funded account to isolate a deadline
  failure. Inspect reveal, result and dismissal separately. A direct callback
  covers a handler. Test real hit targets and transitions independently.

## Freeze the prevention checks

For new UI plans use [strict input checks](ui-review.md) and add
`"require_interactions": true` to the final plan. Mark each passive screen
with its reason. Supply the paired `--ui-plan` at freeze time. For returned
work add a `prevention` list to the existing final plan. Reuse scoped check
IDs in `checks`. Each must describe its actual expected behavior.

```json
{
  "require_interactions": true,
  "prevention": [
    {
      "cause": "timed-entry",
      "ticket": "PROJECT-42",
      "original": "PROJECT-42, attachment 2, cutoff at 20:00",
      "author": "integrator",
      "repro": "closed-tap",
      "control": "last-valid-tap",
      "sibling": "next-day-claim"
    }
  ]
}
```

Pass `--require-prevention` to both freeze and verification with
[final-review.py](final-review.md). Record the independent account ID in
`run.reviewer`. In each mapped result include `evidence_sha256` for the
actual file under the run folder and `observation` identifying the action and
measured outcome, with a frame, event or timestamp. Several distinct events
may use one recording. The same observation cannot satisfy three checks.
The reviewer must inspect the evidence. LogicAtlas authenticates reviewers
and enforces the review reservation. The local tool checks consistency only.

Keep signed and frozen legacy submissions intact. Use a supplemental scoped
check until the owner authorizes a changed plan. Never convert an intermediate
check into final acceptance. The Android and independent release rules remain
in force.
