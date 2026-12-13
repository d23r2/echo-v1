# Bounded deterministic specialist execution

This increment at base `6231dfc2` reuses SkillPattern manifests, Plan/PlanStep
reservations, ToolRun receipts, permission checks, execution scopes and Evaluation
Lab. It adds no agent, model executor, registry, dependency or cloud permission.
Existing local role routing and the reasoning/critic/persona workflow are unchanged.

## Supported contract

An optional `specialist` member in the existing SkillExecutableSpec describes a
`specialist-l0/1` specialisation. Ordinary manifests omit this member, preserving
their existing hashes. A changed specialist contract requires a higher manifest
version and invalidates outstanding runs of the old contract, as for other skills.

The contract requires an existing role name (`fast`, `reasoning`, `coding`, `critic`
or `writing`), objective, demonstrated gap, expected benefit, terminal output step,
maximum tool calls and deadline. A role is a task descriptor here: selecting
`critic` is neither a model dispatch nor independent empirical evidence. Stated
gaps/benefits are owner-supplied intentions, not certified measured improvements.

Bounds: each descriptive field is 1-500 characters with non-whitespace content;
1-12 tool reservations; 1-300 seconds; up to 12 steps under the existing 32,000
character manifest cap; exact existing tool input schemas and bounded string
parameters. Every step must contribute through explicit dependencies to the last,
declared output step. Only existing composable, model-free, replay-safe tools with
registered semantic verifiers are eligible. One reserved attempt per step; no
automatic retry or unused auxiliary work. Native CAD, writes, model execution,
DB-backed verifiers and arbitrary actions are excluded. The CAD adapter stays OFF.

Example member on an existing two-step decimal skill:

```json
{
  "specialist": {
    "contract": "specialist-l0/1",
    "role": "reasoning",
    "objective": "Calculate a bounded exact decimal chain",
    "demonstrated_gap": "Reusable chained calculation with traceable outputs",
    "expected_benefit": "Zero inference calls; reuse checked arithmetic",
    "output_step": "product",
    "max_tool_calls": 2,
    "deadline_seconds": 60
  }
}
```

Use existing skill configuration/run creation and plan approval APIs. Request
budgets must be at or below the contract caps (specify these explicitly instead
of relying on the larger ordinary-skill defaults). Contract creation is not plan
approval or permission. Resume through existing `/api/intelligence/plans/{id}/resume`
with current explicit confirmation where required. No live skill is seeded or
enabled by this source change.

## Handoff and independent outcome verification

Resume responses add `specialist` metadata only for these manifests. The read-only,
authenticated `/api/intelligence/plans/{id}/specialist-handoff` endpoint reconstructs
the same packet without executing tools. GET cannot supply confirmation: if fresh
authority is required, evidence remains unverified until an approved resume.

The packet carries the same Plan ID, approved binding/contract hashes, role,
original absolute deadline, cumulative reservations and remaining allowance,
plus step/run IDs, tool revision pins and verified output hashes. No objective,
raw request/output bodies, conversations, persona/Atlas context, source, paths or
provider error text are copied. It is a local checkpoint, not a sanitiser or
authority for external transmission. Existing authentication remains mandatory.

The receiver must use the original Plan ID; a handoff is not accepted as a new run
request, budget, source of permissions or replay instruction. Existing execution
revalidates approval, pinned tools, contract/code, dependencies, deadlines and
current permissions. Cancellation cannot produce a verified terminal outcome.
Interrupted/ambiguous reservations are retained, not reset. Local caller budgets
remain cumulative: child L0 execution allows zero model calls and inherits the
parent deadline without clamping or replacing its accounting state.

Verification is performed by the existing registered deterministic replay checker,
separate from the execution result and self-reported status. It checks actual
persisted run membership, original inputs, fingerprints, dependency provenance,
tool revisions, output hashes and semantic receipts. Rehashing a wrong arithmetic
result cannot certify it. Packet hashes alone are not proof: consumers must fetch
fresh verification from the existing backend. This is not a cryptographic signature
against a privileged database/source editor.

Outcomes are `verified`, `incomplete` or `unverified`, alongside the truthful
underlying Plan status. Only all-step completed, replay-verified, currently
authorised plans are `verified`. Failed integrity/authority checks clear all
evidence references. Partial execution retains only validated completed references;
no completion/confidence is inferred from role names, agreement or a checksum.
Content truth, citation entailment and professional/design certification remain
outside deterministic formatting/calculation verification.

## Verification and limitations

Focused tests cover both arithmetic composition and single-step report production,
strict contracts/caps, same-plan recovery, parent isolation, forbidden inference,
interruption, cancellation, permission changes, forged receipts and authenticated
metadata-only access. Evaluation Lab accepts `include_specialists=True` for two
opt-in isolated synthetic exact/tamper checks; ordinary evaluation counts remain
unchanged. Tests use the existing offline network guard and disposable databases.
Exact commands, outcomes and source/evidence bindings are in ACTIVE_TASK.

Cleared or malformed executable mappings/manifests at either resume inspection
produce a controlled ValueError (API409), without new dispatch or reservation and
without resetting deadlines or caller budgets. Both legacy and specialist plans
have targeted preflight and post-execution-read regressions. This does not undo
any already completed work if a contract changes after execution.

This bounded increment supports L0 specialisations only. It does not claim new
model-based specialist execution, cross-plan/provider handoffs, cloud disclosure,
an independent source review or a general multi-agent system. Such execution must
reuse existing role routing and 12R/13 accounting with its own approved verifiable
output contract; unsupported forms remain unavailable. No additional agents were
launched. Separate source review is pending owner-authorised reviewer context;
deterministic independent outcome verification does not substitute for that gate.
Historical external GAUGE HOLD remains distinct from local verification evidence.
Task14/device/thermal/native-format/deployment and certification deferrals remain.

## Rollback

No deployment or data migration occurred. Retain the isolated worktree and use
unchanged master. If later published, use a reviewed source revert; preserve all
private data, native acceptance evidence, manifests, Plan/ToolRun records, auth,
Atlas and local-only settings. Do not reset an interrupted specialist run, copy it
to a new plan to regain budget, or enable an adapter/provider for rollback.
