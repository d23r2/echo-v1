# ECHO-STAB-013 — Durable recovery and reusable skills

Status: **Verified locally — owner-approved publication; hosted CI pending**
Owner: User
Implementer: Codex
Reviewer: Independent reviewer in separate snapshot worktree
Branch: codex/durable-skills
Base: 556cfb10ccd4dde328b011be07030f426a68cd1e

## Authority and required context

Owner approved committing/pushing this isolated branch, opening a draft PR and
verifying hosted CI. No merge, deployment, paid inference, remote access orTask14.
Keep cloud disabled; preserve private edits and protected recovery/benchmark
records outside Git. Complete administrative history remains privately retained;
this public checkpoint preserves verified contracts, results and limitations.
Follow AGENTS.md, canonical Master Development Plan, ADR006/007,
DUAL_AGENT_WORKFLOW.md and pipeline_consolidation.md. Source is authoritative.

## Agent implementation notes / publication map

All14 application/test files match the independently verified source manifest.
Review/stage only19allowed files; run staged diff/secret checks; commit/push only
codex/durable-skills, create draft, then check the actual hosted head results.
Reuse local verification; no repeated local full suite/audit/model benchmark.
Only this agent operates the implementer worktree; reviewer snapshot retained.

## Scope / allowed paths

Existing db/models/schemas; providers/base.py; routers/cognitive.py/intelligence.py;
services/local_model_router.py, orchestration_engine.py, plan_engine.py,
tool_registry.py and new skill_execution.py. New focused test_skill_execution.py,
test_skill_recovery.py/test_orchestration_recovery.py; existing PROGRESS,
canonical plan, DECISIONS, pipeline_consolidation and this task. No dependencies,
frontend, constitution/council invariants, live data/config or private evidence.

## Verified implementation

Version-bound registry skills use existing Plan/Step/ToolRun/SkillPattern and
explicit approvals. Four reviewed L0 tools only; fresh permission/confirmation
on replay/cache. Atomic idempotency, dependency completion, bounded retries,
lease/owner CAS and durable receipts preserve interruption evidence. Ambiguous
writes never automatically replay. Pure exact-input prompt caching only.

Opt-in local orchestration uses existing OrchestrationRun and model router, not
another execution framework/store. Physical reservations persist before dispatch;
completed role receipts pin exact inputs/model/config/source and provenance.
Original budgets/deadline and unknown slots survive restart. Same-host native
PID/process-birth checks reclaim truly dead owners; live/unknown/denied owners
remain fenced. Real os._exit tests require no manual lease edits. Long calls
retain operation-sized leases. Terminal, journal and receipt integrity protect
counts/provider/tool attribution. Draft replay plus fresh critic is demonstrated;
confidence/evidence ceilings remain owned by12R. No cloud consent inheritance.

## Verification evidence (reuse valid results)

Backend cwd, existing venv, WEB_SEARCH_ENABLED=false WIKI_SEARCH_ENABLED=false
RSS_SEARCH_ENABLED=false CLOUD_FALLBACK_ENABLED=false; suite tempDB/auth/embedding/
network guards remain. Child tests use synthetic SQLite and fake transports.
- Final python -m pytest -q tests/test_orchestration_recovery.py
  tests/test_skill_recovery.py tests/test_local_model_router.py
  tests/test_layer2d_orchestration_execution.py tests/test_execution_reliability.py
  --tb=line:85passed72.66s.
- Related privacy/localrouter/engine/evidence-confidence group74passed41.57s and
  earlier first-increment38new/69existing affected cases reused where applicable.
  Groups overlap: do not sum as a unique total. Shared claim/migration deltas
  covered by final native/real-process tests. No assertions weakened/deleted.
- python -m ruff check .:passed; git diff --check:passed.
- Secret scanner626tracked-equivalent files/24approvedsynthetic/no likely secrets,
  including4newfiles; staged publication scan to follow. No broad exceptions.
- Independent commands/probes and final verdict below. Frontend unchanged; no
  frontend rebuild needed locally. No new hosted Task13 result until observed.

## Canonical acceptance assessment

| Gate | Verified assessment |
|---|---|
| Functionality | L0 and local simple/deep role pipeline restart, idempotency, cacheddraft/freshcritic and safe uncertainwrite denial. |
| Regression | Final85affected checks plus applicable earlier evidence; no full-suite/hosted claim yet. |
| Security | Fresh permissions, auth/tester binding, native dead-owner CAS, no cloud/tool consent replay, no separate reasoning/memory snapshots. |
| Purpose | Truthful unknown/failed outcomes and12Rconfidence limits; no authority expansion or protected invariant changes. |
| Evidence quality | Exact fingerprints/receipts; actual process exits, synthetic transports/realSQL. Model agreement is not empirical evidence. |
| Entropy | Existing SQLite/registry/router reused; no worker framework, duplicate memory or new dependency. |
| Compute | Bounded same-run replay avoids synthetic redispatch; <=6generation reservations including unknowns, bounded cache. No fabricated real latency/VRAM savings. |
| Financial | No new paid inference/services/acquisition; existing credits/electricity not claimed free. |
| Hardware | Continue existing hardware; reuse Task10 findings, no new model loading/benchmark or upgrade need demonstrated. |
| Rollback | Isolated branch and additive schema13; preserve columns/receipts on later reviewed revert, never reset private data. No live migration. |

## Limits / remaining authority

Supported: four reviewed L0 tools and explicit local non-streaming orchestration
API. Cloud/partial streams/browser/shell/arbitrary external-effect adapters stay
unsupported until verified safe contracts exist. No activation implied byTask13.
Unknown pretransport reservations remain conservatively spent and explicitly
labelled; observed embedding counts are lower bounds. Remote computation cannot
be guaranteed cancelled. Dead-owner reclaim is same-host Windows/Linux; unknown
or foreign owner requires review. Fixed deadlines never silently renew (durable
maximum1day); oversized role text (>131072characters) has no role replay receipt.
Hashes detect consistency drift, not malicious database owners replacing hashes.
No cross-run stochastic cache; model weight digest not asserted. Controlled
research/knowledge and specialist roles reuse Task12/existing interfaces. ADR007
caches candidate relevance decisions without claiming external licence/security
approval; no demonstrated external integration gap and no candidate removed.

Rollback before deployment uses unchanged master; later reviewed source revert
retains added columns/data and private backups. No reset/drop/replay for rollback.
Await owner merge/deployment decisions after draft publication. Only owner sets
Completed; do not begin Task14.

## Final independent reviewer report — Task13 supported canonical scope

Verdict: Verified. The owner-approved Task13 implementation is ready for owner review within its explicit supported contracts: version-bound executable registry skills plus generic local simple/deep orchestration/model-role recovery, verified caching, bounded explicit retries and safe interruption handling using existing stores/interfaces. No unresolved actionable findings remain. This verdict does not set Completed, authorize publication/merge/deployment, or start Task14. Generic local orchestration recovery is implemented and verified here rather than deferred again; cloud, partial streams, browser/shell and arbitrary external-effect adapters remain explicitly unsupported safety boundaries.

Confirmed defects were corrected and independently rechecked: approved-input drift; long-call lease expiry; real crashed-owner claims persisting beyond all remaining deadline; terminal/count attribution integrity; observed embedding counter integrity; whole role-receipt provenance and truthful typed cache-block reporting. Native same-host process birth plus exact-owner/token CAS now reclaims actual dead workers immediately while preserving live/unknown owner fencing. Actual model and write os._exit cases resume normally without editing stored leases. Valid longer local calls retain ownership; completed draft receipts replay while a real unfinished critic dispatch consumes its original remaining slot. Unknown reservations stay consumed and labelled, completed outputs/terminal counts remain integrity-bound, and changed context cannot silently reuse an old receipt. No model agreement raises confidence or proves empirical truth.

Final documentation review: canonical Task13 status, ADR007, pipeline contracts and PROGRESS agree with code and recorded evidence. All ten canonical gates are assessed with practical limits; research/knowledge and specialist capabilities reuse Task12 Atlas/Library and existing roles/templates. Candidate decisions are explicitly early relevance filters with revisit triggers, not invented external licence/security review. No unrelated invariants, thresholds, private data, dependencies or live/cloud configuration changed. Documentation states unsupported adapters, same-host/native-platform limits, one-day fixed deadline, oversized-result replay limit, observed embedding lower bound and hash-consistency versus malicious-database-owner limits. Existing source/master isolation and additive-data-preserving rollback are maintained.

Final evidence accounted for (no overlapping runs summed):
- Reviewer independently ran initial remaining13 cases22.43s, corrected privacy/context/API/count/deep-pipeline10 cases10.71s, final real-crash/native/long-call/cancellation/fence14 cases30.28s, observed-counter/normalreceipt/staged3 cases4.98s, and final role-provenance/cache-integrity/deep-replay plus existing12Rretry-cap/expiredqueue6 cases6.94s. Exact commands, cwd, existing primary Python and offline/local environment are recorded above. Standalone bounded repros establish the findings; corrected Linux identity probes also passed. Earlier first-L0 independent33 and final6 cases remain applicable where unchanged.
- Implementer final consolidated85 cases72.66s cover all25 new model cases,9 L0 recovery cases and affected router/orchestration/12R execution behavior after final shared changes. Related74 privacy/router/engine/confidence cases41.57s and earlier first-increment legacy/API/database/permission evidence are applicable to unchanged paths; no full-suite or hosted Task13 result is claimed.
- Independent final backend Ruff passed after the last source delta. Independent tracked secret scan:622 files,24 approved synthetic fixtures, no likely secrets; same four scanner patterns separately applied to all four untracked source/test files yielded zero matches. Implementer staged-equivalent final scanner626/24/no likely secrets includes all four new files and leaves the real index empty.
- Final Get-FileHash comparison of18 source/test/document files against implementer freeze:zero mismatches. git diff --check passed after final report/doc inspection (CRLF warning only). Reviewer ACTIVE intentionally remains separate and contains independent evidence. No source edits were made by reviewer.
- Frontend unchanged; active task explicitly excludes full suite, repeated benchmarks and live checks. Task12R hosted eight-job success is reused only for unchanged baseline, not presented as new Task13 hosted evidence. No installation, model/cloud/network inference, live migration, private-data access/copy, deployment or destructive Git action occurred.

Resume checkpoint: Task13 independent review is complete and Verified for the supported canonical scope. Copy this final report into the canonical task without erasing implementation history; await the owner's publication/merge decision. No further implementation, broad audit or repeated tests are needed absent a material source/test/configuration change. Only the owner sets Completed after merge.
