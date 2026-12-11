# Task15 Phase01 — bounded decimal receipts

Historical planning scope at approved master24c08d14. No application code, tests, dependency,
provider, disclosure, deployment or settings change is authorised. Proposed numeric
policy version is decimal-l0/1: binary decimal-string operands (12integer/6fractional
digits), workingprecision64, outputscale6/half-even. These are concrete scoped draft
choices, not general numerical/units/engineering certification or operational limits
silently applied to Echo. Review/approval precedes implementation.

The owner subsequently approved bounded local implementation using the supplied
Claude/Grok artifacts. The implementation checkpoint below supersedes the earlier
planning-only authority; standalone contracts retain their original numerical rules.
Current authority excludes external calls, commit/push, deployment, acquisitions
and any later phase. No live permissions, cloud or containment settings changed.

## Rationale and smallest scope

Use Python's existing decimal/hashlib/json facilities, explicit operations rather
than expression parsing, and fixed policy rather than caller-controlled precision.
The admitted coefficient/product sizes fit64digits; output supports24integer digits
and6fractional digits within32characters. Division can be inexact and receipts state
that. No solver, CAS, units framework, external model, file export or new dependency.

The two standalone source-free packets each embed the complete normative interface,
fixtures, hashing/error rules and authority limits; neither needs access to this plan,
Echo source or the other packet. Duplicated normative text is intentional so either
can be independently reviewed without disclosing repository context. Keep versions
and fixture hashes identical; any semantic change requires both packets updated and
reviewed, not silent divergence. No packet had been sent or activated during planning;
the owner later supplied the standalone Claude/Grok responses for local integration.

## Local-only integration map (NEVER include in a provider packet)

Reuse existing ToolSpec/ToolRun and SkillPattern/Plan/PlanStep paths in
backend/app/services/tool_registry.py and skill_execution.py. Existing skill schemas
support operation/left/right as string parameters, so do not broaden input binding
or output chaining just to add arithmetic. Proposed future handler module name is
local maintainer choice; no external source-reading implementation assignment.

Keep actual calculations pure, separate from the existing SQL execution envelope.
An error must raise/map into the registry's failed/blocked path: returning an error
dictionary from a handler could otherwise be stamped completed. Validate trusted
configuration separately from untrusted request. Do not persist a success receipt
or verified-output claim on failed/deadline-invalid numeric execution. An arithmetic
run that actually finishes during plan cancellation may retain its receipt, while
the cancelled plan stays cancelled and cannot be resumed. Private run
inputs are never outbound context; fixed safe errors must not echo malformed values.

Declare durable/replay-safe only after the pure deterministic contract is reviewed.
Start cacheable=false. Existing revision hashing includes handler text/metadata but
not arbitrary imported helper changes. Bind an approved literal implementation/
policy fingerprint in the adapter contract and verify actual helper/policy against
that pin before success; a change/mismatch fails closed until reviewed. Do not
recompute a fresh pin and automatically trust changed code. Trusted revision belongs
to host context, not the three-key user payload. No new ledger, scheduler or cache.

Existing permissions/enabled-tool checks, cumulative tool/physical-call budgets,
original deadlines, identity leases, idempotency and unknown-outcome rules remain
unchanged. Pure L0 must make zero model calls, including retries/fallback. Do not
promise hard process preemption or extend cloud/stream/browser/native replay. Check
fresh permission even if future cache reuse is separately approved. A deterministic
hash is integrity evidence relative to trusted records, not a signature/truth oracle.

## Separate future assignments

- Claude: standalone stdlib implementation proposal, no repository integration.
- Grok: independent black-box vectors/test proposal using rational/integer oracle,
  not source inspection or review of Claude's answer.
- Local maintainer: integrate only an approved/reviewed artifact into the existing
  registry and map failures, permissions, receipts, budgets and recovery correctly.
  Independent reviewer validates implementation and tests; never self-approve.

Do not automatically invoke both specialists. Contracts are available if separately
approved and measurable value justifies context/cost; L0/local validation remains
preferred. All recipient/model/payload-hash/approval/call/deadline fields remain
unset, current dispatch budget0. Sanitisation never grants disclosure permission.
No source, protected Task14 evidence, private records or paths go into either packet.

## Verification and acceptance plan (not executed application tests)

Future proposed tests: a small deterministic_calculation unit file plus relevant
existing tool_registry/skill_execution/skill_recovery tests; reliability/cloud-boundary
regressions only as affected. Prove fixed64/6context even when ambient settings change,
golden hashes, exact/rounded/inexact semantics, failures, zero effects/model calls,
fresh denial, pinned-helper mismatch, receipts under interrupted/terminal recovery.
No failed operation becomes completed. Existing offline fixtures/commands are reused;
no full-suite rerun or new test framework is required for planning.

During planning only, arithmetic of12synthetic vectors and baselinehashes was checked
with stdlib decimal/hashlib to prevent contradictory documentation. No calculator
module/test implementation or application import was written/run. Numeric results
are not verification of a future implementation. Documentation consistency/link/
diff and sanitised-packet checks are required before handoff.

## Deferred scope and rollback

Preserve Constitution/Council/Atlas/12R13/LEIA and all Task14 indicator/thermal/mobile/
packaging/deployment deferrals. Unaccepted capabilities stay outside operational
scope; no runtime profile changed. No units/financial/structural-safety certification,
DOCX/XLSX output, browser/CAD control, new models or Task16. No commit/push/merge.
Rollback of planning only removes these three draft documents at owner direction;
there is no application/data/runtime change to undo. Stop after contract review.

## Approved local implementation checkpoint — 11 December 2026

The numerical contract, 12 fixed fixtures/flags and two reference hashes are
unchanged. `deterministic_calculation.py` transcribes the supplied Claude candidate,
with formatting/docstring compaction; it is not an exported byte-identical artifact.
The supplied Grok suite is repaired locally: closure-based adapter injection, exact
rational multiplication/half-even oracle actually used, full ambient-context
assertions, concurrent calls and forbidden-effect probes. Missing original attached
bundles were not fabricated. Prior independent standalone results are owner-reported;
no specialist was called for implementation or this resumption.

`calculation_receipts.py` independently replays result arithmetic using rational
integers and decimal representation flags in a fresh context. Exact schema/type,
input, fixed source revision and canonical receipt checks reject recomputed forgeries.
The fixed registry pin covers calculator and verifier source after LF normalization;
it does not automatically trust changed code. Hashes provide integrity relative to
trusted host records, not signatures or protection against a compromised Python
process/filesystem. The host reads source for provenance; the pure calculator does
not perform I/O. No model/network/process/file-write capability is added.

`decimal_calculate` reuses ToolSpec/ToolRun and Task13 skills, with the existing
`code_execution` permission (normally ask-first), explicit confirmation, cache off
and pure replay-safe semantics. Fresh and recovered output undergo arithmetic
verification. Only numeric contracts add optional verification/pin/model-free
revision fields; legacy revision digests are preserved. An isolated zero-call 12R
scope protects direct handlers and recovered verifiers without reducing/resetting
the caller's remaining budget. Numeric before/after deadline checks prevent late
receipt acceptance. This is cooperative checking, not hard process preemption.

Exact commands/environment and evidence live in ACTIVE_TASK and protected Task15
records. Recovered baseline:74passed51.68s across adversarial/numeric/registry/skill/
recovery files. Fresh interim integration:36passed26.68s. Final affected numeric
file:27passed20.15s, including two real process crash/restart windows and zero-call/
deadline checks. These overlap; do not add them as independent coverage totals.
Unchanged standalone and legacy recovery evidence is reused. Scoped Ruff and diff
checks pass; no full suite/frontend gate applies to this backend-only addition.

GAUGE's supplied HOLD requires the actual diff from `24c08d14` and replay evidence,
not merely standalone arithmetic success. Prepare them locally. A bounded repository
independent review is separate from that external GAUGE signoff. Current owner
instruction forbids external calls/disclosure: no GAUGE message or approval claim.
No commit, push, deployment or later phase follows.

Rollback only if directed: selectively revert the four Phase01 service changes and
its two test additions, retaining prior planning/private work and original artifacts.
No schema/data migration, live permission/settings change or dependency installation
needs undoing. Existing deployments and historical run records are untouched.

Independent local review subsequently found a recovered-receipt deadline gap.
Two regressions reproduced it; completed-step and crash-completed receipt paths
now recheck the original deadline after replay and before accepting completion.
Fresh affected numeric/skill/recovery verification:69passed53.97s. Prior27/36/74
results remain overlapping historical evidence. Separate GAUGE approval is pending.

Independent local rereview Verified the corrected integration and immutable
snapshot02. No further in-scope findings. The source/test bytes are frozen for
handoff; this local verdict does not clear the separate GAUGE HOLD or authorise
source transmission, publication, commit or deployment.

Subsequent owner-authorised separate local GAUGE-criteria review directly inspected
the actual scoped diff, manifests and synthetic replay/regression evidence: PASS.
The historical external source-free HOLD is preserved separately; its evidence
boundary did not establish an implementation defect. Owner now authorises only
an isolated local implementation commit, with immutable six-file/evidence binding.
No repeated tests, external disclosure, push, merge, deployment or Phase02.
