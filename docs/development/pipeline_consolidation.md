# Task 11 — incremental pipeline consolidation

The [canonical Master Development Plan](../ECHO_MASTER_DEVELOPMENT_PLAN.md)
remains the single forward backlog. This step extends existing Echo components;
it does not replace the constitution, Atlas, governance, personality or routing.
Task 10 completion/private records and its verified runtime remain intact.

## Shared preparation, existing execution

`services/turn_context.py` prepares one immutable, request-scoped `TurnContext`
using the existing intent classifier, identity snapshot/IdentityBrief and
ResolvedPersona/PersonaBrief serializers. It performs no model call or retrieval,
has no persistent/global cache and hides prompt-bearing values from repr.

| Existing entry point | Shared preparation and preserved execution |
|---|---|
| Chat, streaming and file chat | Prepare once, then pass the same persona/prefix to the existing persona prompt builder and response enforcement. Existing action short-circuits, model routing, memory extraction and citations remain in place. |
| Welcome greeting | Reuse the same helper with the existing general-chat context and greeting prompt. |
| Local intelligence, legacy context | Existing gatherer/cognitive brief, then shared preparation for draft/critic/repair/style and fallback. |
| Local intelligence, context v2 | Reuse intent and prepare the requested identity context inside the selector; carry the same object through the existing ContextBundle-to-GatheredContext adapter. No second identity resolution on an orchestration override. |
| Simple orchestration | Reuse prepared intent and trusted prefix, then the existing single LocalModelRouter stage and style validation. |
| Balanced/deep orchestration | Pass existing plan intent into the same LocalIntelligenceEngine; do not add another draft/critic implementation. |

The selector retains its existing retrieval, deduplication/budgeting, citations,
permissions and content-free metrics. Trusted identity/persona stays ahead of
user/retrieved context. Constitution text and BEHAVIOR_DIRECTIVES are unchanged.
Feature flags, role overrides, explicit provider pins, retry/fallback behavior,
response envelopes and memory privacy remain owned by their existing services.
An intentionally absent identity is not treated as an unprepared one.

Internal intent/turn references use Pydantic PrivateAttr or the gatherer's
non-public fields; request JSON cannot inject them and public bundle serialization
does not reveal them. No request object is reused across users or turns.

## One verified redundant model call removed

With repair loops configured above one, the engine may already recheck a repaired
answer. Previously the style decision still consulted the first critic's verbosity
flag, causing an additional model call even after the final actual recheck cleared
that issue. It now uses that final recheck when no further repair is needed:
draft + critic + repair + recheck, four calls instead of five in the regression.

Required criticism, configured repair limits and final persona enforcement remain.
An explicit short-answer intent still gets shortening when the answer exceeds its
existing length threshold. If a later repair changes the reviewed answer, the
original style requirement stays conservative. No generic stochastic-result cache
or synthetic replacement for independent criticism is introduced.

## Capability and recovery contracts

Reuse `services/tool_registry.TOOLS` and `run_tool` for executable tool interfaces:
the existing specs describe input/risk/permission/confirmation requirements, and
the executor retains those checks. `tool_strategy` maps sources only to actual
registered tools. Provider registry metadata describes models/providers, not a
second tool executor. No new capability registry or orchestration framework exists.

Existing dependencies remain understand/context -> draft -> critique -> bounded
repair/recheck -> optional style -> final validation. The orchestration planner's
tool stage currently records selected tools; actual evidence retrieval remains
with the existing gatherers. Selection is not proof that an action executed.

At the Task 11 checkpoint, retry/budget meanings were preserved: LocalModelRouter permits one default-model
retry when configured, and critic repair loops use the existing setting. The
orchestration profile budget counts logical stages, not every provider retry;
latency/token limits are assessed after execution. This is not an end-to-end
hard deadline or a newly enforced physical model-attempt cap. Tightening those
contracts requires explicit follow-up and the existing fallback assertions.

`OrchestrationRun` remains the existing durable terminal result (stages, usage,
status/stop reason). This task adds no database/schema or checkpoint store.
It does not make an interrupted in-flight run safely resumable. Task 13 carries
forward the unfinished workflow recovery requirement using existing run/task/plan
records: specify stable stage dependencies, idempotency and permission revalidation
before durable stage checkpoints/replay. After an interruption, inspect known
records; never fabricate completion or automatically replay a write/tool action.
This explicit deferral avoids a second workflow/persistence system.

## Verification and rollback

Run only affected offline groups from `backend/` with the existing environment,
matching CI rather than relying on repository-root import classification:

```powershell
$env:WEB_SEARCH_ENABLED='false'
$env:WIKI_SEARCH_ENABLED='false'
$env:RSS_SEARCH_ENABLED='false'
python -m pytest -q tests/test_pipeline_consolidation.py tests/test_local_intelligence_engine.py
python -m ruff check .
```

The task record contains actual affected-group commands/results and review.
The suite's existing isolated databases, deterministic ordinary embeddings and
external socket/DNS guard remain enabled. Dedicated real MiniLM tests, source
code and previous verified coverage are preserved; no live model benchmark,
download, full suite or production-data test is needed for this step.

PR #8 merged at `bc1f4c3`; local/remote master match the tested `209e080` tree.
Existing hosted run 29 passed all eight jobs and its verification was reused.
Primary source includes Task 11; existing live Docker runtime remains Task 10,
with no deployment/restart. Private records, Task 13 recovery carryover and the
approved Selective Capability Integration Policy are retained. At the Task 11
checkpoint, Task 12 had not started. Task 12 subsequently merged through PR #9;
mandatory Task 12R addresses the physical-budget/authorization/execution limits
above before Task 13. Its isolated implementation is now owner-approved;
publication, merge and deployment remain separately gated. For any future
rollback use the normal reviewed revert process,
preserving data, private files and flags; do not reset files or restore databases.

## Task 12R reliability contracts (isolated implementation)

Task 12 merged through PR #9 at `64cb8bc8`. Task 12R supersedes the Task 11
logical-budget limitations above; it is not deployed. One request-scoped
execution state reserves physical transport attempts under a lock, including
explicit retries, fallback, criticism and image calls. SDK retries are disabled.
Deadlines are checked before dispatch, after blocking policy/quota work and on
stream chunks; late complete replies are recorded as `completed_late` and cannot
be reported as timely success. These are client/pre-dispatch bounds, not remote
cancellation or an OS hard kill. Unknown token caps and cloud monetary caps fail
closed; final-answer token estimates are not measured usage or hard limits.

Existing daily cloud usage reserves atomically in SQLite and refunds only known
undispatched attempts using the original reservation date. Local generations
remain outside that cloud quota. Embedding encodes are observed separately and
retain the existing cached model, configuration and Atlas/Chroma identity.
Attempt records contain stage/provider/model/outcome/duration, never prompts or
raw provider error bodies. Usage remains explicitly unknown where unavailable.
Metrics reset with the process; the existing terminal OrchestrationRun stores
run outcomes. Ordinary chat and interrupted runs gain no durable replay promise.
Selected tools are marked skipped until actual execution exists.

Every cloud adapter revalidates configuration, current permission, expiring
owner confirmation and provider/operation scope at transport entry. Payloads
contain only static public directives and the explicitly approved owner text;
local system/history/persona/Atlas/file context is discarded. Uploads and paths
without explicit consent remain denied. Deterministic sensitivity screening is
a heuristic, not a general data-loss prevention guarantee. Redirects, inherited
HTTP proxies and hidden SDK retries are disabled. Ollama targets are restricted
to loopback and existing private Docker host aliases. Cloud remains disabled;
there is no new consent UI, remote access or deployment.

Typed, bounded critic JSON can only lower the frozen evidence confidence ceiling.
Malformed or contradictory assessments fail closed; changing provider adds no
evidence. High memory confidence requires all cited rows to be current, active,
Verified, not pending/disputed, with stored confidence at least 0.8 and no raw
conversation context. These categorical labels are conservative policy
heuristics, not calibrated scientific probabilities or proof from model agreement.

Task 13 retains durable checkpoints, replay, idempotency and permission
revalidation after interruption. Targeted offline results and independent review
are recorded in ACTIVE_TASK; no hosted CI result exists for unpushed Task 12R.
Rollback before publication means retaining this isolated worktree and using
unchanged master. A later rollback must be a reviewed source revert, preserving
private data, authentication, Atlas databases, backups and local-only settings.


## Task 13 increment — durable L0 skills

Task12R completed through PR10 merge556cfb1 with the tested2b358f8 tree and
all eight hosted jobs green; no deployment. Its contract limitations remain.

The existing SkillPattern, Plan/PlanStep/PlanDependency and ToolRun records now
support explicitly configured executable skills. Existing seed checklists remain
checklists. There is one tool registry, no imported scripts/plugin loader and no
new worker, framework, memory store or dependency. Only reviewed registry contracts
are eligible: create_task, project_search, task_search and generate_claude_prompt.
All run inside the existing execution scope with zero generative calls permitted.
This preserves Task12R cloud authorization, physical model accounting and hard
budgets; resuming never creates a new model budget or cloud consent.

An owner configures a versioned manifest through
PUT /api/cognitive/skills/{id}/executable, then supplies bounded parameters and an
idempotency key to POST /api/cognitive/skills/{id}/runs. These authenticated calls
create a proposed existing Plan, without execution. Explicitly approve through
POST /api/intelligence/plans/{id}/approve, then POST .../{id}/resume with fresh
confirmation where required. GET .../{id}/execution gives a content-free status
summary and ToolRun receipt IDs. Inputs/output remain in the existing protected
SQLite records; neither belongs in logs/reports. Current skill configuration has
no frontend editor; this is an authenticated API increment, not a native rebuild.

Manifest inputs are literal strings or exact {"$param":"name"} references into
bounded owner parameters. Unknown tools, extra input keys, cycles/forward links,
unbound parameters and unreviewed capabilities fail closed. A version increase
is mandatory for changed contracts. Handler source/permission/risk/schema and
output contract hashes pin provenance. A plan-level binding hash covers resolved
steps, inputs, dependencies, versions, attempts, budget and absolute deadline.
Changed skills, archived skills, changed handlers or persisted drift block replay.
This is consistency checking, not cryptographic protection from a database owner
who can replace both data and hashes.

A deterministic plan ID atomically binds an idempotency key to one request.
Concurrent creates cannot create two plans. SQLite conditional updates grant one
60-second execution lease, renewed before mutations. Each attempt is persisted
before entering the shared tool boundary; pending runs are fenced before retry.
Old workers cannot dispatch fenced runs or overwrite newer checkpoints. Fresh
tool enabled/permission/confirmation checks apply to execution AND receipt/cache
reuse. Expiry is rechecked after the final blocking authorization query.

Completed, hash-verified ToolRun receipts recover a crash before the step commit
without repeating the effect. A running/failed write with uncertain outcome blocks
with ambiguous_side_effect_requires_resolution; there is no blanket exactly-once
claim or automatic write replay. No manual override endpoint fabricates a receipt.
An operator must inspect original records/effects before separately authorizing
any corrective action. Read-only failures may retry explicitly up to their pinned
limit; no background automatic replay. Default one attempt, maximum three per
step, 12steps, 36total reserved attempts. reserved_attempts counts persisted
reservations including blocked/cancelled ones, not physical model invocations.
The persisted wall-clock deadline is never silently renewed across restart.

Only pure prompt construction may use a cross-run cache: exact contract, handler,
inputs and dependency hashes, completed output hash, five-minute TTL and fresh
permissions are required. Candidate lookup is bounded to20receipts. Corrupted or
expired entries recompute; mutable searches, Atlas and generated model answers
are not cross-run cached. A completed step is a historical receipt for that
invocation, not a claim that mutable source data is still current. New requests
query mutable sources anew. Model agreement never verifies a result.

Schema13 adds fields to existing tables only. Isolated old-schema migration is
idempotent and preserves original rows. No live migration/deployment ran. Existing
backup scripts already protect the complete SQLite file; do not rerun prior
recovery audits or claim live schema13 restoration from that fact alone.

The first increment recovers these explicitly supported L0 workflows. Browser/
shell actions, arbitrary chat streams and external side effects do not acquire
crash replay by implication. The model/orchestration extension below provides
explicit recovery through the existing local orchestration API. Their recovery contracts remain required work before any
future adapter is enabled; they must preserve physical budgets, unknown outcomes
and fresh disclosure consent. Existing Task12 research remains the controlled
research interface; no autonomous curiosity or new specialist contexts introduced.
Selective candidate decisions are cached in ADR007, not a second evaluation store.

Verification uses targeted offline skill/recovery, tool/plan/API/auth and migration
checks with the suite's existing network guard. Fresh child-process os._exit cases
exercise both durable completion and effect-without-receipt windows. Task record
contains actual counts and independent review. No Task13 hosted result yet.
Rollback before deployment uses unchanged master/source branch isolation; retain
new columns/receipts on any later reviewed source revert. Never drop data tables,
reset private files or restore live databases to roll back this source increment.


## Task13 model/orchestration recovery

Existing OrchestrationRun now owns durable invocation metadata. Supply an opaque
idempotency_key (16–128characters) to POST /api/intelligence/orchestration/run;
repeat that key/request, or POST the original request to
/api/intelligence/orchestration/runs/{id}/resume. All use the existing authenticated
API and tester scope. Unkeyed callers retain existing behavior. A changed request,
policy/routing configuration, relevant execution source, budget or deadline is a
conflict, not permission to create another run. No background automatic restart.

This is generic recovery for the existing local simple/deep orchestration and
role-router pipeline, not another model executor. Draft, critic, repair, recheck,
style and local model fallback retain the original implementation. Registry tool
selection remains skipped; it is not secretly executed during model recovery.
Controlled research remains the existing Task12 Atlas/Library interface; reusable
specialist instructions remain SkillPattern templates and existing model roles.
No new autonomous agent runtime, research downloader or additional model needed.

Before each local transport, existing physical accounting reserves and durably
records the event. The sink must commit under the current lease before transport
is entered; unavailable storage or lost ownership blocks. Outcomes are persisted
after completion/failure/cancellation. Unknown pre-dispatch crash reservations
remain spent and are labelled interrupted_unknown on resume. total_model_calls
then means a conservative reservation count: model_call_count_kind explicitly
returns reservations_including_unknown, with model_calls_unknown. Such events
are not reported as proved physical invocations. Normal uninterrupted accounting
remains observed, including actual retries/fallback. Token/billing usage stays
unknown; no guessed zero values or hidden SDK retries are introduced.

Completed local role results are checkpointed against the exact role/system/
message/model signature, code/routing contract and physical-event indices.
The whole receipt is hash-bound. The next explicit resume reconstructs the same
pipeline and reuses only matching completed results, even with no generation
slots left. It then executes genuinely unfinished stages with remaining slots.
A staged regression proves draft reuse followed by a fresh critic dispatch;
critic agreement never becomes empirical evidence or raises12R confidence bounds.
Changed context, corrupted receipts/journal/counts or unverified results fail
closed. This is within-run recovery, not a cross-run stochastic answer cache.
Model tag provenance is known; immutable weight digest is not asserted.

The original absolute deadline and call/token/cost limits survive process exit.
They are never silently renewed. If the deadline has passed, unfinished execution
stops; historical completed terminal receipts may still be read. A new invocation
requires explicit fresh input/budget rather than rewriting old history. Durable
invocation deadlines are bounded to one day. Per-role replay storage is bounded
to131072text characters; larger results can complete normally but have no role
replay receipt if interrupted before terminal persistence. No separate ChatResult
reasoning/memory or raw system/history prompts are copied. Cached answer text is
private existing SQLite data; normal API status exposes neither recovery JSON
nor host/process identifiers. New durable objective text is a static label.

Claims use the existing conditional SQL token fence. Model leases cover remaining
operation time plus30seconds (minimum60), and renewal cannot shorten a longer
lease. Native read-only process identity allows immediate reclaim after a real
worker exit, without waiting past the deadline: same host, PID and process birth
are compared and exact prior token/owner CAS is still mandatory. Windows uses
OpenProcess/WaitForSingleObject/GetProcessTimes; Linux uses /proc birth/boot
identity. Never os.kill. Access denied, masked identity, foreign host or unknown
liveness never authorises a live-owner steal. Unsupported platforms deny creation
of a durable claim. Already-entered remote compute cannot be guaranteed cancelled.

Fresh-process os._exit tests now resume WITHOUT editing lease timestamps, proving
both model and L0 recovery. An unknown model attempt retains its slot and cannot
redispatch when the original cap is spent; an uncertain write remains blocked.
Same-process cancellation is recorded as interrupted and only an explicit retry
may use remaining slots. Foreign-host incomplete recovery requires operator
review; portable data restoration is not permission to fork unfinished effects.

Observed embedding counts are carried forward and journal-hashed as an observed
lower bound, not proof of uncheckpointed preparation. Atlas encode instrumentation
and SQLite/Chroma behavior are unchanged; no callback interrupts an Atlas write.
Terminal integrity includes answer, status, stages, counts, cloud/tool attribution
and invocation references. Caller ORM state is refreshed after observer commits,
so terminal writes cannot discard newer model receipts or replay counters.

Recovery is local-only. Cloud flags/confirmation/provider scope are refused for
keyed recovery, inherited disclosure consent is cleared, and the transport sink
denies a cloud provider before quota/transport. Cloud remains disabled. Streaming
requests are explicitly refused by this non-streaming durable endpoint; partial
stream text is never promoted to a completed receipt. Existing streams keep12R
cancellation/accounting behavior. Browser/shell/cloud/external-effect adapters
require separately verified contracts before any future activation; they are not
automatically acquired or replayed. No Task14 or deployment is implied.

Schema13 is still an unpublished additive increment: existing Plan and
OrchestrationRun gain owner/lease metadata; existing table rows are preserved.
No schema migration was run on live Echo. The same private SQLite backup boundary
covers these fields. Before any future deployment, use the existing reviewed
backup/deployment procedure; do not re-audit prior backups to certify this change.

Regression commands/results, ten canonical gates and independent findings/fixes
are retained in ACTIVE_TASK. Task12R hosted results are baseline evidence only;
Task13 has no hosted run while uncommitted. Roll back source through the isolated
branch or a later reviewed revert, retaining added columns/receipts and private
data. Never drop tables, reset private edits or replay uncertain actions to roll
back an implementation.
