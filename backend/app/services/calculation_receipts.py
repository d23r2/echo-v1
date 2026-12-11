"""Host-only pin and independent arithmetic replay for decimal-l0/1 receipts.

No new execution/store/cache. The registry supplies a fixed reviewed source pin;
recomputing a fingerprint never approves it. Source reads are host provenance,
not an effect of the standalone calculator.
"""

import decimal
import hashlib
import json
import re
from fractions import Fraction
from pathlib import Path

from app.services import deterministic_calculation as candidate

_POLICY = {"working_precision": 64, "scale": 6, "rounding": "ROUND_HALF_EVEN", "emin": -128, "emax": 128}
_FIELDS = {"contract", "request", "policy", "result", "inexact", "rounded",
           "implementation_revision", "input_sha256", "receipt_sha256"}
_LITERAL = re.compile(r"-?(0|[1-9][0-9]{0,11})(\.[0-9]{1,6})?")
_HEX = re.compile(r"[0-9a-f]{64}")
# Detect replacement of candidate functions/code after the reviewed module import.
_FUNCTIONS = tuple((name, value, value.__code__) for name, value in vars(candidate).items()
                   if callable(value) and hasattr(value, "__code__"))


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def source_fingerprint():
    sources = {}
    for name in ("deterministic_calculation.py", "calculation_receipts.py"):
        data = Path(__file__).with_name(name).read_bytes().replace(b"\r\n", b"\n")
        sources[name] = hashlib.sha256(data).hexdigest()
    return hashlib.sha256(canonical({"contract": "decimal-l0/1", "sources": sources})).hexdigest()


def assert_revision(expected_revision):
    if (type(expected_revision) is not str or _HEX.fullmatch(expected_revision) is None
            or source_fingerprint() != expected_revision):
        raise candidate.CalculationFailure("CONFIGURATION_ERROR")
    for name, value, code in _FUNCTIONS:
        if getattr(candidate, name, None) is not value or value.__code__ is not code:
            raise candidate.CalculationFailure("CONFIGURATION_ERROR")


def calculate(request, *, expected_revision):
    assert_revision(expected_revision)
    return candidate.calculate(request, implementation_revision=expected_revision)


def _expected(request, revision):
    # Independent validation and integer/rational result oracle, not candidate replay.
    if (type(request) is not dict or set(request) != {"operation", "left", "right"}
            or any(type(k) is not str or type(v) is not str for k, v in request.items())):
        raise ValueError("Invalid calculation request")
    op, left, right = request["operation"], request["left"], request["right"]
    if op not in ("add", "subtract", "multiply", "divide"):
        raise ValueError("Invalid calculation operation")
    if any(len(v) > 20 or _LITERAL.fullmatch(v) is None for v in (left, right)):
        raise ValueError("Invalid calculation operand")
    a, b = Fraction(left), Fraction(right)
    if op == "add":
        exact = a + b
    elif op == "subtract":
        exact = a - b
    elif op == "multiply":
        exact = a * b
    else:
        if not b:
            raise ValueError("Invalid calculation divisor")
        exact = a / b
    scaled = abs(exact) * 1_000_000
    integer, remainder = divmod(scaled.numerator, scaled.denominator)
    if 2 * remainder > scaled.denominator or (2 * remainder == scaled.denominator and integer % 2):
        integer += 1
    whole, fraction = divmod(integer, 1_000_000)
    result = ("-" if exact < 0 and integer else "") + f"{whole}.{fraction:06d}"
    # Flags are decimal representation semantics; do not infer Rounded from value equality.
    ctx = decimal.Context(prec=64, rounding=decimal.ROUND_HALF_EVEN, Emin=-128, Emax=128,
                          capitals=1, clamp=0, flags=[], traps=[decimal.InvalidOperation,
                          decimal.DivisionByZero, decimal.Overflow, decimal.FloatOperation])
    with decimal.localcontext(ctx) as local:
        x, y = decimal.Decimal(left), decimal.Decimal(right)
        if op == "add":
            raw = x + y
        elif op == "subtract":
            raw = x - y
        elif op == "multiply":
            raw = x * y
        else:
            raw = x / y
        raw.quantize(decimal.Decimal("0.000001"))
        inexact, rounded = bool(local.flags[decimal.Inexact]), bool(local.flags[decimal.Rounded])
    if inexact != (exact != Fraction(result)) or abs(Fraction(result)) >= 10**24 or len(result) > 32:
        raise ValueError("Calculation replay failed")
    core = {"contract": "decimal-l0/1", "request": dict(request), "policy": dict(_POLICY),
            "result": result, "inexact": inexact, "rounded": rounded,
            "implementation_revision": revision,
            "input_sha256": hashlib.sha256(canonical({"contract": "decimal-l0/1", "request": request})).hexdigest()}
    return {**core, "receipt_sha256": hashlib.sha256(canonical(core)).hexdigest()}


def verify(request, receipt, *, expected_revision):
    """Reject forged-but-rehashed arithmetic, wrong input, schema or trusted revision."""
    assert_revision(expected_revision)
    try:
        if type(receipt) is not dict or set(receipt) != _FIELDS:
            return False
        if type(receipt["request"]) is not dict or type(receipt["policy"]) is not dict:
            return False
        if type(receipt["result"]) is not str or len(receipt["result"]) > 32:
            return False
        if any(type(receipt[k]) is not bool for k in ("inexact", "rounded")):
            return False
        if any(type(receipt[k]) is not str or _HEX.fullmatch(receipt[k]) is None
               for k in ("implementation_revision", "input_sha256", "receipt_sha256")):
            return False
        return canonical(receipt) == canonical(_expected(request, expected_revision))
    except (ValueError, TypeError, ArithmeticError):
        return False
