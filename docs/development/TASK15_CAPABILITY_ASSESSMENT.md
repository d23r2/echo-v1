# Task 15 capability-gap assessment

Assessment base: `24c08d14e262265195e7c5b590a4d9b41974619d` (merged PR14).
Scope: source inspection and proposed contracts only. No application implementation,
provider execution/disclosure, tests, acquisitions, runtime activation or deployment.
This is a Task15 planning assessment, not acceptance of Task15 capabilities.

## Recommendation

Reuse the existing registry, declarative skills, permissions and SQL run/checkpoint
records. Approve at most one small implementation increment next: a bounded L0
calculation receipt. Follow with deterministic report previews and a reusable
read-only repository-inspection skill. Do not acquire a framework, general shell,
CAD replacement or standing specialist panel. Existing components supply much of
the safety/execution substrate; useful domain handlers are the missing layer.

Assessment isolation: `codex/task15-capability-assessment`, clean base24c08d14 before
these two documentation changes. Primary private checkout and all Task14 runtime
records remain in their original worktrees, untouched. Task14's current closure is
carried forward below; older committed status prose is not a fresh runtime result.

## Inventory: executable versus described versus unavailable

The evidence below is static code at the stated base, not a new runtime certification.
A dependency, checklist, model role or development-agent tool is not an Echo adapter.

| Domain | Existing capability and reuse | Actual gap / boundary |
|---|---|---|
| Engineering | Project/task/schedule/knowledge records; plans/dependencies; deterministic qualitative scenarios in [simulation_engine.py](../../backend/app/services/simulation_engine.py); permissioned repository maintenance. | No registered engineering calculator, dimension-checked worksheet, BOM/CAD export or Inventor/FreeCAD adapter found. Scenario steps are text forecasts, not physics/FEA/numerical simulation or executed actions. Inventor remains an owner-approved reuse candidate, not an Echo capability proven here. |
| Mathematics | Bounded scenario/ranking logic, hashing and ordinary application arithmetic exist; Python standard library is available to the application. | No general bounded numeric/symbolic/unit solver registered. Model-written arithmetic is not verified computation. SymPy/Pint are conditional candidates, not authorised dependencies; no corresponding adapter/declaration found in inspected manifests. Transitive installation would not establish capability. |
| Documents | [attachments.py](../../backend/app/attachments.py): bounded prompt extraction from text/code and PDF through existing pypdf; [library.py](../../backend/app/library.py)/Library router register/list/download files; privacy-filtered JSON memory portability; scientific dossier hashes/quotes/review binding in [scientific_research.py](../../backend/app/services/scientific_research.py). | No general editable DOCX/XLSX producer, layout/OCR pipeline or document-quality validator wired here. Prompt text extraction truncates (default4000 characters); it is not complete-document understanding. `library_search` actually calls a local-model summariser, so it is not L0 retrieval. A traceable dossier is not proof its scientific claim is true. |
| Software engineering | [maintenance_code_access.py](../../backend/app/services/maintenance_code_access.py): scoped file/list/hash/text/symbol/reference, manifests/tests/docs and read-only Git; [supervised_maintenance.py](../../backend/app/routers/supervised_maintenance.py) exposes those services for registered repositories. Analysis/proposals reuse existing self-modification governance and [self_modification_sandbox.py](../../backend/app/services/self_modification_sandbox.py). | Registration is owner-controlled and currently anchored to configured REPO_ROOT; not arbitrary filesystem/repository authority. Symbol search is textual, not semantic language-server analysis. Sandbox offers fixed allowlisted checks, not arbitrary execution; installed image/toolchain availability is not measured here. Full self-development remains Task16. |
| Computer control | Permission system, explicit action execution and bounded sandbox subprocesses. Task14 browser interactions demonstrated development-agent tooling. | No runtime browser/Windows/CAD application-control adapter found in Echo's registry. Codex/CUA abilities do not automatically belong to Echo. Registry camera/voice entries are placeholders; Task14 media/frontend paths exist separately and remain subject to their own gates. No screenshot/pixel/browser-session sharing or general shell authority follows. |

### Shared execution substrate: reuse, do not replace

[tool_registry.py](../../backend/app/services/tool_registry.py) contains17 ToolSpec
entries. Four are marked durable: `generate_claude_prompt`, `project_search`,
`task_search`, `create_task`. Only prompt generation is marked cacheable; the three
read/pure entries are replay-safe, while create_task is not. These are source flags,
not a claim that live user SkillPattern rows are configured or enabled.

[skill_library.py](../../backend/app/services/skill_library.py) seeds seven named
**checklists** (builds, release checks, debugging, prompt preparation, search and
feature work). `SkillPattern.executable_json`, configured separately by
[skill_execution.py](../../backend/app/services/skill_execution.py), is the executable
boundary. A release checklist seeds checks; it does not prove commands ran.

The executor already supplies version/revision binding, earlier-only dependencies,
explicit string parameters, idempotency reservations, original deadlines, lease/
process identity fences, fresh permission checks on execution/cache reuse, verified
output hashes and ambiguous-write `interrupted_unknown`. Its L0 execution_scope
allows zero model calls. Do not label every registered tool durable or cacheable.

Current schemas accept string inputs or explicit `$param` references, not arbitrary
code, typed numeric objects or general previous-step output bindings. Prefer bounded
operation/decimal-string parameters for the first increment. Do not broaden the
workflow language merely to connect two tools: return a self-contained receipt, or
use an explicitly selected verified run reference for a later preview.

Task13 supports local-only non-streaming text/orchestration recovery under its
existing contracts. Cloud, browser/external side effects, streaming and native/visual
replay are not made recoverable by this assessment. Tool revision currently hashes
handler source plus declared metadata; helper/config/runtime changes must be bound
before a new handler can honestly claim reusable cached results. Keep caching off
until that provenance dependency is verified; do not create another cache/store.

## Smallest useful sequence (proposed, not authorised)

Each step is a separate bounded scope with independent review. Names below describe
acceptance increments inside Task15; they are not new roadmap milestone numbers.

| Order | Minimal increment / proposed files | Required acceptance before claiming it |
|---|---|---|
| 1 — L0 calculation receipt | A small deterministic handler, e.g. proposed `backend/app/services/deterministic_calculation.py`, registered in existing `tool_registry.py`; adapt existing schemas only if necessary. Use explicit add/subtract/multiply/divide and decimal-string operands, bounded magnitudes/precision and explicit rounding. Return result, supplied inputs, operation/rounding/version and evidence hash; zero model calls. | Known exact vectors (`0.1+0.2=0.3`), divide-by-zero/NaN/infinity/oversized input rejection, no eval/exec/import/expression execution, unchanged input after execution, same-input repeatability, fresh permission/disabled-tool denial and bounded-call/deadline accounting. No symbolic, dimensional-analysis or structural-safety claim. Choose numerical bounds during scoped design; none invented as approved here. |
| 2 — L0 editable report preview | Reuse the calculation receipt and existing dossier/Library interfaces; proposed small `report_preview.py` returns Markdown/CSV text plus provenance, initially without disk writes. Keep numeric receipts distinct from unverified narrative; citations must resolve to supplied verified source references. | Round-trip known tables, explicit truncation/unknown fields, escaped untrusted text, spreadsheet-formula injection prevention for text fields, reproducible bytes/hash, no fabricated citations, no model/network call or implicit Atlas/private-memory export. Markdown/CSV is the first editable deliverable, not DOCX/XLSX layout parity. |
| 3 — reusable read-only software inspection | Wrap existing maintenance file/hash/status/manifest/test discovery using registered approved repository IDs and existing modes/permissions. Reuse existing SkillPattern/Plan/ToolRun, not a new executor. No arbitrary root or shell/argv input. | Existing traversal/junction/secret/path-scope protections preserved; revoked/disabled/stale approvals denied; source snapshot/provenance recorded; no test/build/patch execution from an inspection request. Avoid wrapping a broad source read into a cloud handoff. |
| Later, only for a demonstrated gap | Explicitly confirmed Library artifact save and one named application adapter. Reuse Library path confinement, maintenance sandbox/governance and existing permission/run records; CAD first compares the existing Inventor workflow, rather than adopting FreeCAD by default. | Preview/dry run, exact target/input hash and effect permission, duplicate/conflict handling, no overwrite of user files, interruption outcome truthful; external action never blindly replayed. First application interaction should be read-only on synthetic/nonprivate fixtures. No hidden input capture, credential access or unbounded computer control. |

Possible first useful user outcome: request a reproducible arithmetic check and get
an auditable result/receipt, subsequently usable in an editable calculation report.
Unit labels alone are not dimension validation; do not build a general units/CAS
framework to complete the first increment. A real symbolic/unit requirement is the
trigger for conditional SymPy/Pint evaluation, subject to separate approval.

Proposed regression locations (not created/run): `backend/tests/test_deterministic_calculation.py`,
`backend/tests/test_report_preview.py`, and additions to existing `test_tool_registry.py`,
`test_skill_execution.py`, `test_skill_recovery.py`. Reuse applicable maintenance
adversarial/pipeline tests for increment3. Preserve `test_cloud_authorization_boundary.py`,
`test_execution_reliability.py` and `test_orchestration_recovery.py` invariants; run
only affected cases when an implementation is separately approved. Use existing
DEVELOPMENT/tests commands and offline fixtures, not a new command catalogue.

## Conditional repository decisions under LEIA

Reuse the cached ADR007 relevance filter: no current need for Agency Agents,
CLI-Anything or Superpowers; retain their documented revisit triggers. No acquisition
or fresh licence/security audit was performed. This assessment is not approval to
install a transitive package, use a model or invoke an external service.

- SymPy/Pint: revisit only when bounded numeric operations cannot meet an approved
  symbolic/dimensional acceptance case; compare existing installed capabilities first.
- MarkItDown/Docling/python-docx: defer while text/PDF extraction and Markdown/CSV
  deliverables meet the named need. Actual layout/conversion/DOCX gaps would trigger
  one isolated comparison, not adoption of all three.
- Playwright/pywinauto/FreeComputerUse: defer until one named browser/Windows adapter
  is justified; development tooling is not runtime integration. No GUI framework now.
- FreeCAD: compare only a concrete CAD gap against existing Inventor, without launching,
  converting private drawings or replacing it. No embodiment/physical task begins.
- Preserve Promptfoo, Tailscale, official ChatGPT integration, Codex adapter, OpenCode,
  Grok Build, Nemotron, Spec Kit, ACP, secondary backlog candidates and Task17 orb
  references unchanged. Their presence is not permission, pinned identity/licence
  approval, current compatibility evidence or a reason to acquire them now.

## Isolated Claude/Grok assignments — packets prepared in principle, not sent

Default: no specialist call. Current-context inspection and deterministic oracles
are adequate for the first step. Use a specialist only when a remaining ambiguity
has a measurable benefit that exceeds review/context/lifetime cost. Do not activate
both by habit or run a standing panel. No provider was invoked for this assessment.

| Proposed assignment | Sanitised inputs / expected output | Isolation and acceptance |
|---|---|---|
| Claude — bounded numeric contract design, if unresolved | Generic arithmetic objective, public operation/decimal-string I/O requirements and invented numeric examples. Return a versioned JSON contract proposal, error taxonomy, rounding assumptions and boundary vectors, not repository patches. | No repository/source/filepaths, private examples, runtime tools, downloads or code execution. Local deterministic oracle checks proposed vectors. An answer is a proposal, not verified execution. |
| Grok — adversarial contract critique, only if still useful | Same abstract specification and independently invented invalid inputs; no Claude answer required. Return counterexamples and falsifiable acceptance tests for numeric limits, disclosure/authority confusion, malicious strings and misleading unit claims. | Separate context, no source access or provider/tool fan-out. Reject unsupported findings; validate locally. Model agreement does not increase empirical confidence or replace required reviewer execution. |

A sanitised assignment envelope should contain these proposed typed/versioned fields:
`contract_version`, `task_id`, `objective`, `allowed_scope`, `synthetic_cases`,
`input_schema`, `output_schema`, `constraints`, `acceptance_oracle`, `evidence_required`,
`permitted_context_hash`, `approved_provider_model`, `disclosure_approval_ref`,
`max_physical_calls`, `original_deadline`, `cost_cap`, `retry_policy`, `stop_conditions`,
`completed_work`, `uncertainty`, `next_action`. These are a design proposal, not a new
implemented contract framework or approved numerical limits.

Example permitted content (invented, no source-derived detail):
`objective="Specify bounded decimal arithmetic"`,
`synthetic_cases=[{"operation":"add","operands":["0.1","0.2"],"expected":"0.3"}]`,
`output={"status":"proposal","assumptions":[],"test_vectors":[],"limitations":[]}`.
Current dispatch authority: **none**; provider/model/call limit/deadline/disclosure
approval are unset, so no packet may be sent. A$0 additional-spend policy remains;
a subscription is not API entitlement or disclosure consent.

Before any future handoff: owner inspects the exact minimised packet and approves
provider, purpose, payload hash and bounds. Sanitisation alone is not authorisation.
Remove source/patches, private implementation details, credentials, user files/memory,
raw conversations/evidence, hidden reasoning and unnecessary identifiers/paths. Even
public Echo source is not disclosure-authorised by default. Recheck permission and
12R's mandatory cloud-safe authorisation boundary at dispatch; no manual-forwarding
or fallback exception. Preserve cumulative actual calls/reservations, original
budgets/deadlines, retries/fallback accounting and truthful failed/partial/unknown
outcomes; no reset on handoff/resume. No unsupported cloud/stream/browser replay.
The existing `generate_claude_prompt` is a text template, not a sanitizer/approval
boundary; its optional context and instruction to inspect code are not authority to
send source or run a full suite. Do not use it as an outbound safety guarantee.

Development-agent contracts remain distinct from Echo runtime provider routing.
Local implementation/review stays in the existing dual-agent workflow; specialist
answers do not acquire filesystem rights or authority to change policy/deploy.

## Task14 carryover and operational readiness

Prior verified Task14 evidence (carried forward, not rerun here): [PR14](https://github.com/d23r2/echo-v1/pull/14)
merged at24c08d14, tree-identical to independently tested5f33c34; [hosted run48677077990](https://github.com/d23r2/echo-v1/actions/runs/48677077990)
records all eight jobs green before merge. The protected final camera verdict
records passed physical-stream metadata (ended state observed3.6ms; no cutoff) and
unknown indicator timing; its existing location is retained in ACTIVE_TASK, not
reproduced in this report or any specialist packet.
This does not imply all Task14 capabilities are accepted or deployed.

Retain controlled deferrals: indicator timing/no more camera retries; sustained RAM,
CPU/fan/thermal/battery and effective HP/Ollama activation; remaining real microphone,
permission/background/logout/device checks; iPhone/private authenticated connectivity;
native packaging/codec/model redistribution; deployment; nine development dependency
findings and native/visual replay limits. These remain for separately approved device/
integrated acceptance (existing Task17 mapping), not removed or renumbered.

Task15 assessment/source-only work can proceed without these inputs. Operational
multimodal/mobile/GUI use cannot. Backend media/vision false defaults alone do not
disable browser camera/voice; no effective live profile was audited or changed here.
Before a separately approved runtime phase, explicitly verify unaccepted capabilities
excluded/disabled under existing permissions. Keep cloud disabled, loopback containment,
Constitution/Council and Atlas SQLite/Chroma roles unchanged; retain Aion continuity
within existing identity, not a new agent/store. No runtime authority is expanded.

## Verification and resumability

New checks: scoped rg/source/AST reads without importing application modules;
approved base/tree comparison; documentation diff/link checks. No application test,
build, benchmark, dependency installation, external repository acquisition, model
call or service/account action performed. Prior hosted CI/source evidence proves
its original tree, not any proposed new capability. Test filenames are coverage
references, not claims that tests were executed during this assessment.

Only this report and ACTIVE_TASK are changed in the new isolated worktree. Previous
Task14 private operational records and primary changes are untouched. Rollback is
to discard only these assessment documents if the owner chooses; no code/data/runtime
rollback is needed. Stop at assessment review; implementation needs explicit scope,
allowed paths, numerical bounds and acceptance approval. No commit/push/merge.
