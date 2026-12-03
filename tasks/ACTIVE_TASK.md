# ECHO-STAB-012 Atlas scientific evidence and judgment

Status: **Verified — independent code/evidence review and isolated fresh-process acceptance; awaiting owner decision**
Owner: User
Implementer: Codex
Reviewer: Independent Codex reviewer (sequential code + skeptical evidence review)
Branch: codex/scientific-judgment
Base commit: 094b620089919963d8012ff5f996a8e3a19a6a90
Worktree: C:\Users\newte\echo v1.worktrees\scientific-judgment
Private primary: C:\Users\newte\echo v1

## Objective and scope

Incremental scientific source retrieval/provenance, independent verification and
Scientific Judgment inside existing Atlas. Validate five genuine papers with
contradictory evidence where available, reproducible dossier and restart retrieval.
Use research-specific resumable checkpoints; Task13 generic idempotent action/
workflow recovery remains carryover. No new knowledge store, model/dependency
install/download, paid provider, remote access, production data change or Task13.
Owner now authorises Task12 commit, branch push and draft PR/hosted CI verification; no merge, deployment or Task12R implementation.

## Required context

Primary AGENTS.md/current canonical plan/PROGRESS; checkpointed policy and Task11
completion; docs/development/DUAL_AGENT_WORKFLOW.md, DECISIONS.md and pipeline
consolidation contracts. Existing atlas.py/router/models/schemas, Library register,
memory lifecycle/retrieval/privacy, permission_center, attachments extraction,
web_search/source contracts and targeted Atlas tests/README. Reuse recovery,
containment and prior real-MiniLM findings; no repeated audits.

## Allowed paths

- backend/app/services/scientific_research.py, scientific_sources.py;
  backend/app/routers/atlas.py, config.py, schemas.py.
- Existing atlas.py/library.py/attachments.py/permission_center.py only for a
  necessary narrow reuse hook; no unrelated behavior changes or new database.
- backend/tests/test_scientific_research.py, test_scientific_sources.py;
  scripts/research_benchmark.py and scripts/tests/test_research_benchmark.py.
- docs/operations/scientific_research.md, docs/development/DECISIONS.md,
  DEVELOPMENT.md, PROGRESS.md, tasks/ACTIVE_TASK.md.
- Protected D:\EchoSecureBackups\Task12 public-paper artifacts and completely
  isolated benchmark database/Chroma/attachments/auth/API instance. No real .env,
  credentials, personal data or live service copied into the worktree.

## Agent implementation notes

Publication map (owner-approved): preserve frozen Task12 source/tests, correct
stale Task12 documentation, record mandatory Task12R directive/constraints in
canonical plan + existing ADRs, explicitly stage public allowlist, scan/review,
commit/push only codex/scientific-judgment, create draft PR and verify hosted CI.
Owner expands documentation paths to canonical plan and pipeline guide for this
publication. Reuse reviewed code/tests and all applicable prior results. No other
agent is editing this worktree; no Task12R implementation, merge or deployment.


Map: reuse real Atlas CRUD/SQLite+Chroma for typed case/evidence/judgment and
append-only research checkpoints, and existing Library/attachments for bounded
original-source artifacts. Add explicit authenticated/permissioned source reads,
cache/hash/locator/citation checks, conservative deterministic judgment structure
and separate reviewer execution, without model agreement as empirical evidence.
Use no new dependencies; preserve existing model/routing/governance behavior.
Benchmark a public empirical LLM prompting claim using five genuine papers
(Wei2022,Kojima2022,Wang2022,Sprague2024 contrary broad default,Turpin2023
faithfulness limitation), retrieving original versions rather than search snippets.
Persist resumable research progress in Atlas, stop/restart an isolated actual Echo
backend and verify sources/evidence/conclusions through its real service/router,
using only the existing cached MiniLM with network/model downloads forced off.
Test offline guards/idempotency/tamper/provenance/review/privacy; independent code
and skeptical dossier review before final acceptance. No generic workflow replay.
No other agent is editing this worktree; reviewer starts after a frozen handoff.

## Acceptance and verification

- Original-source discovery/retrieval bounded/cacheable, no SSRF/credentials/
  paid endpoint; failures/inaccessibility explicit, no fabricated papers/evidence.
- Atlas is source of truth and Chroma mirror; provenance, corrections/versions,
  source hashes and traceable reported observations kept distinct from inferences.
- Supporting/contradictory evidence, competing explanations, change-of-mind
  evidence, justified confidence and unresolved uncertainty are explicit.
- Independent deterministic citation checks plus separately executed skeptical
  review; no model consensus or self-declared study truth presented as empirical.
- Research checkpoint/resume survives interruption without repeated completed
  fetches/duplicate evidence. No claim that Task13 general recovery is complete.
- At least five real relevant original papers and genuine contrary study when
  available; reproducible evidence dossier; actual backend restart/retrieval,
  resource/network/model-call counts and limitations truthfully recorded.
- Targeted offline tests, real cached embedding benchmark, exact backend lint,
  secret/diff/config checks as affected; independent review. No full suite or
  frontend build without a relevant change. Preserve protected files and records.

## Resume checkpoint

Task12 is independently Verified, not owner Completed. Implementation remains
uncommitted on codex/scientific-judgment at documentation base094b620. No push,
deployment, production data/configuration changes or Task13. Preserve private
primary edits and Task11 completion archive; generic workflow replay stays Task13.

Protected isolated evidence: D:/EchoSecureBackups/Task12/cot-benchmark-v1.
Do not rerun collect/apply/review/verify or existing tests unless a new change
invalidates them. Source bytes and all records are already persisted. Isolated
backend is stopped. Research remains disabled by default; live Echo untouched.

## Implementation handoff

- Reused Atlas + Library; default-disabled authenticated/permissioned research
  routes; pinned original source/cache/hash/page checks; typed Scientific Judgment;
  immutable research operation keys and content-bound independent review.
- Final affected research/source group26 passed94.02s; retained43 Atlas/auth
  tests from earlier64-pass targeted group122.10s. Additional discovery1 was
  verified separately3.38s and is included in final26. No duplicate test counts:
  69 distinct backend tests, plus3 standalone benchmark-harness tests (passed).
- Backend-cwd ruff passed after fixes; clean Settings(_env_file=None) research
  flagFalse verified. A mistakenly invoked repo-root ruff found pre-existing
  unused math in unrelated frontend/scripts/generate-icons.py; untouched. The
  required backend gate is green. Existing CI glob will include new backend
  tests; script harness is locally verified, workflow unchanged, no remote claim.
- Five original papers, six evidence records, one judgment, one actual independent
  skeptical review persisted in14 Atlas rows; schema12, SQLite integrityok.
  After fresh process all13 case/source/evidence/judgment IDs retrieved via actual
  Atlas semantic endpoint with real cached MiniLM and HF/Transformers offline.
  Review remains current at dossier SHA256
  12f7b17a232bb957c2194c53c7068e037931df1497dfbc818e17e706486a872e.
- Successful collect77.50s, apply54.01s, review43.31s, final verify24.39s.
  Unique originals19,235,254bytes. Isolated server log records14 source GET
  attempts including4 failed size-bound attempts; developer metadata/HEAD checks
  are outside that count. No complete host network/resource measurement claimed.
  Zero application inference/additional provider spend; development review and
  real embedding computation still consume resources. Launcher counters exclude
  actual interpreter/parser RAM/CPU and energy; prior mislabel explicitly corrected.
- Initial failed retrieval diagnosed as10,505,941-byte PDF above10MiB; successful
  bound12MiB below existing15MiB attachments. Timeout/size failures are explicit.
- Independent review found3P2 issues (version-history confusion, source retry
  fetch before conflict, blank normalized quote). All fixed and separately
  rechecked, with regressions and strict mutable Atlas envelope validation.
- Secret scanner619 paths/24 approved passed against alternate private index
  including new files; final post-documentation scanner/diff check recorded below.
  Real Git index/private changes preserved. No full suite/repeated audit.

Rollback: leave feature flagfalse; no live migration/data/config rollback needed.
Preserve worktree and protected benchmark evidence; do not reset primary edits.
Exact reproduction/resume commands and limits: docs/operations/scientific_research.md.
Remaining limits: narrow arXiv adapter, owner-attested reviewer identity, single
backend process, parser timeout without OS RAM sandbox, no fresh current-model
accuracy/cost study, no live SearXNG discovery recheck. These are explicit bounded
scope, not claims of Task13 completion or a systematic scientific review.

## Reviewer report

The independent reviewer set the status above; implementer propagated this
report without self-approval. Full frozen/delta evidence remains in the separate
review worktree and protected benchmark directory.

### Independent code review — 4 December 2026

Reviewer execution: `/root/task12_review`, assigned detached frozen review worktree; base `094b620089919963d8012ff5f996a8e3a19a6a90`. No implementer source edits. Manifest `D:/EchoSecureBackups/Task12/cot-benchmark-v1/review-snapshot.json` checked against every listed source/doc artifact; reviewer task record excluded because this report intentionally changes it. All source hashes match the frozen snapshot.

Changes requested:

- **P2, selected original version:** `backend/app/services/scientific_sources.py:53` accepts any matching historical version link. A separate executable reproduction supplied the genuine cached Wei selected-v6 HTML to `metadata(raw, '2201.11903v5')`; it incorrectly returned a v5 citation. Check the selected version/title marker, not history membership; add a realistic multi-version regression. The five current benchmark originals themselves have correct selected-version titles.
- **P2, source retry preflight:** `backend/app/services/scientific_research.py:89` retrieves and registers a new source before append checks its operation key. A conflicting same-key/different-paper retry can perform network/parser/file/Library work before rejecting. A bounded stub execution confirmed retrieval-before-rejection ordering. Compare the persisted source request/key before retrieval, retaining current verified-cache behavior for identical retries.
- **P2, empty citation bypass:** `backend/app/services/scientific_research.py:129` normalizes whitespace-only quotes to an empty string, accepted by substring matching on every source page. Separate execution constructed a valid `ResearchEvidenceCreate(quote=' '*10, ...)` and `_check_quote` accepted an unrelated page. Enforce a substantive normalized minimum in both new input validation and verification of existing mutable Atlas payloads; add whitespace regression.

Additional hardening assessment: `decode` currently merges stored JSON after returned envelope IDs/timestamps, allowing mutable content to override actual row identity; non-object JSON raises AttributeError. Fail-closed record/schema validation plus authoritative row IDs last is a justified narrow correction. Parser-worker deferral of Library/models/config imports reduces initialization/config exposure and overhead; no demonstrated secret leak or network side effect was found, so this is not an additional blocking claim. Fixed-origin HTTPS, disabled redirects/proxies, bounded originals, authenticated existing middleware, explicit permissions/confirmation, default-disabled feature, no provider invocation, Atlas/Library reuse and stated single-process/partial-write limitations were inspected. No changes to protected constitution/council or unrelated behavior were identified.

### Independent scientific evidence review — 4 December 2026

**Accepted with limitations**, bound to canonical dossier SHA256 `12f7b17a232bb957c2194c53c7068e037931df1497dfbc818e17e706486a872e`. Wrote protected `independent-review.json` in ResearchReviewCreate shape, execution reference `Codex independent execution /root/task12_review; frozen review snapshot`.

Independently recalculated canonical dossier hash, checked all five PDF and original HTML hashes, independently re-extracted the six cited pages directly with existing pypdf, and matched cached page texts and quote locations. Inspected surrounding passages, including Sprague own evaluations, exceptions and multiple-comparison correction. Wei scale failures and Sprague cross-task findings challenge universality; non-significance is not equivalence, and beneficial exceptions remain. Wang self-consistency uses additional sampled paths and a greedy-CoT comparator; this is not a matched-compute test of the claimed universal prompting default. Turpin causal-bias interventions concern explanation faithfulness, separately from task accuracy and economics. Author/model/benchmark overlap means correlated sources, not five independent replications or consensus evidence. A purposive five-paper case disconfirms the broad universal claim but does not establish Echo's current routing/cost optimum. Original experiments/code/data were not rerun. Matched-compute, task-stratified current-model replication with explicit accuracy, uncertainty, latency, tokens, energy and faithfulness measures would change the assessment.

### Verification evidence and remaining acceptance

Read current AGENTS, active task, canonical plan, PROGRESS, dual-agent workflow, ADRs, pipeline contracts, existing Atlas/Library/permission/auth integration, DEVELOPMENT and backend test guide. All bounded reviewer commands ran from `C:/Users/newte/echo v1.worktrees/scientific-judgment-review` using PowerShell here-string stdin via `& 'C:/Users/newte/echo v1/backend/.venv/Scripts/python.exe' -`; imports used `DATABASE_URL=sqlite:///:memory:` and offline HF/Transformers settings, with no DB writes/model calls/network. Standalone original-PDF extraction used only pypdf and public cached artifacts. Hash/page inspection initial console output hit a cp1252 ligature encoding error after successful hash checks; reran only remaining inspection with UTF-8 stdout, successfully. No scientific contradiction or source mismatch was hidden by that console issue.

Reuse implementer results for unchanged frozen inputs: research/source + Atlas/auth64 passed122.10s; discovery1 passed3.38s; script acceptance harness3 passed; backend ruff and diff passed. Parent reported separate staged-scanner success619 paths/24 approved via private alternate index; reviewer did not rerun it or claim independent execution. No full suite/frontend build is applicable to this backend-only change; no repeated audits/downloads/installations or Task13 work. Narrow fix regressions/re-review and fresh-process restart/semantic retrieval evidence remain required before Verified. Task12 remains uncommitted/unpushed and not owner Completed.


### Narrow correction re-review — 4 December 2026

The implementer copied a frozen six-file delta, recorded in protected `review-delta.json`. Independently checked every delta SHA256, inspected only the changed services/schema/tests/runner, and executed bounded direct reproductions of the previous findings. The genuine selected-v6 HTML now validates as v6 and rejects v5 despite its history link. Both input-schema and direct existing-data quote verification reject whitespace-only quotes. Conflicting same-key/different-source requests now reject before retrieval; identical requests retain validated artifact reuse. Malformed JSON-list and spoofed-ID envelopes fail closed; authoritative row IDs/timestamps are returned after validated stored content. All three P2 findings are resolved; no new confirmed defect identified.

The same PowerShell stdin invocation with existing virtualenv Python and `DATABASE_URL=sqlite:///:memory:`, HF/Transformers offline, independently confirmed each result without network, DB writes, model calls, downloads or repeated suites. Current dossier canonical hash remains `12f7b17a232bb957c2194c53c7068e037931df1497dfbc818e17e706486a872e`; persisted independent review is current and attributed to `Independent Task12 reviewer`.

Updated implementer evidence: 26 affected research/source tests passed94.02s; retained43 Atlas/auth checks remain applicable because surrounding Atlas/auth code and dependency/config contracts are unchanged. Backend-cwd ruff passed. New tests exercise realistic version-history ambiguity, conflict-before-retrieval, schema/direct whitespace rejection and mutable-envelope corruption. Reviewer inspected the regressions and separately reproduced corrected behavior instead of rerunning suites.

Resource telemetry correction accepted: Windows venv launcher counters cannot be labeled actual backend-server/interpreter counters. Future runner fields now explicitly describe the launched process and exclude interpreter/parser children; protected prior review result has an explicit correction. Actual interpreter/parser RAM and CPU, energy and physical network counts remain unmeasured. Elapsed stage timings and unique artifact bytes remain valid; they do not imply total end-to-end resource cost.

Code and scientific dispositions are acceptable after this narrow correction. Full Verified remains pending final fresh-process restart/source-and-evidence verification/semantic retrieval evidence.


### Final independent disposition — Verified, 4 December 2026

Inspected protected `verify-result.json` and current dossier after the final actual fresh backend process completed. Separate reviewer executable assertions confirmed stage `verify`, five original sources/six evidence records, unchanged canonical dossier SHA256 `12f7b17a232bb957c2194c53c7068e037931df1497dfbc818e17e706486a872e`, current independently executed skeptical review, SQLite integrity `ok`, fresh-process restart `true` and13 semantic records. The inspected benchmark runner verifies all13 expected case/source/evidence/judgment IDs through actual `/api/atlas/search` using cached real MiniLM; this is not merely an observed result count. Final stage elapsed24.39s; unique original artifact bytes19,235,254. No repeat tests/downloads were needed. Parent confirmed the owned isolated backend process stopped and a clean-settings check leaves the feature disabled by default.

**Verified**: three code findings corrected and independently rechecked, genuine original-source/page/hash provenance verified, substantive skeptical scientific assessment separately executed and persisted, research checkpoints reused across fresh processes, current review/hash semantics and actual Atlas semantic retrieval accepted. Verification belongs to the protected isolated instance; no live deployment/restart or Task13 general recovery claim is made. Prior and corrected targeted tests/lint/scanner evidence are credited as recorded above; parent will perform final changed-file secret/diff checks after propagating this reviewer report.

Limits remain explicit: this bounded purposive literature assessment is not a systematic review, independent replication, current-model accuracy/cost benchmark, proof of faithful private reasoning or an optimal Echo policy. Author/model/dataset overlap remains; quoted source claims are not certified scientific truth. Launch-process telemetry excludes the real interpreter/parser children, energy and physical network counts. Zero application inference and additional provider spend are code-path/result observations; no new inference benchmark occurred. No new stores/dependencies, paid fallback, production data/configuration change, commit, push, merge, deployment or owner Completed status is authorized or claimed. Only the owner may mark Completed after merging.

### Final checkpoint check

Final changed-file secret scan and whitespace check:619 paths,24 approved fixture matches; no likely secrets or diff errors. Only the documentation checkpoint094b620 is committed. Task12 stays uncommitted/unpushed; no Task13.

## Owner-approved publication checkpoint — 4 December 2026

Owner approves Task12 commit/push on codex/scientific-judgment and a draft PR
against master, followed by hosted CI verification. Reuse all unchanged code,
test, benchmark and independent-review evidence. Earlier uncommitted/unpushed
statements above describe previous checkpoints and are superseded by this
publication authorization. No merge, deployment, Task12R or Task13 implementation.

Allowed publication files: existing verified12-file set plus only canonical
Master Development Plan, pipeline guide status corrections and ADR-006. Primary
private changes and protected benchmark data remain excluded. No source/test
changes since independently reviewed manifests. Real hosted results will be
recorded in the draft PR and private primary ACTIVE_TASK.md after the head is
known, avoiding a CI-only follow-up commit/redundant workflow run.

Task12R is mandatory before Task13. Preserve the approved reliability directive,
cloud-safe payload construction and verified execution requirements in the
canonical plan/ADR-006; implementation awaits a separate owner instruction.
Task13 durable replay/idempotency/interruption recovery remains unchanged.
