# Reusable mathematical execution — bounded contract

Base1ab4f233, owner-approved Task15, LEIA: reuse existing deterministic decimal-l0/1
and its independent rational verifier. Metadata-only library assessment found
transitive SymPy1.14.0/NumPy2.5.1/SciPy1.18.0, no direct reproducible dependency
contract; Pint/Matplotlib absent. None adopted/imported. Advanced symbolic solving,
linear-system solving, optimisation, plots and unit algebra remain explicit future
work; installation alone is not acceptance. Existing engineering units remain valid.

## Operators and numerical semantics (defined before code)
One mathematical_execute ToolSpec: exact operation,left_json,right_json string keys.
JSON operands contain decimal literal STRINGS only, existing grammar (12 integer,
6 fractional digits, optional minus; no exponents/NaN/Unicode/coercion).
add/subtract/multiply/divide accept two scalar strings.
sum/mean accept nonempty vector and JSON null right operand; dot accepts equal
vectors; matvec accepts rectangular matrix and matching vector; polynomial accepts
descending-power coefficients and a scalar point, using Horner order.
Vectors <=16 elements, matrix <=4x4, polynomial <=8coefficients. No empty/ragged/
nested expressions, arbitrary code/eval, source/files, dynamic tool/op names.

All steps use unchanged decimal-l0/1: precision64, scale6, half-even per primitive,
not exact-final-rounding algebra. Sum starts0 and adds in input order; dot/matvec
multiply then add per element/row; mean divides ordered sum by count; Horner starts
first coefficient then multiply/add left-to-right. Each operand is validated by an
existing add-to-zero receipt; lexical input stays bound. Every arithmetic operation
and flag is retained. Terminal results may exceed12integer digits within old result
limit, but later primitive inputs must meet old grammar; otherwise fail with fixed
INTERMEDIATE_LIMIT rather than silently truncate/coerce. Division by zero fixed
failure; no success/partial receipt on any failure. Signed zero normalised by old
calculator. Output result_json is canonical JSON scalar/vector of fixed6place strings;
scalar_result is bare string for scalars or null for vectors. Selecting a vector's
scalar_result through Task13 fails its existing strict-string check.

## Resource and integrity contract
Combined raw operands <=4096 UTF8 bytes; each <=4000 (Task13 compatibility); reject
before JSON conversion. At most32 input validation receipts +32 operator receipts
=64 total; output <=65536 canonical UTF8 bytes, no truncation. Matrix outputs <=4
scalars; vector input <=16. Zero model calls/native processes/network/file writes.
Per-primitive existing execution-deadline checks; original host attempt/lease/time
budgets apply. Counts are arithmetic operations, not model invocations. Cooperative
checks are not hard OS CPU/RAM guarantees. No timing/performance claim before data.

Fixed reviewed helper-source pin binds unchanged decimal dependency. Verifier
reconstructs operation requests/wiring and requires independent rational verification
of EVERY supplied primitive receipt, exact count/order, whole output/hash/schema and
trusted revision. Rehashed wrong values, extra/dropped/swapped proofs, wrong inputs,
policy or source fail closed. No new receipt store/cache/scheduler. Existing Task13
worksheets own dependencies, identity, permission/confirmation, cancellation/recovery.

## Acceptance and examples
Reuse same operators/worksheet spine for unrelated synthetic weighted-basket cost,
coordinate transformation and polynomial calibration/summary problems; no named
formula-specific tools. Demonstrate multi-step result_json and scalar_result binding,
recovery and fresh authority. Existing opt-in EvaluationLab records actual exact/tamper
cases in its disposable domain database; no real user fixtures or learning claim.

Targeted tests independently check results/rounding (integer/rational oracle), bounds,
invalid shapes/literals/zero divisor/intermediate limits, ambient context/concurrency,
forged receipts/source pins/effect denial, real host budgets/denial/cancel/deadline/
recovery and cross-plan substitution. Preserve old assertions and signatures.
Independent read-only review of frozen diff/evidence mandatory, separate from historical
external GAUGE HOLD. No commit/push/acquisitions/deployment. Rollback additive maths
adapter/checkers/tests/docs only; retain old contracts, private data and historical runs.
