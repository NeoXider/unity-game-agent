# Rewarded grants across midnight, inventory limits and restarts

Keep the [daily cap and pre-click offer check](final-review.md) as the default CLI.
Run this additional mode for a capped resource with a fixed positive integer grant.
Use the approved revision, review ID, frozen UI key, placement, inventory ceiling,
grant and clock tolerance. Repeat `--profile` for every required GameView profile.

```powershell
python -B tools/rewarded-boundaries.py trace.json --mode lifecycle --revision $sha --review $review --ui $uiKey --placement bonus --profile gameview-phone --reward 1 --capacity 10 --max-rollback-sec 180
```

The JSON root contains `revision` (40 lowercase hex), `review`, `ui` (64 lowercase
hex), `placement`, `reward`, `capacity` and `profiles`. For each profile, populate
`profiles[profile].lifecycle` with these three isolated traces. Each trace has
`cap` (daily limit), `used_before` (zero) and ordered `rows`. Disable unrelated
cooldowns, regeneration and other grants. Keep the same save throughout each trace.

| Trace | Cap | Required row IDs in order | Actions |
|---|---|---|---|
| midnight | 1 | before, next, rollback, catchup | Claim just before and after local midnight. Roll back across midnight. Try again on the old date and once time catches up. Both retries must be blocked. Each of the three crossings must take at most `--max-rollback-sec` seconds in either direction. |
| inventory | 2 | fill, full | Start one grant below capacity. Fill it and try again. A full inventory must block the ad without using quota. |
| callbacks | 2 | skip, fail, complete, duplicate, restart, replay, fresh, retry | Skip an opened ad, fail another after start, then complete a third. Redeliver that success, kill and relaunch the app, read the restored state and replay the same success. One slot must remain unused throughout. Complete a fresh operation to consume it, then verify the next attempt is blocked. |

For midnight and callbacks leave capacity for one extra grant beyond all legitimate
grants. Capture local wall time at second precision, session ID and increasing frame
numbers within each session. Only `restart` changes the session ID. Record the last
balance before killing the app as its `prev` and the restored balance as `after`.
Use an injected test clock and the actual ad stub and persistence path.

Example settled row from callbacks

```json
{"id":"complete","operation":"c","frame":30,"session":"A","at":"2026-05-01T10:00:00","ad":true,"prev":2,"after":3,"grants":1,"used":1}
```

`ad` records a newly started ad, `grants` counts actual credit events during that
step, and `used` is the resulting daily quota consumed. Use distinct operation IDs
for skip, fail, complete, fresh and retry. Repeat the completed ID for duplicate and replay.
Only callbacks rows other than restart require `operation`. See the complete
synthetic fixture in [Lifecycle.setUp](test-rewarded-boundaries.py).

Exit 0 means the supplied observations satisfy the checks. Exit 1 lists behavioral
failures by profile, trace and row ID. Exit 2 means invalid or incomplete evidence.
Retain raw input, callback, save and frame logs for independent runtime verification.
