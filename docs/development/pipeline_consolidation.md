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
