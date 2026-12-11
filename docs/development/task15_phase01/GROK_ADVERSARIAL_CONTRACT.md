# Grok standalone adversarial-test contract — Phase01 (INACTIVE)

## Assignment and activation

Prepare future independent adversarial tests against the public callable contract
below. This packet is planning only; no test code, execution or transmission is
authorised now. Separate owner approval must bind the exact packet, recipient/model,
purpose and call/deadline/spend bounds; these are UNSET. Current dispatch budget is
zero, no retries/fallbacks. A subscription is not API entitlement or disclosure consent.
Do not request the implementation, repository, Claude's answer or any private context.

When separately activated, deliver a standard-library test suite/specification taking
an externally supplied callable adapter, failure taxonomy and minimal reproducible
counterexamples. No implementation code, dependency installation, shell/browser tools,
private files or live services. Use independent rational/integer arithmetic for the
result oracle and hard-coded golden fixtures; verify decimal flags separately against
specified context semantics. Avoid copying a candidate implementation's algorithm.
Do not claim a black-box candidate passed when none was supplied/executed. Outcomes
are `test_plan`, `blocked`, `partial` or actual measured pass/fail with receipts.

## Proposed normative contract: decimal-l0/1

This is an inactive task specification. Numerical choices are proposed Phase01
limits, not permission to execute, send data, deploy or alter a host application.
No repository/source access is needed or authorised.

**Interface.** A pure standard-library Python callable `calculate(request, *,
implementation_revision)` returns one success receipt or raises `CalculationFailure`
with a fixed safe `code`. Request is a plain JSON object with EXACTLY three keys:
`operation`, `left`, `right`. All three values are strings; numbers, booleans, null,
arrays, extra keys and arbitrary objects are rejected. Operations are exactly
`add`, `subtract`, `multiply`, `divide`; binary left/right order is preserved.
No optional per-request precision, rounding, expressions, units or context fields.

**Operands.** ASCII full-match grammar:
`-?(0|[1-9][0-9]{0,11})(\.[0-9]{1,6})?`.
At most20 characters,12 integer digits,6 fractional digits, absolute value<10^12.
Do not trim or coerce. No plus sign, exponent, whitespace, Unicode digits, leading
zeros except zero itself, NaN, infinity, separators, `.5` or `1.`. Signed zero and
trailing fractional zeros are valid; raw valid input spellings are receipt-bound.
Check lengths/types before expensive conversion; no nested traversal or eval/exec.

**Arithmetic.** Fresh local decimal context per call: precision64 significant digits,
ROUND_HALF_EVEN, Emin=-128, Emax=128, clamp=0. Clear flags; traps are enabled only for
InvalidOperation, DivisionByZero, Overflow and FloatOperation. Working Inexact/Rounded
are not exceptions. Perform the one operation, quantize once to0.000001 with half-even,
then read accumulated Inexact and Rounded flags. Never inherit or change ambient
context. Exact input coefficient/product bounds fit this working precision; division
can be inexact. Do not claim arbitrary-precision/general-expression mathematics.

**Output.** Fixed-point string with exactly6 fractional digits, never exponent/float.
Normalize any rounded/signed zero to `0.000000`; a nonzero tiny result may round to
zero with `inexact=true`. Check finite result, absolute rounded result<10^24 and
formatted length<=32 including sign/dot. Refuse violations, never widen/truncate to fit.
`inexact` means a numeric value was changed by working/final rounding. `rounded`
is the accumulated decimal Rounded flag: discarded zero digits may set it even
when `inexact=false`. Neither flag is a confidence/probability score.

**Errors and precedence.** Validate trusted revision context first, then request
shape/value types, operation, left operand, right operand, zero divisor, arithmetic
and result limits. Codes: `CONFIGURATION_ERROR` (missing/malformed trusted revision),
`INVALID_REQUEST` (shape/types/unknown fields), `UNSUPPORTED_OPERATION`,
`INVALID_OPERAND` (grammar/length/literal limits), `DIVISION_BY_ZERO` (including -0),
`RESULT_LIMIT`, `ARITHMETIC_ERROR` (unexpected decimal signal), `INTERNAL_ERROR`
(unexpected internal failure). Fixed safe messages only: no raw invalid payload,
exception text, stack, paths or private context. Errors produce NO success receipt.
No automatic retry, precision escalation, float conversion, model or network fallback.
The host maps failures to truthful failed/blocked outcomes, never completed-with-error.

**Receipt.** Return exactly the following deterministic fields:
`contract`, `request`, `policy`, `result`, `inexact`, `rounded`,
`implementation_revision`, `input_sha256`, `receipt_sha256`.
`contract` is `decimal-l0/1`; request preserves the three raw validated strings.
`policy` is exactly {"working_precision":64,"scale":6,"rounding":"ROUND_HALF_EVEN",
"emin":-128,"emax":128}. Booleans must be actual booleans.
Trusted revision is64 lowercase hex characters supplied by an authorised host, not
accepted from request fields. The pure function cannot attest its own deployment.
Do not read files to derive this value or invent a host signature.

Canonical JSON for hashing: sorted object keys, compact separators comma/colon,
ASCII-escaped strings, no whitespace/newline, UTF8 encoding, no floats/NaN.
`input_sha256` is lowercase SHA256 of canonical {"contract":"decimal-l0/1",
"request":<validated raw request>}. `receipt_sha256` hashes the complete receipt
core EXCLUDING ONLY receipt_sha256, including the input digest and trusted revision.
No timestamps, run IDs, duration, random IDs or machine information inside the core.
Execution metadata belongs to the host envelope, not deterministic result bytes.

A receipt verifier checks exact schema/types, recomputes arithmetic/policy/flags and
both digests, then compares the revision/result with trusted host records. An unkeyed
hash alone proves neither authenticity nor arithmetic correctness: an attacker can
recompute it. A forged internally consistent result still fails arithmetic replay;
a changed revision fails host binding. No new ledger, signing service or cache.

**Execution boundary.** Pure L0: zero model/provider calls, network, subprocesses,
filesystem/database writes, telemetry, external tools or generated-code execution.
Host owns pre-dispatch permission/disabled-tool/deadline/cancellation checks and
existing run/idempotency records. It must not claim hard wall-clock preemption from
a synchronous pure function. If interrupted before a verified terminal record,
report truthful host interruption/unknown status; do not fabricate a receipt or replay
unrelated actions. Do not introduce a new executor/agent framework/recovery store.

## Synthetic fixtures (no private inputs)

All rows use a valid synthetic trusted revision of64 zero characters ONLY in tests;
it is not a production implementation pin. Result and inexact expectations follow.

| operation | left | right | result | inexact |
|---|---|---|---|---|
| add | 0.1 | 0.2 | 0.300000 | false |
| subtract | 1 | 2 | -1.000000 | false |
| multiply | 12.5 | 4 | 50.000000 | false |
| divide | 1 | 8 | 0.125000 | false |
| divide | 1 | 3 | 0.333333 | true |
| divide | 2.469133 | 2 | 1.234566 | true |
| divide | 2.469131 | 2 | 1.234566 | true |
| divide | -2.469133 | 2 | -1.234566 | true |
| add | -0 | 0 | 0.000000 | false |
| multiply | 0.000001 | 0.000001 | 0.000000 | true |
| multiply | 999999999999.999999 | 999999999999.999999 | 999999999999999998000000.000000 | true |
| divide | 999999999999.999999 | 0.000001 | 999999999999999999.000000 | false |

For add0.1/0.2, rounded=false. For divide1/3 and half-even examples, rounded=true.
For multiply0.000001/0.000001, rounded=true. Other Rounded expectations must be
checked against the explicit context rules, not guessed from display precision.
Verify distinct input hashes for equivalent lexical inputs such as `1.0`/`1.00`,
but equal numeric results. Repeated calls with identical request/revision must yield
identical complete receipts independent of ambient context and scheduling.

Required invalid vectors: `divide,1,0` and `divide,1,-0` -> DIVISION_BY_ZERO;
operand `1e2`, `NaN`, `Infinity`, `+1`, `01`, `.5`, `1.`, ` 1`, `1 `, Unicode digits,
`0.0000001`, `1000000000000`, overlong text or import-like strings -> INVALID_OPERAND.
A numeric/bool operand or extra `context`/`precision` key -> INVALID_REQUEST;
unknown operation -> UNSUPPORTED_OPERATION; invalid revision -> CONFIGURATION_ERROR.
Never echo import-like/malicious inputs in an error or execute them.

Reference request add0.1/0.2 with the64-zero synthetic revision:
input_sha256=`0c7eefdacd8cd1fe4f6850a22b1f5b7952c462f43f21d72d13d855ba554ca97e`;
receipt_sha256=`bbba7ce2fff246ed58c660c4de78463ded5c1e17eb5f8e04eee97a8a534703b5`.
These fixture digests assume exactly the receipt/core/policy rules above, result
0.300000, inexact=false and rounded=false. They are not credentials or signatures.

## Grok adversarial coverage / isolation

- Exercise every operation, signs, zero, exact and repeating division, half-even
  ties (positive/negative), rounding to zero, maximum accepted literals/output.
- Mutate types/keys, lengths, separators, Unicode/confusables/control characters,
  exponent/payload strings and hostile ambient decimal contexts. Confirm no ambient
  mutation, resource-dependent result or global flag leakage across concurrent calls.
- Propose bounded property cases: exact commutativity only where applicable, result
  oracle at6places; never assert general associativity/distributivity after rounding.
- Check request immutability, fixed output shape/types, canonical hashes/lexical
  sensitivity, reordered JSON keys, tampering and revision mismatch. Demonstrate a
  recomputed forged digest is NOT proof of correct arithmetic or trusted provenance.
- Verify errors do not yield a success receipt or expose hostile payloads. Count
  attempted forbidden effects using local test doubles: zero model/network/process/
  file writes. No real effects to prove denial. Host deadline/permission/recovery
  scenarios are integration requirements, not claims a standalone oracle executed.

Return findings only when backed by a concrete input, expected result/error and
repeatable oracle, with assumptions/uncertainty and no fabricated execution. One
model agreeing with another is not empirical evidence or authority to raise confidence.
If the contract is contradictory or untestable, stop and identify the exact rule.

Context permitted: this packet only. No source/patches/local paths, private user
records, protected evidence, credentials or hidden reasoning; no further model/tool
fan-out. Any future disclosure needs the host's explicit minimised payload/recipient
approval boundary. Keep original budgets/deadlines across handoffs; no cloud or
external-action replay authority follows from test design.
