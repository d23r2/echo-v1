# Atlas scientific research — Task 12

This increment reuses Atlas SQLite/Chroma for the research ledger and Library
for original-paper artifacts. It adds no tables, dependencies, model downloads,
paid calls, autonomous agents or parallel knowledge system. Research is disabled
by default (`SCIENTIFIC_RESEARCH_ENABLED=false`). Existing desktop behaviour,
permissions, authentication and loopback containment remain in force. No live
deployment is included.

## Interfaces and permission boundaries

Authenticated routes are under `/api/atlas/research/cases`. POST creates a case;
GET `/{case_id}` returns its dossier. POST children: `discover`, `sources`,
`evidence`, `judgments`, `reviews`, and `verify?confirmed=true`.
The request models in `backend/app/schemas.py` are the executable contract.
Writes require the existing `memory_write` permission; source retrieval also
requires `web_search`, `file_read` and `file_write`. Quote verification/review
requires `file_read`. Disabled permissions always reject; `ask_first` requires
an explicit owner `confirmed=true`. No model tool is registered for these routes.

Discovery uses the existing bounded, cached SearXNG adapter only when its
existing feature flag and permission allow it. Search snippets are untrusted
hints. Discovery failure is recorded, never replaced with invented citations.
Original retrieval accepts only pinned modern arXiv IDs (e.g. `2201.11903v6`),
not arbitrary URLs, local paths, private networks or credentials. HTTPS origin
is fixed; redirects/proxy environment are refused. Other publishers, historical
arXiv IDs, inaccessible PDFs and OCR need future adapters with the same boundary.
Do not fabricate missing or contradictory evidence to satisfy a benchmark.

## Ledger, evidence and Scientific Judgment

Case/source/evidence/judgment/review/discovery records are versioned JSON inside
real Atlas entries, tagged `scientific_research` and scoped by case/project ID.
They remain **Narrative/unverified**, not automatically promoted to verified
facts. Input material is descriptive, untrusted evidence, never instructions.
Atlas remains authoritative; Chroma is its normal semantic mirror. Library is
the existing artifact catalogue, not an alternative fact store.

Each source records original title/authors/date, pinned ID/URLs, retrieval time,
byte count, PDF/metadata SHA-256 and Library ID. Evidence has an exact PDF page
and short quote, a separately written observation, relation and limitations.
Checks re-read the artifact, compare provenance/hashes and match page quotes.
These checks establish traceability, **not truth, peer review or reproducibility
of the underlying study**. Echo does not automatically place full paper bodies in model prompts.

Judgments distinguish observations, interpretations, assumptions, supporting and
contradicting evidence, competing explanations, change-of-mind evidence,
justified confidence and unresolved uncertainty. If no contradiction is found,
an explicit reason is required; an empty search is not proof of absence.
Model agreement is never independent empirical evidence. Existing studies can
overlap in authors, data and assumptions; counting papers is not a confidence rule.

Independent skeptical execution records criticism, disposition and an execution
reference bound to the exact dossier hash. A different reviewer name alone is
not proof of independence: the single-user API records an owner attestation,
not cryptographic multi-user identity. The required development reviewer must
actually execute separately. New evidence/judgment or Atlas edits invalidate
prior review hashes; the latest decision on the current snapshot governs.

## Checkpoints, corrections and limits

Every owner operation has a stable `operation_key`. An identical operation
reuses the existing Atlas record; changing its content under that key rejects.
Append a new keyed evidence/judgment with an explicit correction explanation
instead of overwriting history. All versions remain visible for review; no
automatic selection of a corrected scientific conclusion is claimed.

Completed downloads reuse verified Library artifacts without network access.
Interrupted unregistered bytes are staging only; they are revalidated before
registration. Partial exclusive artifact writes fail visibly and are retained
for inspection; never delete or overwrite another file to force a retry.
Cases/records survive process restart without a second checkpoint database.
The small process lock assumes Echo's existing **single backend process**;
multi-worker/multi-host idempotency is not implemented. Generic action replay,
external side-effect idempotency and workflow recovery remain Task 13 carryover.

Sources are bounded to 12 MiB PDF, 512 KiB metadata, 120 pages and 750,000
extracted characters. Downloads have read timeouts and a cumulative deadline
checked per chunk; one blocked read can extend that deadline by the read timeout.
PDF extraction runs in a separate Python process with a 30-second timeout.
This contains parser hangs, but is **not a hardened OS sandbox or RAM quota**.
No JavaScript/PDF actions are executed. Host/CI restrictions remain the correct
boundary for hard network/resource isolation; this does not claim subprocess
socket isolation or add dependencies to enforce it.

## Reproduce or resume the isolated acceptance case

Use the existing backend virtualenv Python and cached MiniLM. Do not copy `.env`,
production SQL/Chroma, credentials or user memories. Run from the Task12 worktree:

```powershell
$py = 'C:\Users\newte\echo v1\backend\.venv\Scripts\python.exe'
$case = 'D:\EchoSecureBackups\Task12\cot-benchmark-v1'
# Only if collection is unfinished; completed sources are cached/idempotent.
& $py scripts/research_benchmark.py --root $case --stage collect
# Explicit curated evidence/judgment, never invented automatically:
& $py scripts/research_benchmark.py --root $case --stage apply --input "$case\curated-input.json"
# Only after a genuinely separate skeptical execution has produced this report:
& $py scripts/research_benchmark.py --root $case --stage review --input "$case\independent-review.json"
# Fresh process, all original hash/page checks, real semantic retrieval, integrity:
& $py scripts/research_benchmark.py --root $case --stage verify
```

The runner permits only a protected subdirectory of `D:\EchoSecureBackups\Task12`,
reuses Task09's ACL helper and rejects reparse paths. It starts only an isolated
authenticated backend on `127.0.0.1:8122`, fails if occupied, and stops its own
child in `finally`. Each stage provisions a random isolated password in memory;
no password/token is printed or serialized. HF/Transformers are forced offline,
cloud fallback is disabled, and original paper fetches are the only intended
external calls. A fresh-process restart is of this isolated real Echo backend,
not the live Docker instance. It does not deploy Task12 or restart live Echo.

The benchmark claim concerns an unconditional step-by-step prompting default.
Five pinned original studies: [Wei](https://arxiv.org/abs/2201.11903v6),
[Kojima](https://arxiv.org/abs/2205.11916v4),
[Wang](https://arxiv.org/abs/2203.11171v4),
[Sprague](https://arxiv.org/abs/2409.12183v3),
[Turpin](https://arxiv.org/abs/2305.04388v2).
Sprague's own evaluations provide contrary evidence to broad generalisation;
Turpin addresses faithfulness, not a direct estimate of inference economics.
The bounded case is not a systematic review, five independent replications,
or a fresh performance/cost experiment on Echo's current models.

## Verification checkpoint and rollback

Final corrected research/source tests: **26 passed (94.02s)**. Reuse the43
unchanged Atlas/auth checks from the earlier64-pass targeted group; together
these cover69 distinct backend tests. Standalone benchmark harness:3 passed.
Backend-cwd `python -m ruff check .`, clean default-disabled settings check and
changed-file secret/diff checks passed. Three confirmed independent review
findings were corrected and rechecked: selected-version confusion, source-key
preflight and empty normalized quotes; mutable Atlas envelopes now fail closed.
The reviewer marked the increment Verified; owner approved commit/branch push and
draft PR, while merge/deployment remain separately gated.
No full suite or unrelated frontend checks were repeated. Existing CI file glob
includes new backend tests; the standalone harness is locally verified and no
hosted CI result is claimed by this pre-publication verification record.

Actual isolated benchmark: five original papers, six evidence records, structured
judgment and separately executed skeptical review. Successful stages: collection
77.50s, apply54.01s, review43.31s, fresh-process verification24.39s. Original
artifacts total19,235,254bytes (18.34MiB). Fourteen source GET attempts are
recorded in the isolated server log, including4 failed size-limit attempts;
separate developer metadata/HEAD requests are outside this counter. Initial
failure:10,505,941-byte paper above the original10MiB limit, resolved with bounded
12MiB below Echo's existing15MiB attachment limit. Failed-attempt evidence is
retained; timings here are successful stages, not total development cost.

Fresh-process verification returned SQLite integrity `ok`, schema12, all13
expected case/source/evidence/judgment IDs from actual Atlas semantic retrieval,
and current independent review. Fourteen research Atlas rows including the review
remain in isolated SQLite. Dossier hash:
`12f7b17a232bb957c2194c53c7068e037931df1497dfbc818e17e706486a872e`.
The backend is stopped. No live deployment/restart or production mutation occurred.

Application inference calls/additional provider spend:0; real Atlas embeddings
and the development review still consume computation. HF/Transformers were
offline and the existing MiniLM cache was used. Windows process counters measure
only the launch process, potentially excluding the actual interpreter; they must
not be reported as Echo's RAM/CPU. The prior misleading label is explicitly
corrected in protected review-result.json. Actual interpreter/parser CPU/RAM,
energy and complete host network traffic were not measured. The result is a
bounded scientific case, not a systematic review, independent experiment or an
optimal current-model routing rule. Live SearXNG discovery was not rerun; its
adapter reuse/permission/checkpoint behavior was checked offline.

Rollback before commit: keep the worktree/checkpoint intact and leave the new
feature flag false. No production migration/data/configuration was applied,
so no live data restore or network rollback is needed. Preserve the protected
benchmark directory for recovery/review. Reverting later code must target only
the eventual reviewed Task12 change; never reset private primary-checkout edits.
