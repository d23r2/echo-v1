"""Owner-supplied standalone decimal-l0/1 candidate; no I/O or ambient context."""

import decimal
import hashlib
import json
import re

__all__ = ["CONTRACT", "CalculationFailure", "calculate"]
CONTRACT = "decimal-l0/1"
_MESSAGES = {
    "CONFIGURATION_ERROR": "Trusted implementation revision is missing or malformed.",
    "INVALID_REQUEST": "Request shape or value types are invalid.",
    "UNSUPPORTED_OPERATION": "Operation is not supported.",
    "INVALID_OPERAND": "An operand is not a valid decimal literal.",
    "DIVISION_BY_ZERO": "Division by zero is not permitted.",
    "RESULT_LIMIT": "Result exceeds the permitted limits.",
    "ARITHMETIC_ERROR": "Arithmetic raised an unexpected decimal signal.",
    "INTERNAL_ERROR": "Unexpected internal failure.",
}


class CalculationFailure(Exception):
    """Fixed safe code/message; never carries request data."""

    def __init__(self, code):
        if code not in _MESSAGES:
            code = "INTERNAL_ERROR"
        self.code = code
        self.message = _MESSAGES[code]
        super().__init__(self.message)


_KEYS = frozenset(("operation", "left", "right"))
_OPERATIONS = ("add", "subtract", "multiply", "divide")
_OPERAND_RE = re.compile(r"-?(0|[1-9][0-9]{0,11})(\.[0-9]{1,6})?")
_REVISION_RE = re.compile(r"[0-9a-f]{64}")
_MAX_OPERAND_LEN = 20
_MAX_RESULT_LEN = 32
_SCALE = 6
_QUANTUM = decimal.Decimal("0.000001")
_RESULT_BOUND = decimal.Decimal("1000000000000000000000000")
_ALLOWED_FLAGS = (decimal.Inexact, decimal.Rounded)
_UNEXPECTED_SIGNALS = (
    decimal.Clamped, decimal.DivisionByZero, decimal.FloatOperation,
    decimal.InvalidOperation, decimal.Overflow, decimal.Subnormal,
    decimal.Underflow,
)


def _fail(code):
    raise CalculationFailure(code) from None


def _fresh_context():
    return decimal.Context(
        prec=64, rounding=decimal.ROUND_HALF_EVEN, Emin=-128, Emax=128,
        capitals=1, clamp=0, flags=[],
        traps=[decimal.InvalidOperation, decimal.DivisionByZero,
               decimal.Overflow, decimal.FloatOperation],
    )


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def _sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def _parse_operand(text):
    if len(text) > _MAX_OPERAND_LEN or _OPERAND_RE.fullmatch(text) is None:
        _fail("INVALID_OPERAND")
    return decimal.Decimal(text)


def _format_fixed(value):
    sign, digits, exponent = value.as_tuple()
    if exponent != -_SCALE:
        _fail("INTERNAL_ERROR")
    text = "".join(map(str, digits)).rjust(_SCALE + 1, "0")
    out = text[:-_SCALE] + "." + text[-_SCALE:]
    if sign and not value.is_zero():
        out = "-" + out
    return out


def _calculate(request, implementation_revision):
    if (type(implementation_revision) is not str
            or len(implementation_revision) != 64
            or _REVISION_RE.fullmatch(implementation_revision) is None):
        _fail("CONFIGURATION_ERROR")
    if type(request) is not dict or len(request) != 3:
        _fail("INVALID_REQUEST")
    for key, value in request.items():
        if type(key) is not str or key not in _KEYS or type(value) is not str:
            _fail("INVALID_REQUEST")
    operation, left, right = request["operation"], request["left"], request["right"]
    if operation not in _OPERATIONS:
        _fail("UNSUPPORTED_OPERATION")
    dec_left, dec_right = _parse_operand(left), _parse_operand(right)
    if operation == "divide" and dec_right.is_zero():
        _fail("DIVISION_BY_ZERO")
    ctx = _fresh_context()
    try:
        if operation == "add":
            raw = ctx.add(dec_left, dec_right)
        elif operation == "subtract":
            raw = ctx.subtract(dec_left, dec_right)
        elif operation == "multiply":
            raw = ctx.multiply(dec_left, dec_right)
        else:
            raw = ctx.divide(dec_left, dec_right)
        quantized = ctx.quantize(raw, _QUANTUM)
    except decimal.DecimalException:
        _fail("ARITHMETIC_ERROR")
    for signal in _UNEXPECTED_SIGNALS:
        if ctx.flags[signal]:
            _fail("ARITHMETIC_ERROR")
    inexact, rounded = bool(ctx.flags[decimal.Inexact]), bool(ctx.flags[decimal.Rounded])
    if not quantized.is_finite() or quantized.copy_abs() >= _RESULT_BOUND:
        _fail("RESULT_LIMIT")
    result = _format_fixed(quantized)
    if len(result) > _MAX_RESULT_LEN:
        _fail("RESULT_LIMIT")
    validated_request = {"operation": operation, "left": left, "right": right}
    input_sha256 = _sha256_hex(_canonical({"contract": CONTRACT, "request": validated_request}))
    core = {
        "contract": CONTRACT, "request": validated_request,
        "policy": {"working_precision": 64, "scale": 6, "rounding": "ROUND_HALF_EVEN", "emin": -128, "emax": 128},
        "result": result, "inexact": inexact, "rounded": rounded,
        "implementation_revision": implementation_revision, "input_sha256": input_sha256,
    }
    receipt = dict(core)
    receipt["receipt_sha256"] = _sha256_hex(_canonical(core))
    return receipt


def calculate(request, *, implementation_revision=None):
    """Return a success receipt or a fixed safe failure."""
    try:
        return _calculate(request, implementation_revision)
    except CalculationFailure:
        raise
    except Exception:
        raise CalculationFailure("INTERNAL_ERROR") from None
