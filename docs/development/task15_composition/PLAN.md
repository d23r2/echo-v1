# Bounded safe skill composition — frozen pre-implementation contract

Owner-approved Task15 increment after Phase06 merge06c65654. Reuse existing
SkillPattern/Plan/PlanStep/ToolRun and EvaluationRun/Result; no parallel execution,
learning, memory or receipt framework. Existing reasoning/persona/Atlas unchanged.

## Inputs and budgets
Existing manifest version/ordered dependency graph, at most12steps,12inputs/step,
24parameters and32000-character manifest. New reference shape exactly
`{"$step":"earlier_key","output":"declared_root_key"}`; source must be an explicit
prior dependency. No paths, expressions, nested lookups, arbitrary run IDs or coercion.
Only exact string root outputs. New composed manifests require ALL tools to be durable,
model_free, replay_safe, noncacheable and semantically verified with contract revision;
DB-context verifiers deferred. No generic write/native/model/search composition.
Each resolved input <=4000 UTF-8 bytes; max48000 bytes per step from12existing fields,
max576000 total resolved input bytes across12steps (references/literals/params alike).
At most36 reserved attempts total,1–3/step; owner may lower max_tool_calls to zero.
Existing300s default/3600s maximum ORIGINAL deadline, no renewal on recovery.
Zero model dispatches; no external I/O or native actions added. Bounds are admission
limits, not OS RAM/CPU isolation; deadlines cooperative, not forced preemption.

## Integrity, authority and recovery
Additive composed contract source binding; legacy manifests/hash construction unchanged.
Producer must be completed same-plan reserved run, current reviewed revision and fresh
permission/confirmation, matching resolved inputs/fingerprint/output hash AND full
semantic replay. Bind producer step/run/output identity into consumer fingerprint.
Unexpected output shape/size, revised source, dependency tamper, rehashed forged
receipts, stale authority or missing provenance fails closed before consumer dispatch.
Revalidate original ownership/deadline after verification; preserve leases, attempts,
idempotency, cancellation, crash windows and conservative unknown-effect handling.
No cache for new composed runs; no migration or live skill activation.

## GAUGE acceptance criteria (defined before code)
1. Deterministic two-step receipt chain proves output reuse; legacy hashes remain valid.
2. Reject unknown/forward/self/undeclared references and non-string/overbudget outputs;
   no implicit data conversion, hidden expression or source context disclosure.
3. Revalidate source/consumer enabled/permission/confirmation and source revision.
4. Reject altered dependency graph/run identity/inputs/output, including validly rehashed
   wrong results; semantic replay, not hash-only acceptance.
5. Zero attempt budget, original deadline, cancellation and lost ownership prevent
   further dispatch; completed-late is not successful execution.
6. Restart reuses verified completion without redispatch, preserves attempt accounting,
   and detects tampering instead of silently repairing success receipts.
7. Existing EvaluationLab records explicit isolated composition outcomes, including
   tamper rejection; no user-domain fixture pollution or inferred learning claim.
8. Separate local read-only reviewer binds exact diff/test logs/manifest, reports
   PASS/REPAIR/HOLD. Reuse applicable evidence; do not relabel historical external
   GAUGE HOLD as external PASS or disclose source externally.

Targeted tests cover each criterion and existing skill/recovery/registry regressions;
lint/diff/secret checks required. No full-suite/frontend/model benchmarks. Stop before
commit/push/deployment/Task16. Rollback only these additive source/test/PLAN changes;
preserve old receipts/plans/private data. New composed manifests need this code and
must fail closed under rollback; retain evidence and never rewrite historical runs.
