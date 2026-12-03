# ECHO-STAB-011 Incremental pipeline consolidation

Status: **Verified**
Owner: User
Implementer: Codex
Reviewer: Independent Codex reviewer
Branch: codex/pipeline-consolidation
Base commit: 3a6fd1463ba07fd3a00576673e964a8ac3b0002f

## Objective and scope

Incrementally share existing chat/orchestration/context/persona preparation and
remove one confirmed redundant style call under LEIA. Preserve behavior, flags,
Constitution, permissions, Atlas, citations, provider pins and original tests.
No new intelligence, persistent store, registry, framework or model dependency.
Preserve Task 10 completion/private records and Task 13 recovery carryover.

## Required context and allowed paths

AGENTS.md, the canonical Master Development Plan, existing dual-agent workflow
and architecture decisions apply. Public changes are limited to the eight
pipeline/preparation application files, two targeted test files, pipeline guide,
ADR-005, DEVELOPMENT.md, PROGRESS.md and this sanitised task record. Private
operational records and unrelated owner changes are excluded from publication.

## Agent implementation notes

Reuse actual identity/persona serializers through one ephemeral TurnContext.
Carry existing intent and trusted preparation privately through current bundles
and engine interfaces; keep retrieval, policies, persistence and execution with
their existing owners. A final actual critic recheck may clear stale verbosity,
while another repair or explicit short intent retains required style behavior.
Use targeted offline checks and sequential independent review, with no live
provider calls or new model downloads. Publish only on the approved branch.

## Implementation handoff

Chat/nonstream/stream/file/welcome, context selection, local legacy/v2 engine and
simple/deep orchestration reuse the same preparation adapter. No global cache or
cross-request/persona state. Internal references use PrivateAttr/non-public
gatherer fields; public JSON cannot inject or expose trusted preparation.

248 distinct targeted cases passed across applicable runs: 83 successful cases
from the main 84-case group, 164 further cases including the corrected new short
fixture, and one additional later-repair case. Final focused regressions passed
three cases in 4.70s, covering four rather than five model calls after a cleared
recheck, and required five/six calls for short intent or another repair.
The 164-case group passed in 115.94s. Original assertions/functions were preserved.
Early diagnostic encoding/search-environment and new-fixture issues were corrected
before applicable verification; no blocked external request left the test guard.

Commands used the existing Python from backend/ with WEB_SEARCH_ENABLED=false,
WIKI_SEARCH_ENABLED=false and RSS_SEARCH_ENABLED=false, matching CI. The principal
group was `python -m pytest -q tests/test_pipeline_consolidation.py tests/test_local_intelligence_engine.py tests/test_layer2e_context_selector.py tests/test_layer2d_orchestration_execution.py tests/test_layer3a_persona_provider_integration.py tests/test_chat_stream_endpoint.py tests/test_local_intelligence_chat_integration.py`.
Further affected identity/persona/chat/memory/orchestration-policy/API/maintenance
groups and focused call-count tests are recorded in the implementation handoff.
`python -m ruff check .` from backend/, diff and secret checks passed. Original
Constitution/Council files and BEHAVIOR_DIRECTIVES were verified unchanged.

Existing isolated databases, deterministic ordinary embeddings and external
socket/DNS guard remained active. Dedicated real MiniLM tests/production Atlas
were unchanged; previous accepted semantic coverage is preserved. No full local
suite, audit, live benchmark or provider call is repeated for publication.

## Reviewer report

Independent review: **Verified**, no substantive findings. Reviewer examined all
eight application diffs and three new files against existing renderer, intent,
context, tool and run contracts, and accepted the applicable 248-case/lint/scan/
protected-source evidence. All ten Master Plan gates were assessed. Scoped fake-
provider call-count proof supports the one removed call; no inference-quality,
latency or energy claim. Continue with existing hardware, no added expenditure.

## Recovery carryover and limits

Existing logical stage budgets are not claimed as a new hard physical attempt
cap/deadline. Existing OrchestrationRun remains a durable terminal result, not an
implemented resumable in-flight checkpoint. Task 13 explicitly carries forward
idempotent stage recovery using existing persistence and permission contracts;
no automatic action replay or duplicate workflow/store is introduced here.
See docs/development/pipeline_consolidation.md for contracts and rollback.

## Resume checkpoint

Owner authorised isolated commit/push and a draft PR. Verify hosted CI for the
published tip; local evidence alone is not remote green. Primary/live runtime
remains Task 10 until a separately approved merge/deployment. Preserve private
records and Task 13 carryover. No merge or Task 12 authorised.
