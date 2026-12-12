# Legacy L0 budget/deadline isolation repair

Owner-approved bounded repair after PR21 merge da0c51d3. No capability expansion.

## Root cause and minimal design
Task13 legacy execution enters execution_scope(max_calls=0) with no explicit state.
The generic12R context reuses and monotonically tightens the caller's limits; context
reset restores its identity, not its mutated fields. Composed execution already uses
an isolated zero-call child through ToolRegistry. Keep generic12R semantics intact.
Extract the existing zero-call scope into a shared registry helper and use it at the
L0 resume boundary. Child deadline is bounded by original plan remaining time and
parent deadline, without imposing a new default120s whole-plan limit. Existing tool
scope retains its original defaults. No provider calls are allowed inside L0;
cumulative parent attempts/embeddings/recovery observer and call/token/cost limits
remain untouched. No copying consent, resetting quota or refunding reservations.
Retain plan lease/reservation/cancellation/fresh permissions and conservative replay.
Confirmed related gap: legacy prepared tools did not check the inherited monotonic
execution deadline because only model_free tools used that guard. Check it before
and after all prepared durable handlers as well; an actual write that completes late
fails verification and remains ambiguous, never successful or automatically replayed.
Do not alter _resume_claimed or composed source revision/fingerprints; old configured
composed contracts remain valid. No automatic contract version migration.

## Acceptance and targeted verification
- Reproduce legacy parent max_calls/deadline mutation with real SQL/registry handler.
- Parent identity, original deadline, spent attempts, embeddings, recovery binding,
  token/cost limits and prior blocked reason survive success/failure/cancellation.
- Isolated child denies model transport, even when caller has remaining slots;
  a later synthetic authorised parent call consumes only a remaining original slot.
- Child cannot outlive parent or original plan; recovery never renews plan time.
  Preexisting zero/exhausted model allowance is never enlarged; pure L0 may run
  without generative calls while an expired plan or cancelled plan cannot dispatch.
- Existing permission, lease, idempotency, retry, unknown-effect recovery, semantic
  receipts and cross-plan substitution rejection pass unchanged affected regressions.
- Legacy tool hashes and prior composed revision remain exactly compatible.
- Independently review frozen actual diff/manifest/execution evidence. Local PASS
  is distinct from historical external GAUGE HOLD; no external disclosure.

Commands/environment/results go in ACTIVE_TASK and protected evidence. No new
full suite, frontend/build, live data/settings/network changes or inference. Stop
before commit/push/deployment/acquisitions/further implementation. Rollback only
shared scope extraction and resume wrapper; keep historical receipts/data and all
private changes. Deadlines remain cooperative, not OS preemption guarantees.
