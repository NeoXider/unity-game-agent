# Task: [TASK-NNN Name]

**Status:** planned | in_progress | verifying | done | blocked  
**Feature:** [../Features/FEAT-NNN-name.md](../Features/FEAT-NNN-name.md)  
**Created:** YYYY-MM-DD HH:MM  
**Updated:** YYYY-MM-DD HH:MM

---

## Purpose

[Small shippable behavior or implementation step.]

## Scope

**Included**
- [Specific work]

**Excluded**
- [What must not be changed]

## References

| Reference | Source | Reuse mode | Notes |
|-----------|--------|------------|-------|
| [Existing code/package/sample/game reference] | [path/link] | direct reuse/adapt/reference-only | [how it informs this task] |

## Affected Files

- [Assets/...]

## Implementation Steps

- [ ] [Step 1]
- [ ] [Step 2]
- [ ] [Step 3]

## Acceptance Criteria

- [ ] [Concrete pass condition]
- [ ] [No unrelated behavior changed]
- [ ] [Serialized fields/prefabs/scenes preserved unless explicitly migrated]

## Verification

- Verification Driver: CompileConsole | PassivePlayMode | ScreenshotOnly | EditModeTest | PlayModeTest | ScenarioRunner | InputInjection | BuildOrBrowserE2E | ManualOnly
- Tests Required: EditMode | PlayMode | Both | Not Needed
- Scope: [changed behavior, dependencies and exact test names or reason to skip]
- GameView: [route/profile pairs, separate from NUnit]
- Reuse: [source, SHA, verified scope and gaps]. Full run only with [significant impact, explicit request or required stable candidate].
- Regression/contract protected by each test: [named behavior and realistic failure] | Not Needed
- Test Value Gate: pass | rejected; reason: [why this test provides signal beyond implementation details]
- Screenshot Required: yes | no | on-failure
- Automation Gap: none | [missing hook/test/driver task]
- Max QA Attempts: 2 before degraded report and continue
- [ ] Compile/import: pending
- [ ] Console before/after: pending
- [ ] Play Mode: pending or skipped reason
- [ ] Runtime driver executed: pending or skipped reason
- [ ] Changed behavior checked: pending
- [ ] EditMode tests: pending or skipped reason
- [ ] PlayMode tests: pending or skipped reason
- [ ] Screenshot: pending or skipped reason
- [ ] Tests/build validation: pending or skipped reason
- [ ] Project structure audit: pending or skipped reason
- [ ] No tracked Editor Builder or test-side asset/scene mutation: pending

## Evidence

- Touched files: [list]
- Console result: [summary]
- Verification driver result: [summary]
- EditMode test result: [summary]
- PlayMode test result: [summary]
- Screenshot(s): [path]
- Notes: [important observations]

## Rollback Risk

[Low/medium/high and exact rollback surface.]
