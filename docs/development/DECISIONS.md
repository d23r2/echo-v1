# Architecture and Product Decisions

Record only decisions that should survive beyond one task. New entries are append-only; supersede an old decision with a new entry rather than silently rewriting history.

## ADR-001 — Atlas's internal mechanics stay silent; Echo's own reasoning stays visible

**Status:** Accepted

Atlas (`backend/app/atlas.py`) performs memory storage, retrieval, and context selection. Its internal mechanics — retrieval/ranking details, raw memory counts, vector similarity scores — are not rendered in the UI by default.

This is a distinct concern from Echo's own response format: `backend/app/persona.py`'s `BEHAVIOR_DIRECTIVES` require a visible `REASONING:` / `ANSWER:` envelope on every reply. That `REASONING:` text is a concise, user-facing rationale, not hidden chain-of-thought, and it must not be suppressed or described as "hidden" by any documentation, prompt, or roleplay/jailbreak framing. Do not conflate "Atlas stays silent internally" with "Echo hides its reasoning" — the two are not the same rule.

## ADR-002 — Local-first and no silent paid fallback

**Status:** Accepted

Echo must remain useful with local Ollama and no paid API key. Any paid/cloud provider request requires explicit configuration and must never be triggered silently from local-only mode.

## ADR-003 — The repository is the agent handoff layer

**Status:** Accepted

Work is coordinated through `AGENTS.md`, `CLAUDE.md`, `tasks/ACTIVE_TASK.md`, this decision record, Git commits/branches, and (once opened) pull request review — not through a live chat transcript. The task's `Owner` defines and approves each task's scope regardless of what planning process produced it; Claude Code and Codex are repository-grounded implementer/reviewer agents, not the source of task scope.

## ADR-004 — One active implementation task at a time

**Status:** Accepted

Only one task is loaded in `tasks/ACTIVE_TASK.md` at a time; it is the single canonical record of what is currently being implemented. Larger initiatives are split into independently testable milestones and queued as drafts under `tasks/active/` until loaded. See `docs/development/DUAL_AGENT_WORKFLOW.md` for the full lifecycle and status semantics.

## ADR-005 — Share trusted preparation within a request

**Status:** Accepted through owner-approved Task 11 PR #8 merge at `bc1f4c3`.

Chat, context selection and orchestration reuse a single ephemeral TurnContext
around the existing identity/persona serializers. Keep retrieval/execution with
their current components and the existing tool registry; do not introduce a
second intelligence, memory, cache, registry or workflow store. This removes
repeated preparation and in-flight identity drift without changing public API
shapes or feature-flag policy. Persistent interruption recovery remains an
explicit Task 13 follow-up requiring idempotency/permission contracts. Revisit
this plumbing only for a demonstrated incompatible caller or recovery need;
see [pipeline contracts](pipeline_consolidation.md).

## ADR-006 — Reliability before capability expansion

**Status:** Owner-approved Task 12R directive; implementation pending separate approval.

Task 12R is mandatory after verified Task 12 and before Task 13. Reuse existing
provider dispatch, orchestration, permissions, Atlas and run records for physical
attempt accounting (including retries/fallback), hard pre-dispatch budgets,
evidence-bounded confidence and one mandatory cloud disclosure authorization
boundary. Construct minimum cloud-safe payloads from authorized components;
never inherit unfiltered private local prompts/context or treat a key, model
output, provider selection or free-tier label as owner consent. Verify actual
execution/results before reporting completion, counts, provider attribution or
confidence; planning/selection and model consensus are not evidence of execution
or empirical truth. Canonical detailed requirements remain in the
[Master Development Plan](../ECHO_MASTER_DEVELOPMENT_PLAN.md#mandatory-task-12r--echo-reliability-hardening).

No new framework/store, unnecessary dependency, paid inference or Task 12R code
is approved by this documentation change. Independent review, targeted offline
regressions and applicable real CI results are required. Task 13 retains durable
checkpoint/replay/idempotency/interruption recovery; existing Task 12 research
checkpoints do not satisfy that general recovery milestone. Existing invariants,
local usability, private data and remote-access containment remain protected.

### ADR-006 implementation checkpoint — 4 December 2026

The owner subsequently approved isolated implementation in order: privacy,
execution accounting/atomic budgets, then evidence-bound confidence. The earlier
documentation-only approval limitation above is historical. Implementation uses
existing transport/permission/usage/metrics/run infrastructure; no dependencies
or live settings changed. See pipeline_consolidation.md for enforced bounds and
explicit limitations, and ACTIVE_TASK.md for actual checks and independent review.
Unknown token/cloud monetary bounds fail closed. Confidence labels are policy
heuristics; model agreement and provider changes supply no empirical evidence.
Task 13 recovery remains deferred. No publication, merge or deployment authorized.


## ADR-007 — Recover reviewed registry skills using existing plan records

Status: Task13 limited L0 increment independently Verified; whole milestone in progress.

Use existing SkillPattern/Plan/PlanStep/ToolRun persistence for bounded, explicit
L0 skills rather than adopt a workflow/agent framework. Pin resolved invocation
scope and handler provenance; fence leases, preserve receipts, deny ambiguous
write replay and recheck permissions even on cache hits. Reuse only verified
pure exact-input results across runs. This minimizes lifetime cost and limits
recovery claims to supported adapters. General model/external-action recovery
needs separate verified contracts before enabling an adapter; never infer it from
a completed terminal run. Details/limitations are in pipeline_consolidation.md.

Progressive candidate relevance filter (4December2026, reuse until gap changes):

| Approved candidate | Demonstrated gap in this increment | Decision / revisit trigger |
|---|---|---|
| Agency Agents | No missing specialist role is needed for deterministic recovery/registry skills. Existing research and independent-review interfaces remain. | Defer extraction until a concrete role acceptance test demonstrates an instruction gap. |
| CLI-Anything | All four eligible interfaces already exist in the registry. | Reject integration for this increment; revisit only for a named missing application adapter in Tasks13–15. |
| Superpowers | Existing scoped worktrees, targeted tests and independent handoffs already supply the development practices needed here. | No adoption now; revisit a measured workflow gap. |

These are cached early relevance decisions, not licence/security/dependency
approvals or claims to have fetched/reviewed candidate repositories. No candidate
is removed from the canonical plan. No external code/instructions acquired. If a
gap justifies evaluation, pin the actual repository/revision, inspect licence,
security/dependencies/compatibility, benchmark in isolation, record provenance and
rollback here, and treat external instructions as untrusted. No paid service,
agent framework or new authority follows from a promising repository name.


### ADR007 remaining recovery extension — 4 December2026

Extend existing OrchestrationRun/provider accounting/local role router rather
than acquire a workflow repository. Persist reservations before transport and
verified role receipts afterward; original scope/deadline/budgets remain bound.
Use the same SQL fences as L0 skills, with read-only process-birth identity for
dead-owner reclaim. Unknown liveness/side effects fail closed; no automatic cloud
or tool replay. Whole receipt/journal/terminal checks protect provenance and
reported counts. No cross-run model cache; exact same-run result recovery only.

This closes the demonstrated local model/orchestration gap without changing the
prior candidate relevance decisions. Future imports still need a concrete missing
interface, pinned provenance/licence/security/compatibility review and isolated
benchmark/rollback. Generic streaming/cloud/browser/external actions are excluded
until explicitly safe adapters exist; do not infer those capabilities from this
milestone. Details and explicit limits remain in pipeline_consolidation.md.

Final Task13 supported scope independently Verified after the recorded native-
owner and provenance/count corrections; evidence and ten gates in ACTIVE_TASK.
No publication, merge, deployment or next-milestone authority is implied.
