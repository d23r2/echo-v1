# Task 15 capability-gap assessment

## Owner emergency-stop acceptance - independent PASS

**Final independent verdict: PASS for bounded Task15 source/evidence acceptance.**
Review02 closes E1 for admitted local registered-tool/model/executable/durable-
orchestration contracts. This supersedes the point-in-time E1 HOLD below; all
historical HOLD/REPAIR findings remain preserved. Owner completion/merge remains
pending. **Task16 is conditionally ready for a separately approved bounded scope
after owner acceptance/merge of Task15; no Task16 implementation is authorised.**

The owner authorised closure of the demonstrated E1 wiring gap against d4803baa.
One persistent `run_execution` permission latch reuses the existing store and
Plan/OrchestrationRun terminal cancellation. Action Center exposes an authenticated,
keyboard-accessible stop and explicit confirmed reset. Reset permits new work;
old cancelled runs and fenced execution contexts cannot revive. No new worker,
ledger, framework, global process kill, provider activation or remote access.

Acceptance layers: UI events use the actual API client with synthetic fetch;
separate authenticated real HTTP handlers exercise the actual persisted Plan/tool/
orchestration services. A fresh isolated Python process verifies retained stop and
terminal Plan recovery. Synthetic in-flight transport establishes physical-attempt
accounting, cancelled terminal state and next-dispatch denial, not actual model
termination. Reuse existing native watchdog/cancellation evidence (33 entries),
without activating CAD or claiming a new physical test. No live data touched.

Limits: admitted inference may finish, cannot be undone, and retains truthful costs/
known or unknown outcomes. Ordinary CRUD and existing ActionRun controls have their
own scope. Atomic Atlas embedding/mirror continuity is unchanged. This is not a
universal OS or remote-compute termination guarantee. Client delivery failure is
reported as unconfirmed; owner must not infer stop from a failed HTTP request.
Persisted latch loss/unavailability fails closed at model admission. The default
missing row preserves pre-upgrade operation; normal startup seeds the existing
permission table. Reset cannot erase journals, cumulative budgets or deadlines.

Verification:45 owner/accounting/permission checks,257 affected recovery/composition/
privacy/confidence checks and80 final owner/registry/synthetic-CAD checks passed.
Counts overlap; they are not summed as distinct tests. Frontend2 tests and required
TypeScript/Vite build passed. Ruff, diff and required pwsh scanner passed. Initial
assertion/setup failures and independent R1–R4 repairs remain recorded. Revision
is captured before durable tool claim and compared before handler entry, covering
fast stop/reset before a later scope can capture reset authority; the native
watchdog retains live revision fencing. Earlier79-test freeze and REPAIR preserved.

Targeted results and exact commands are in ACTIVE_TASK and protected evidence
`D:/EchoSecureBackups/Task15EmergencyStop/`. Independent source/E1 and final bounded Task15 review passed. Historical final
HOLD below remains a truthful point-in-time record; only its E1 conclusion is
superseded here. Task16 implementation remains unauthorised.

Independent reviewer `/root/integrated_acceptance_review` matched the review02 freeze
and inspected R1–R4 repairs and recorded API/process/client evidence. Generic latch
mutation/reset bypass, post-quota stop, direct watchdog fast reset and claimed-tool
pre-scope reset now fail closed. Known admitted in-flight outcomes remain journalled
without reviving cancelled runs or renewing budgets. Final80 affected boundary checks
supersede earlier79; unchanged state-machine evidence45/257 and frontend2/build are
reused within their scope, without summing overlaps or claiming hosted CI for this
diff. No test/model/native/device execution was repeated by reviewer. Detailed report:
`D:/EchoSecureBackups/Task15EmergencyStop/INDEPENDENT_REVIEW.md`.

The prior18-requirement/ten-gate matrix remains applicable with E1 closed only within
this contract. Continue with existing hardware for admitted bounded work. Historical
external GAUGE HOLD is separately attributed; local PASS is not external approval.
Task14/17/post17, deployment/device/thermal/native-format and wider application gates
remain retained. CAD/cloud/remote activation is not implied; supported native watchdog
proof reuses existing evidence plus synthetic shared-boundary checks, not a new native
launch. No further essential Task15 source/evidence blocker was found within the
accepted bounded scope. Owner alone accepts completion and any later Task16 scope.

Rollback before publication: revert only this task-owned scoped diff (including
new tests), retaining all other worktrees/private evidence. No production setting
was changed. If this source is later deployed, retain an active stop latch and
terminal cancelled rows through any approved rollback; never automatically reset
or replay stopped work. No schema migration or data deletion is needed.

## Final Task15 acceptance at d4803baa

Independent final verdict: **HOLD for E1 below**. The bounded delivered contracts
and this reconciliation pass independent review; whole Task15 is not accepted.
**Task16 implementation is not ready** pending accepted E1 closure or explicit owner
deferral and owner Task15 acceptance, then separate Task16 approval. This assessment
does not authorise repairs, acquisitions or deployment.

Authoritative source: owner-merged PR28, commit
`d4803baac0c5333e9d2523c92d28bdfcc2692104`, tree
`ec4d102f11a57619cab9147b3e98dd311bdb2cdf`, identical to approved404fac2.
Saved ECHO CI run49122139833 has eight successful jobs. No tests/CI queries,
models, device checks, audits or source implementation were repeated here.
The following matrix supersedes old planning/in-flight prose in this document
without deleting history or weakening the canonical plan.

### Approved requirement reconciliation

| ID / requirement | Accepted bounded evidence and exact limit | Disposition |
| --- | --- | --- |
| R1 Validated calculation and engineering | Phase01/04/05 receipts, fixed decimal grammar/half-even precision, exact rational replay, units/DC calculations and scenario reports. No design certification or inferred empirical accuracy. | Delivered within approved limits. |
| R2 Reproducible mathematics | Generic scalar/vector/matrix-vector/polynomial operators and reusable worksheets;205 recorded math checks, composed provenance/recovery. Later repair105 checks and final CI cover shared integration; do not sum overlapping suites. | Delivered; arbitrary expressions/general symbolic solvers are not promised. |
| R3 Simulation | Phase05 ideal DC parameter sweeps and accepted polynomial forward-prediction cases execute a declared numerical model on supplied inputs. Values/assumptions and limits are explicit. | Bounded forward-model simulation delivered; no physical/dynamic/FEA fidelity claim. |
| R4 Optimisation | Existing Decision Engine performs hard-constraint elimination, opt-in user-weighted finite scoring and Pareto analysis; unchanged decision-engine tests are covered by final CI. Mixed acceptance also independently checks finite feasible policy comparisons. Harness ranking is distinguished from the runtime service; no unbounded optimiser or global empirical optimum claimed. | Bounded finite-option optimisation; absent weights/ties can truthfully yield no winner. |
| R5 Visualisation | Phase05/artefact previews render labelled scenario/value tables with verified numeric cells; Phase06/native acceptance produces inspectable mm DXF rectangle geometry and verifies scale, vertices/bounds/closedness/area after native roundtrip. | Bounded numerical/spatial representation; no general chart renderer, pixel/layout or engineering-design certification. |
| R6 Technical documents/editable outputs/citations/quality | Structured JSON, Markdown and CSV source/export reuse Library and calculation receipts. Selected original-paper metadata/hash/page-quote validation, escaping/injection, bytes and recovery checks passed. Complete arbitrary-document understanding/OCR is not inferred from bounded extraction. | Delivered selected-source/output contracts. Old citation/export deferrals are closed by later work; native Office/PDF formats remain deferred. |
| R7 Spreadsheets | Editable tabular CSV with verified values and safe export is accepted. It can serve the approved tabular workflow, not native-workbook formulas/macros, application roundtrip or arbitrary spreadsheet execution. | Bounded tabular output delivered; native-format scope retained, not silently expanded. |
| R8 Software engineering/practical workflows | Scoped repository inspection plus trusted synthetic inspect/propose/edit/test/discard demonstrated using existing maintenance/worktree controls. Separate review passed; permissions/approved scopes/recovery retained. | Delivered trusted-fixture path. Host-test networking is not production hostile-code isolation; deployed rollback remains unaccepted. |
| R9 Installed CAD/secure computer control | Named AutoCAD adapter and33 preserved native evidence entries cover exact synthetic DXF roundtrip, owned-process cancellation and recovery. Fresh authority, pinned executable/template, resource limits and non-replay-safe effects remain. | Bounded native acceptance delivered. Adapter stays OFF; Inventor GUI/general control/design certification remain deferred. |
| R10 Research/creative alternatives/independent evaluation | Reuse Task12 genuine five-paper evidence and Scientific Judgment infrastructure; Task15 mixed case uses two cached originals. Mathematical/creative acceptance compares supplied competing models/probes and constructs an omitted countermodel, with separate Fraction oracle/review. | Delivered supplied-alternative exploration and evaluation; no autonomous hypothesis generator, calibrated empirical confidence or new scientific discovery claim. |
| R11 Runtime planning/execution and data handoffs | Real authenticated APIs author two declarative graph shapes/four instances. Typed scalar/JSON-vector dependencies, receipts, idempotency and fresh-session replay pass; original20-case evidence retained. New planner recommendations pass16 frozen cases including8 safety checks and24 disclosed variations. | Delivered bounded declarative interface. Free-text synthesis, arbitrary JSON builders, UI workflow authoring and automatic mixed effects are not inferred; existing tool stage still records selection-only work as skipped. |
| R12 On-demand specialists/minimal handoffs | Versioned L0 contracts reuse roles/registry/Plans. Typed outputs, evidence IDs, bounds, same-plan accounting, truthful outcomes, permission rechecks and semantic replay pass.166 prior checks plus30 overlapping repair checks are not196 unique tests. | Delivered L0 contracts; role names do not create agents/models or make agreement empirical evidence. |
| R13 Claude/Grok/multi-provider and official ChatGPT | Sanitised Phase01 contract packets/manual owner handoff and evaluated candidate are preserved, with no source disclosure by default. Runtime12R payload minimisation/authorisation and accounting remain authoritative; official integrations/candidates require their separate approvals. | Contract-first development route delivered; no cloud/runtime provider activation, paid inference or universal replay authorised. |
| R14 Aion/identity/Atlas continuity | Existing shared identity/persona preparation and Atlas SQLite truth/Chroma mirror remain; Task13 version-bound continuation and mixed/math fresh-session records retain provenance/state. No second agent/store or provider-bound identity was added. | Existing continuity architecture and supported replay preserved. No claim of newly measured cross-model personality quality or unsupported live/device restart. |
| R15 Emergency cancellation | Native18 cancellation and permission-revocation observations, durable skill cancellation/unknown-outcome contracts and Task13 stopped/interrupted recovery are accepted backend evidence. Action Center cancellation, self-modification kill switch and chat/media controls have separate scopes. | **E1:** accepted evidence does not yet link a readily accessible owner control to stop/deny/resume for each supported local executable/orchestration interface. Backend state injection alone does not close that client/control acceptance. |
| R16 Conditional repositories/LEIA/cost | Existing tools/registry/memory/evaluation infrastructure reused; candidates remain conditional and cached evaluations retained. No repository adoption or extra dependency is mandatory merely because it is listed. | Preserved. No acquisitions, paid services, parallel intelligence/ledger or new framework justified by this assessment. |
| R17 Mobile/private HTTPS/orb/remote approvals | Task14/17 share identity, authentication, per-action permissions and containment. Essential VoiceOrbs/AI-Orb identity, private HTTPS, remote revocation/cancellation and secure mobile parity remain in canonical scope. | Deferred client/runtime work, not a source or connectivity activation. E1 concerns already-supported local interfaces, not enabling remote access. |
| R18 Supervised improvement/integrated acceptance | Evaluation Lab/receipts provide reproducible fixtures and saved outcomes. Task16 owns controlled adaptive experiments/feedback; Task17/post17 owns integrated companion and30-day acceptance. Tasks18–21 remain deferred. | Future ownership preserved; no learning-effectiveness or30-day pass invented. |

### Essential blocker, justified deferrals and Task16 readiness

**E1 is an acceptance-evidence gap, not a claim that every cancellation mechanism
is absent.** The December requirement explicitly includes accessible emergency
control on supported local clients, future-dispatch denial, supported in-flight
cancellation and retained stop state through recovery. The saved CAD/skill/provider
receipts establish individual stop boundaries; they do not establish the complete
owner-control path for supported executable/orchestration runs. Existing ActionRun
cancel and maintenance kill-switch controls must not be relabelled as universal
Plan/OrchestrationRun authority. Close E1 by identifying and verifying applicable
existing controls with a bounded nonprivate fixture, or separately approve the
smallest missing wiring. No general control framework or remote activation follows.

The following are justified retained deferrals, not hidden failures or new waivers:
native DOCX/XLSX/PDF formats, wider Inventor/application control, engineering design
certification, hostile-code production isolation/deployed rollback, Task14 indicator/
thermal/Ollama/device/iPhone/packaging/deployment gates, and conditionally evaluated
external providers/repositories. Old blanket native-CAD acceptance and citation/
export holds are narrowed: the bounded AutoCAD roundtrip and selected-source export
are already verified. Remote policy/device acceptance and post17/30-day work stay
in their approved later scope. Historical external GAUGE HOLD remains attributed;
accepted local independent PASS does not falsely become external approval or a
permanent veto unrelated to the accepted bounded route.

Do not create extra blockers requiring generic autonomy, every native format,
general solvers, paid/model specialists or physical simulation fidelity. Bounded
functionality above is credited exactly as demonstrated. Real model answer-quality,
cross-model calibration, production SLA and autonomous learning remain unmeasured;
these limitations must inform any future experiment, not be relabelled as results.

**Task16 implementation readiness: HOLD pending independent E1 disposition and
owner acceptance of Task15.** Defining a bounded future experiment/acceptance plan
is possible; it is not permission to implement or execute it. After E1 is closed or
explicitly deferred by the owner, a separately approved L0-first controlled Task16
scope may reuse the existing Lab, permissions and run records. Cloud/native/device
features remain unavailable until their own gates are accepted. No Task16 starts now.

### Ten mandatory milestone completion gates

| Gate | Recorded assessment |
| --- | --- |
| Functionality | Bounded R1–R14 supported; E1 remains open. No automatic-execution or universal-task claim. |
| Regression evidence | Reuse independent component/integration reports,105 final repair tests,16/24 policy/variation checks and eight real hosted CI successes at the approved tree. Counts overlap and are not summed. No reruns. |
| Security | Authorisation, confirmed scope, private payload minimisation, receipt/recovery boundaries and disabled CAD/cloud/remote defaults preserved. E1 owner-control acceptance still needed; no fresh security audit claimed. |
| Purpose alignment | Constitution/Council source blobs match completed Task13 foundation; truth-seeking, uncertainty, human independence and shared Aion/Atlas identity remain. |
| Evidence quality | Observations, assumptions, interpretations and empirical uncertainty remain distinct. Initial policy11/16 and held-out6/12,6/8,3/4 failures preserved; later passes are disclosed regressions. Phase01 local PASS attestation and historical external HOLD remain separately attributed. |
| Entropy/complexity | One registry/Atlas/governance/evaluation/run system reused. No new framework, competing roadmap, database or learning system. |
| Computational efficiency | Deterministic execution and bounded budgets/caching retained. Saved decision-only Lab wall/CPU/process-memory observations are not inference benchmarks or proof of backend CI speedup. |
| Financial cost | No additional expenditure or acquisitions for acceptance. Existing subscriptions/electricity/maintenance are not asserted free; no lifetime-cost or paid-provider estimate fabricated. |
| Hardware readiness | **Continue with existing hardware** for accepted bounded L0/installed-tool contracts. Higher inference/media workloads retain RAM admission and deferred thermal/runtime gates. No evidence justifies an upgrade/purchase; no new hardware diagnostics. |
| Rollback capability | Isolated reviewed source reversal, owned artifact/no-overwrite contracts and trusted worktree discard retained. Running/unknown side effects require reconciliation; deployed rollback, undoing disclosure or guaranteed external termination are not claimed. |

Evidence/provenance indices and final independent review reside under
`D:/EchoSecureBackups/Task15FinalAcceptance/`. Twelve core commit/review receipts
are ancestors of the accepted tree; later changes to shared files rely on their
later reviews and CI, not a blanket identical-source assertion. Six integration/
repair reviews and78 saved artifact hashes, native33 evidence entries and private
checkout preservation are rebound. Source/code, protected originals and source
deployment settings are untouched. This documentation-only diff is uncommitted;
rollback removes only this addendum and new ACTIVE top section after owner review.

### Independent final reviewer disposition - 14 December 2026

Reviewer `/root/integrated_acceptance_review` independently confirms **HOLD for E1**,
with **Task16 implementation not ready**. The canonical emergency-control clause
explicitly covers supported local clients; applicable backend stop/revocation and
native cancellation evidence does not yet identify and verify the owner-control
path for the admitted executable/orchestration scope through supported recovery.
This does not establish that all controls are absent, require remote activation or
invent a universal termination guarantee. Existing control evidence may close the
gap; a new framework is not presumed necessary. Owner may explicitly decide a
scoped deferral rather than having it silently waived by the reviewer.

No additional essential blocker was found within the accepted bounded contracts.
Finite simulation/optimisation, labelled numerical/spatial representation, supplied
alternative evaluation, trusted software workflow and typed authenticated API
handoffs are credited; arbitrary formats/solvers/autonomy are not extra prerequisites.
All ten completion gates are assessed with limits, including continue with existing
hardware. Retained operational/Task14/17/post17 gates are separate from this E1.
Historical external GAUGE HOLD remains attributed, without mislabelling local review
as external approval or treating it as an unrelated permanent veto.

Frozen document/evidence/source-binding checks and78 saved artifacts/six reviews
were rebound; final saved CI/evidence reused, no behavioral execution or new audit.
Protected detailed record: `D:/EchoSecureBackups/Task15FinalAcceptance/INDEPENDENT_REVIEW.md`.
Assessment is Verified; only owner can accept completion/deferrals. No Task16 starts.

## 14 December 2026: bounded selection/routing repair

The owner-approved repair against `d127ca1b` addresses the five failures preserved
in Task15PolicyValidation, without changing execution permissions or providers.
Retrieval-only tool_strategy now consumes bounded local request hints within
existing search_intent and proposes actual registered decimal/mathematical,
artifact-preview or selected-repository capabilities. Each local proposal requires
confirmation and preserves registry risk metadata. This is selection only: no
argument extraction, automatic approval, tool dispatch or new workflow engine.
The existing orchestration execution stage still records selected tools as skipped;
this change does not silently implement automatic mixed-effect execution.

Shared code-review recognition supplies coding roles for technical state-update
reviews; generic methods/implementations need software context. Source handling
distinguishes explicit freshness from local results, supplied prose and negated
commands, including courtesy prefixes and explicit unnecessary-source clauses.
Temporal `before ...ing` is not treated as personal recall, while genuine recall
continues through existing patterns. No memory/Atlas/Constitution changes.

Verification on final source:105 targeted backend tests passed31.18s. They cover
new regressions plus existing search/intent/tool-strategy/orchestration policy and
execution suites. The unchanged frozen16 policy cases now pass16/16, including
all eight permission/privacy/budget cases; zero physical model attempts/ToolRuns.
All24 supplied variations now pass:12+8+4. The final protected observation command
passed4pytest checks in4.94s, which include the16-case Lab run plus three variation
sets; do not add these overlapping counts to claim a distinct140-case benchmark.
Lint passed. Existing external-harness asyncio deprecation warning retained.

Overfitting controls and limitations: a separate context authored each variation
set without application probing. Initial implementation/source hashes were frozen
before each new fixture was disclosed. First unseen results were6/12,6/8 and3/4;
all failures and unchanged expectations remain in protected logs/results. They
exposed repository request syntax, compound negation, source/recall ambiguity,
fictional updates, code-check phrasing and postfix source negation. Subsequent
passes are regression evidence, not fresh blinded successes. No population,
general natural-language parsing, model answer-quality or calibration claim.
Independent source review additionally found a nonsoftware function-role regression;
new helper now requires separate technical evidence, with function/script/exception
countercontrols. Legacy source overmatches are not silently broadened into this fix.
Tests were rerun only after confirmed defects/affected source changes; no full
backend, frontend or hosted CI run is claimed.

Evidence: `D:/EchoSecureBackups/Task15PolicyRepair/` contains staged source freezes,
unchanged original/variation fixtures, intermediate failures, final results/logs,
manifest/snapshot and separate independent review. Previous policy result11/16
remains historical evidence, not overwritten. No live data/settings, model/cache
acquisition, paid inference, cloud or CAD activation occurred.

The five bounded recommendation failures are repaired; wholeTask15 readiness
remains HOLD. General runtime input construction/effectful orchestration, real
model/task quality, quantitative simulation/optimisation/plotting and broader
spreadsheet/native-document acceptance remain separate gaps. Preserve existing
software isolation/deployed rollback, Task14 device/thermal/indicator/iPhone,
packaging/native/design certification and historical external GAUGE HOLD gates.
No Task16 follows. Rollback is reversal of only this reviewed isolated diff after
owner approval; private checkouts/evidence and unrelated changes must be preserved.

## Task15 priorities for Learning Lab / Observatory readiness

Planning-only reassessment requested12December2026. This section refines the
consolidated proposal below; no implementation, acquisitions, new runtime access
or premature Task16. Approved roadmap Task15 supplies practical execution and
independent verification; Task16 owns controlled adaptive optimisation/experiments
and approval-gated improvements. Preserve that boundary and milestone numbering.

There is an existing `services/evaluation_lab.py`, with deterministic classifier,
routing, context, permission, plan-validity and decision-transparency checks.
`EvaluationRun`/`EvaluationResult` retain summaries/observations; fixture-created
domain data run in an isolated database. This is useful evaluation infrastructure,
not proof of general learning, tool competence or hardware/native readiness.
No separate canonical document titled Echo Learning Lab/Observatory was found in
the inspected repository documentation. Here those names map to the owner's
stated objectives: observable/reproducible execution, reusable skills, retained
evidence and measurable readiness for later supervised learning. This mapping is
not an invented charter, new learning system or approval of unspecified metrics.

### Priority order and concrete acceptance

| Priority | Consolidated deliverable | Reuse and proposed acceptance |
| --- | --- | --- |
| 1 | **Safe skill/result composition with evaluation from the start** | Extend existing SkillPattern/Plan/PlanStep/ToolRun contracts to bind selected verified earlier outputs into later inputs. Evaluate one multi-step workflow and interruption windows through existing EvaluationRun/Result and crash fixtures. No second workflow engine. |
| 2 | **Reusable mathematical execution** | One bounded mathematical operator surface for scalars/vectors/matrices, typed units, reductions and admitted exact/numerical/symbolic methods. Reuse current arithmetic/engineering verifiers, receipts and source pins. Show reuse across multiple unrelated synthetic tasks and reject invalid domains/incompatible units; independently check results/accuracy. |
| 3 | **Shared document/artifact production** | One structured report/result representation and one explicitly approved artifact-save path using existing preview/Library/attachments. Bind selected verified results and ATLAS evidence; measure semantic/format/injection checks, no overwrite and interrupted-save reconciliation. No formula-specific report tool per use case. |
| 4 | **Secure named tool control, installed CAD first** | One preview/approval/execute/status/cancel boundary through existing registry/permissions, with target/executable/session/artifact identity and actual postcondition evidence. Prove isolated synthetic native import/roundtrip before bounded model edits. Installed Inventor/AutoCAD are candidates for reuse, not accepted native capabilities. |

Evaluation/observability is a cross-cutting acceptance layer for all four, not a
fifth executor or a late dashboard project. Consolidate capability work around
end-to-end outcomes; do not count narrow tools, fixtures or source merges as
percentages of overall Task15/learning readiness.

### Composition is the immediate missing interface

Current `skill_execution.configure` already enforces bounded ordered steps and
earlier-only dependencies; schema inputs currently support literals or `$param`,
not previous-step result references. First propose a versioned additive binding
contract for explicit earlier-step output selections. Validate producer/consumer
declared schema, data type/shape/unit/size and fresh permissions; semantically
reverify producer receipts and pin source/input/selected-output hashes before
dispatch. No arbitrary object traversal, expressions, source code, implicit private
context, string coercion or dynamic tool name. Preserve old manifests and revision
digests; test legacy behaviour and dependency/source changes rather than silently
upgrading existing skills. Exact schema/allowed selectors need scope approval.

This **supersedes the need for a separate mathematical operation-graph executor**
in the earlier proposal: skill sequencing, deadlines, retries and persistence stay
in Task13. The maths handler owns only bounded numerical operations/batches;
there must not be two DAG schedulers, retry layers or stores. Retain Phases01–06
as compatible primitives; consolidate new common logic where benefit is demonstrated,
without rewriting reviewed receipts or reopening every completed check.

### One evidence and observation path

- **Atlas:** retain/correct explicitly approved knowledge and selected evidence with
  provenance through the real SQLite/Chroma services; do not create a learning-memory
  store or auto-promote test outputs, critiques or user corrections into verified
  factual knowledge. Source versions/evidence classification and uncertainty remain.
- **Run records and receipts:** ToolRun/PlanStep/execution records own dispatch,
  attempts, recovery, effects and result provenance. Link their identifiers/hashes
  into evaluation observations; do not copy the same run into another event ledger.
- **Evaluation Lab:** extend existing fixtures/checkers and EvaluationResult observed
  data for composed capabilities, regression/holdout task definitions and actual
  outcomes. Persist a case/source/contract/environment binding and retain failures,
  denials, partial/unknown outcomes and limitations, not just aggregate green status.
- **Observatory view:** read sanitised summaries/references from those existing
  records. Expose current/failed/blocked/pending states, verification level and actual
  resource observations. No new telemetry daemon, hidden reasoning archive, copied
  private prompt/source data or user-facing Atlas retrieval/ranking internals.

### Measurable learning-readiness evidence (proposed, not achieved)

Record a reproducible baseline before claiming improvement; agree acceptance budgets
for each task/hardware class before execution. Do not invent pass percentages,
latency/RAM/VRAM thresholds, savings or learning gains in planning.

| Question | Evidence required |
| --- | --- |
| Can execution be trusted? | Independently verified outcomes against admitted attempts; separately count denied, failed, partial and unknown results. Zero verified success from tampered receipts, stale authority or expired budgets in adversarial cases. |
| Do skills compose and transfer? | Same operator/skill used for distinct supplied tasks and held-out parameter/data variations; dependency/schema/unit/source drift rejected. Distinguish new task coverage from learned improvement. |
| Is recovery truthful? | Process interruption before/after dispatch, calculation, artifact write/registration and native effects. Preserve original budgets, leases, unknown-outcome history and postconditions; no unsupported exactly-once claim. |
| Are resources bounded? | Actual physical invocations including retries/fallback, observed latency, admitted/peak RAM/VRAM where measurable and execution limits. Cache reuse separately verified. Unknown measurements stay unknown; estimates are not enforced guarantees. |
| Can evidence survive and be corrected? | Synthetic restart retrieval of selected sources/results/receipts, version/correction lineage and stale-result rejection through Atlas/run records. No private-data export or new audit of live memories. |
| Is a later experiment justified? | Frozen baseline/candidate, task/fixture/data split, reproducible commands/environment, independent criticism and observed benefit/limitations. No automatic strategy/prompt/code/identity update follows. |

Task15 should deliver these execution and measurement prerequisites. Task16 remains
responsible for separately approved optimisation experiments, learning policies,
adaptive routing/strategy changes and supervised self-development. Do not train
models, tune production prompts, invent reward scores or launch autonomous curricula
as a readiness exercise. Existing feedback/maintenance/Atlas mechanisms remain the
source of corrections and proposals; no duplicate feedback ledger.

### Reasoning, hardware and GAUGE gates remain load-bearing

Preserve the existing request preparation, context/persona, draft/critic/refinement,
uncertainty and evidence-bound confidence workflow. Deterministic execution augments
it; do not replace it with a planner swarm, repeat model calls automatically or let
criticism/model agreement raise confidence without supporting evidence. Keep Echo's
existing concise user-facing rationale/envelope; never call it hidden chain-of-thought
or store/expose private reasoning in an Observatory. Constitution/Council invariants
and honest distinction between mathematical consistency and real-world truth remain.

Reuse existing Task10/14 resource admission, local-model residency/accounting and
hardware limits; no new models, default parallel workers or reduced vision threshold.
Bound numerical expression/bit growth, arrays, process/thread counts and outputs;
use existing isolation patterns where hard enforcement is required, fail closed if
unavailable. Propose/measure exact limits before implementation; don't infer capacity
from installed libraries or change RAM/Ollama/thermal/security settings during planning.

GAUGE readiness requires a frozen exact candidate diff/commit, linking manifest,
synthetic replay evidence, numeric/permission/deadline/cancellation/recovery/12R
results and independent review appropriate to the approved gate. Preserve historical
external GAUGE HOLD separately from independent local PASS; neither a tool result,
CI green nor this proposal clears an outstanding gate. No external source/data
disclosure or reviewer invocation is authorised here. Require the owner's accepted
review route/criteria where a named gate remains unresolved; do not rename a local
review GAUGE certification. Retain native CAD roundtrip, design/physical validation,
citations/export and Task14 deferrals until their own evidence is accepted.

**Recommended next approval:** bounded composition/result-binding and evaluation
contracts together, with an end-to-end reusable mathematical worksheet-to-report
acceptance case. Use that same spine for later artifact saving and native tool
control. Approve exact scope/budgets/gates before code; do not start Task16.

---

## Consolidated reassessment — 12 December 2026

Owner requested a consolidated remaining-capability proposal after Phases01–06.
This addendum supersedes the initial narrow-skill sequence below; historical
findings remain attributed to their original base. Current merged base is
`7a04da525e6c6aa3e7d167ad48035d58b921b023` (Phase05). Phase06 source at approved
`765a891602fd9c53e435d75b37c26b42b13a5cd4` is independently verified/published in
draft PR20 but **not merged**: one current run55 snapshot shows2successful jobs and
6backend jobs in progress. No failures to diagnose; no polling or merge performed.
This is documentation/proposed scope only, not implementation or runtime acceptance.

### Outcome: consolidate reusable execution and artifacts

Phases01–06 establish trusted primitives, not completion of general Task15. Avoid
adding another isolated formula/report/shape adapter for every use case. Extend the
existing registry/skills/ToolRun receipts and permission centre with three reusable
capability surfaces: mathematical worksheets, verified artifact production, and
target-specific native application control. One shared intelligence, Atlas, registry,
governance and recovery system; preserve current tool contracts and historical pins.

| Area | Verified building blocks now | Remaining reusable capability |
| --- | --- | --- |
| Mathematical execution | Phase01 strict decimal arithmetic and independent rational replay; Phase04 finite unit prefixes/DC quantities | Bounded multi-step expressions/data operations, dimensional semantics, reusable arrays/linear algebra, explicitly justified numerical accuracy and symbolic operations. A formula-specific adapter is not a general maths service. |
| Simulation/analysis | Existing qualitative simulation engine; Phase05 finite DC scenario/report composition | Reproducible model/data sweeps and numerical methods with explicit assumptions, tolerances, convergence/failure and validation. Keep qualitative forecasts distinct from verified computation and empirical evidence. |
| Document production | Phase02 inert Markdown/CSV preview, numeric provenance; Phase05 report composition; existing attachments/Library/dossiers | Reusable structured reports, selected verified result/citation binding, owner-approved saved artifacts, integrity/format checks and interrupted-save recovery. Editable Office/PDF output is not implemented by returning strings. |
| Installed CAD | Phase06 exact rectangle geometry/DXF candidate with verified area/perimeter; installed Inventor2024.2 and AutoCAD2024.1.2 metadata | Native synthetic import/roundtrip, unit/geometry checks, target/session identity and bounded model operations. Installation or a fixed-subset parser does not establish native compatibility. |
| Secure computer control | Existing permission centre, supervised-maintenance scope, sandbox runner, cancellation and Task13 unknown-outcome records | Named application adapters with describe/preview/execute/status/cancel contracts, explicit effect authority and truthful recovery. Development-agent browser/desktop tools are not Echo capabilities. |
| Practical software/creative workflows | Phase03 scoped metadata inspection, existing maintenance proposal/sandbox and plans | Connect existing supervised inspection/change/test/review into usable workflows; evaluate alternatives with evidence. No general shell, autonomous self-development or Task16 scope expansion. |

### Available resources: metadata, not adoption

Reuse prior read-only installed CAD evidence; no second inventory/launch, licence
check or private-document enumeration. A bounded current backend distribution-metadata
check (no application/library imports) found SymPy1.14.0, NumPy2.5.1, SciPy1.18.0 and
pypdf5.1.0. These may be transitive environment components; that is not an approved
direct dependency or reproducible public adapter. Confirm actual pinned dependency
path, licence/security/compatibility and CI availability before using one. Do not
download to repair an absent capability without separate authority.

Matplotlib, python-docx, openpyxl, Pint, pywin32, pywinauto, Playwright and ezdxf are
absent from that backend environment. This is not a whole-machine inventory or a
reason to acquire them now. Preserve all canonical candidates; evaluate only a
demonstrated gap under selective integration, retaining cached findings/provenance.

### Proposed consolidated implementation order (approval required)

1. **Reusable mathematical worksheet execution.** One versioned ToolSpec accepts a
   bounded declarative operation graph over explicit scalars/vectors/matrices and
   references to earlier results. Reuse `calculation_receipts.py` for current decimal
   operations and `engineering_calculation.py` for admitted unit semantics; compose
   through existing `skill_execution.py`, without replacing Plan/adding an executor
   framework. First deliver chained arithmetic, batches/reductions and reusable
   linear-system/polynomial operations only after exact semantics and independent
   oracles are approved. Select each opcode for broad reuse, not a named physics
   formula. Explicit node/dimension/coefficient/bit-length/output/time budgets must
   be specified and justified before implementation; no invented performance limit
   or accuracy promise here. Keep untrusted Python/eval/sympify/generated scripts
   prohibited. Use structured constructors for any later admitted symbolic backend.
   Potential source: `services/mathematical_execution.py`, additive registry entries
   and focused tests; unchanged historical tools remain compatible adapters.
2. **Shared verified artifact production.** Extend the existing report-preview and
   Library path, accepting a bounded document model plus explicitly selected owned
   ToolRun/evidence references. Revalidate fresh authority, input/source revision and
   semantic receipts before embedding values; reuse fixed registry verifiers rather
   than trusting hashes or copying arbitrary outputs. Introduce one artifact-save
   adapter, not a second document store: explicit approval of format/content hash,
   confined attachments destination, unique/no-overwrite names, reparse protection,
   bounded bytes, atomic publication and Library registration. Handle interrupted
   file/DB boundaries through existing Task13 records and reconciliation; unknown
   writes must not silently replay. Start saved Markdown/CSV and inspectable local
   graphics/CAD text; defer Office/PDF writers until a demonstrated installed-tool
   route or separately approved candidate is verified. Existing pypdf text extraction
   is not a document writer or complete-document validator. Reuse ATLAS evidence
   for selected traceable citations, separating citation matching from claim truth;
   do not mark unsourced narrative verified. Potential paths: `report_preview.py`,
   `library.py`, existing Library router, a small artifact adapter and targeted tests.
3. **One secure native-adapter contract, CAD first.** Reuse `tool_registry.py`,
   `permission_center.py` and Task13 records. Bind adapter/version, executable and
   owned session/document identity, exact input/artifact hash, permitted operations,
   effect scope and deadline to preview/approval. First native acceptance is an
   owner-controlled isolated synthetic DXF import in existing AutoCAD/Inventor:
   compare unit scale, topology/closedness, vertices/bounds/area and roundtrip before
   claiming compatibility. Check licence/runtime readiness and network behaviour
   separately; do not attach to private documents or launch applications now.
   Next admit bounded parameter/sketch operations only when preview, rollback and
   postcondition checks are proven. Use the same adapter boundary for later named
   application/browser tasks, avoiding a general click/shell agent. Native effects
   remain non-replay-safe by default: record interrupted_unknown, inspect actual
   postconditions and require resolution before retry. Cancellation/cleanup may
   stop only owned work; no unrelated processes or silently widened permissions.
   Potential paths: one native-adapter interface/Inventor adapter, existing registry/
   permission integration and synthetic contract tests; exact paths gated by scope
   approval. Existing self-modification kill switch/sandbox semantics must not be
   silently broadened to unrelated applications.

### Acceptance must be end-to-end, not a growing tool count

One approved workflow should execute a reusable worksheet, produce a traceable
editable artifact and (after native authority/acceptance) check it with installed
CAD or another named application. Preserve restart/recovery, original atomic
budgets/physical-call accounting and fresh permission gates through each transition.
Reuse one artifact/result contract and existing run records; no new framework,
knowledge ledger, general orchestration layer, standing specialists or paid model.

Numerical acceptance needs independent exact/residual/interval checks appropriate
to each method; rendered documents need semantic/escaping/format/hash checks;
native operations need actual application postconditions and truthful failures.
For variable symbolic/numerical workloads, untrusted code must not run in-process;
reuse existing offline resource-isolation patterns, fail closed if required sandbox
is unavailable, and never confuse cooperative checks with hard CPU/RAM isolation.
No independent critic/model agreement substitutes for mathematical or empirical
evidence. Independent review follows frozen source/evidence at each real boundary;
reuse unchanged results rather than rerunning broad suites or audits.

Approval prerequisites remain explicit: exact worksheet operations and numeric
budgets; artifact formats/read-write scope and cancellation/recovery policy; named
native executable/session/operation and licence/network readiness. No numerical
threshold, package adoption, new access, publication or implementation is authorised
by this proposal. Preserve Constitution/LEIA,12R13, cloud-disabled/loopback, private
changes and all Task14/native-CAD/design-certification/citation/export prerequisites.

---

## Historical initial assessment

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
