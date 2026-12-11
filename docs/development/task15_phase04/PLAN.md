# Task15 Phase04 — bounded engineering quantities

Owner approves local source implementation against merged master
`f8eee390b62cd93e3a856561b790ec7cfe8ae7f5`. No commit, push, deployment,
acquisitions, external calls or later-phase implementation. Keep Task14 deferred
physical/runtime/thermal/mobile/packaging/deployment gates and12R13 intact.

## Assessment and smallest extension

Phase01 already supplies strict decimal arithmetic and independent rational replay.
Phase02 supplies report previews with verified decimal cells; Phase03 supplies
selected repository metadata. Existing registry/permissions and Task13 own durable
execution. No existing unit converter or engineering formula adapter was found in
backend app/tests. Pint/SymPy remain conditional candidates: this finite exact-prefix
gap needs neither dependency nor repository acquisition. Reuse first under LEIA.

One `engineering_calculate` tool supports conversion between fixed SI-prefix units
and ideal DC electrical power, each mapped to exactly one decimal multiplication.
No intermediate rounded quantity or automatic composition, no expression parser,
unit guessing, general dimensional framework or another receipt/run store.

## Contract engineering-l0/1

Single exact outer input: `{"engineering_json":"<JSON>"}`. Maximum1024UTF8bytes
and codepoints, rejected before parsing. JSON object has exact mode-dependent keys,
string values <=20characters; duplicates, malformed, deep, type/unknown fields and
invalid UTF8 rejected. Decimal operands preserve Phase01 grammar: optional minus,
0 or1–12integer digits without leading zeros, optional1–6fractional digits. No
floats, Unicode digits, exponents, whitespace, NaN/Infinity, units inside values.

- Conversion: `{"mode":"convert","value":"123.456789","from_unit":"mm","to_unit":"m"}`.
  Only within one dimension: length `mm cm m km`, voltage `mV V kV`, current
  `mA A kA`, power `mW W kW`. Exact case-sensitive symbols. Prefix exponent
  differences yield exact factors10^-6 through10^6; identity factor1. Output unit
  is explicitly the requested unit. Other units/cross-dimension conversions fail.
- Power: `{"mode":"dc_power","voltage":"12.5","current":"0.2"}`.
  Inputs explicitly volts/amperes, output watts, signed convention P=V*I. No
  implicit AC/RMS/power-factor/efficiency claim. Negative inputs remain signed;
  this arithmetic does not validate measurement quality or operating conditions.

Phase01 working precision64, scale6, half-even and magnitude/length limits remain
unchanged. Exactly one final quantisation; `inexact` reports numeric loss and
`rounded` reports decimal digit discard, including zeros. Tiny conversions may
truthfully round to zero. Signed zero normalises. No reverse-roundtrip guarantee.
Submicro precision, arbitrary compound/offset/imperial units and safety-critical
design/sizing/thermal/electrical protection calculations are outside this adapter.

Fixed safe errors; no untrusted text in exception messages. Numeric errors retain
Phase01 fixed codes. Failures produce no verified success receipt in the host.

## Provenance, verification and executable interface

Receipt includes parsed lexical request, fixed policy, derived quantity/unit/rule,
result flags, nested Phase01 receipt, input SHA256, fixed trusted implementation
revision and canonical receipt SHA256. Canonical JSON reuses Phase01. Equivalent
JSON whitespace/key ordering shares a parsed-request receipt; decimal spellings
remain distinct. No user-supplied revision, hash-only trust or signatures claim.

Host pin binds LF-normalised engineering module source plus existing decimal pin;
both must match before dispatch/verification. A new source fingerprint is never
automatically approved. Verification independently replays the nested arithmetic
through existing rational oracle, checks derived operation, then reconstructs the
whole dimensional receipt. Relabelled units, altered results/flags/policy, wrong
request/revision and recomputed forgeries fail. Python/runtime compromise is not
addressed by hashes. Provenance reads are host source checks, not user file access.

Registry reuses `code_execution` permission plus explicit confirmation; model_free,
durable/replay_safe, cacheoff. Existing Task13 fresh authorization, source binding,
budgets, deadlines, cancellation, attempts, leases and recovery apply unchanged.
No cloud/provider call or live permission/skill changes. Optional executable skill
configuration through existing SkillPattern API (not automatically installed):

```json
{"version":1,"steps":[{"key":"engineering","tool":"engineering_calculate","inputs":{"engineering_json":{"$param":"engineering_json"}},"max_attempts":1}]}
```

Pass an `engineering_json` string parameter through the existing authenticated
skill run/confirmation route. No new endpoint/UI/client or export/citation capability.
Phase02 accepts decimal cells only; engineering receipt embedding/export is deferred.

## Verification and rollback

Use existing isolated offline pytest fixtures, actual registry/SQL/run records and
synthetic operands only. All supported pair mappings checked against explicit SI
rational values, plus tie/underflow/max-product flags, bounds/type/duplicate attacks,
rehashing, unit relabels, source pins, ambient/concurrency/effect denial, handler and
verifier zero-call budgets, disabled permission/tool, deadline expiry, cancellation,
durable recovery and attempt budget. Existing Phase01/02 registry/recovery regressions
cover shared unchanged infrastructure. Exact commands/results in ACTIVE_TASK and
protected evidence; independent reviewer must assess source and evidence separately.
Backend-only; no frontend changes/build required. No full suite or hosted CI claim.

Rollback: remove only the Phase04 module/tests/PLAN and added registry pin, wrappers
and ToolSpec; restore workflow status separately. Preserve all preexisting code and
private changes. No migration, live setting, data, deployment or new dependency to
undo. If later activated, revoke this tool via existing permission/enable controls
before rollback; do not edit historical receipts or silently replay old revisions.
