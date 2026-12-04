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

## Task14 local media decision — 4 December 2026

Reuse browser speech, existing authenticated permissions, chat attachments and PWA;
no new ASR/TTS/vision framework or parallel capability/memory system. Only installed
on-device recognizers and explicit localService voices are eligible; fail closed
to typed text when unsupported. Camera is bounded local preview/still capture with
separate Attach/Send, not semantic perception. Existing cloud image capability must
not be inferred from configured keys; attachment requests stay local and no image
bytes reach text-only models. Public PWA cache excludes private/authenticated data.

Reuse Task10 hardware findings and deterministic API guards before repository/model
acquisition. Whisper/Piper/Kokoro/Silero/openWakeWord remain deferred candidates,
not rejected requirements or approved downloads. Actual device compatibility and
local semantic perception remain acceptance gaps, documented in existing audio
report/test plan. No live deployment or remote access approval follows. Preserve
12R cloud/accounting/budget/confidence and Task13 replay/idempotency infrastructure.
Rollback is an isolated reviewed source revert; no data/configuration migration.

### Task14 approved asset experiment — 4 December2026

Owner explicitly approved bounded Moondream1.8B/Whisper tiny.en and essential
pinned codecs. Three missing wheels isolated onD; no base/live environment change.
Full hashes/licences/size/compatibility, offline synthetic benchmarks and native
licence caveat are recorded in existing audio report and protected Task14 evidence.
Moondream fails basic image/video targets on installed Ollama; do not integrate
or expose semantic availability from mere successful loading. Whisper passes one
synthetic sentence only, with native encode/generate accounted separately.
No replacement acquisition, extra framework, deployment or remote/cloud follows.
PyAV bundled FFmpeg/x264/x265 redistribution licence implications remain open.
Preserve earlier accepted app source and12R13; next step diagnoses demonstrated
compatibility/quality gap rather than broad benchmarks or speculative downloads.

### Task14 source integration scope — 5 December2026

Keep failed Moondream semantic vision disabled after the final bounded descriptive
probe. Reuse successful approved tiny.en for optional explicit upload transcription,
with OS-limited codec worker, existing file_read confirmation/auth, shared12R native
budgets and existing chat/attachment records. No new store/registry/framework;
no cloud/local-recovery authority expansion. Whisper native calls are local for
cost accounting but remain unsupported by13 durable replay. Existing user speech
preferences are unchanged; upload confirmation is separate from browser capture.
Defaults off, no live settings/deployment. Source/real synthetic evidence and
remaining physical-device/visual/general acoustic gaps live in existing audio
report/ACTIVE. Codec licensing still bars unreviewed binary redistribution.

### Task14 visual diagnosis — 5 December2026

Preserve failed-Q4_0 evidence and successful Whisper source. Cached Moondream GGUF
lacks explicit pre-tokenizer metadata; upstream warns degraded fallback and has
separate phi-2 handling. Quantized-Moondream failures versus FP16 are also reported
upstream. Neither is confirmed local causality, so no speculative blob rewrite,
blanket runtime upgrade or extra model acquisition. Current runtime differs from
saved benchmark; current~262MiBfreeRAM prevents a safe native probe. First remedy
candidate is a bounded cached-model CPU-path diagnostic after memory recovery.
If needed, same-familyFP16 reuses projector/tooling but needs2.84GBadditionaldownload,
separate approval and measured memory/quality acceptance; Q8notautomaticallytried.
Sources/manifests/limits and actualdevice checklist are in existing audio docs.
This diagnostic is documentation-only for application source; prior tests valid,
visual availability staysfalse, no paid/cloud/deployment/Task15 or12R13change.

### Task14 cached CPU counterexample — 5 December2026

After owner-approved single-process RAM release, one accounted CPU-only cached
Moondream call returnedurn for a knownred square.20.234sdispatch; minimumavailable
RAM5315.5MiB, modelVRAM0, cleanupzero loadedmodels. CPUfallback/ampleRAM/current
runtime do not resolve visual acceptance, so stop repeatedcachedprompt runs.
Rootcause remains unproven (artifactmetadata/Q4 remain candidates); no blobpatch.
FP16 is the best-evidenced same-family next candidate, requiring2.84GBadditional
approveddownload and fresh boundedresource/quality acceptance, not automatic
substitution. Q8smaller but unproven; no variant sweep/framework/deployment.
Detailed comparison/measurements in existing audio report, private evidence onD.

### Task14 alternatives decision — 5 December2026

FP16 has no local benchmark and its languageweights are not cached (projector is);
owner confirmed no separate results. No repeat or acquisition. Compare constrained
capability and lifetime cost, not parameter labels: SmolVLM2-500M's actualweights
are2.03GB, installedPyTorch isCPU-only, and it needs a native adapter/processor.
Florence2-base's463MBweights are the smallest transfer but cover structured image
caption/OCR/detection, not the entire video/VQA gap. NativeTransformers support exists
for both; never auto-enable remote custom code or acquire anotherCUDAstack.
Qwen3-VL2B's1.89GBpinnedOllama artifact reuses the existing GPU runtime and general
visual interface, so it is the preferred first isolated evaluation pending separate
approval, not a proven solution. Granite2B is document-oriented secondary; retain
FP16 as diagnostic candidate, don't sweep variants or load oversizedcached36B.
Modelcard claims remain distinct from Echo evidence. Existing audio report caches
full comparison/provenance and bounded acceptance proposal; source stays unchanged,
A$0target and12R13/Constitution/oneinfrastructure remain. WholeTask14 notcomplete.

### Task14 approved Qwen-only evaluation and stop boundary — 5 December2026

Owner superseded FP16 acquisition approval with Qwen3-VL2B only. Pinned Apache2
existing-Ollama candidate passed three independently reviewed synthetic visual
fixtures within recorded memory/latency limits. No additional acquisition justified.
Conditional adapter source work then failed the first actual normalized-image
probe. Follow owner stop condition: preserve defaults-off partial work, do not
retry inference, claim integration acceptance or substitute another model. New
source review/integration acceptance remains open; prior audio/browser and12R13
invariants retained. Exact evidence, limitations and resumption in ACTIVE_TASK and
existing audio report. No live settings/deployment or Task15.

### Task14 prompt-budget diagnosis and resource admission — 5 December2026

Compare controlled requests before changing models/code. Same normalized image
proved generic prompt used128tokens without final; brief visible-object/colour/
shape prompt completed with original untrusted-data warning. Keep128cap and
truthful terminal checks; do not salvage partial answers or expose thinking.
Reuse existing local-media benchmark telemetry for4096MiBpreflight before codec/
vision dispatch, existing Task10keep_alive=0 and Task12R atomic accounting. Do not
add a resource daemon/scheduler/recovery store, kill apps or unload other workloads.
Task13 text recovery remains unchanged; visual/native durable replay unsupported.

Actual source synthetic image/two-frame video now pass. Admission is a snapshot,
not hard inference RAM isolation; short captions can still fail on other images.
A host memory burst was observed; its root cause remains unproven. Reversible service/startup/
Ollama server-limit proposals require owner approval and controlled application;
no OS/live changes made. Preserve per-request Task10 context8192/keepalive120,
which overrides server default residency; vision0 remains separate. Existing audio
report/ACTIVE hold exact evidence/rollback; future hardware/physical/device/general
acceptance not implied. Colibri remains deferred read-only evaluation, no acquisition.

### Approved operational RAM settings — 5 December2026

Owner approved reversible scoped startup/Ollama changes. Preserve originals privately;
user startup/env changes applied, but runningserver settings require separate safe
restart. Echo120sclientresidency preserved. Host-support service changes require manual
thermal/fan functionality checks; absence of SCMdependents is insufficient proof.
No silent serverrestart, servicekill or claim of permanent stability. Retain already
accepted Task14source/checks and physicaldevicegates; details inexistingreport/ACTIVE.
