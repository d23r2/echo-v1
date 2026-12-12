"""Bounded reusable fixed-point operators over existing verified decimal receipts."""
import hashlib
import json
from pathlib import Path

from app.providers.base import check_execution_deadline
from app.services import calculation_receipts as arithmetic
from app.services.deterministic_calculation import CalculationFailure

CONTRACT = "mathematical-execution/1"
_POLICY = {"max_input_bytes": 4096, "max_vector": 16, "max_matrix_dimension": 4,
           "max_coefficients": 8, "max_receipts": 64, "max_output_bytes": 65536,
           "arithmetic": "decimal-l0/1", "rounding": "per-primitive-half-even-scale6",
           "units": "untyped; no dimensional inference", "design_certification": False}
_OPERATIONS = ("add", "subtract", "multiply", "divide", "sum", "mean", "dot", "matvec", "polynomial")


class MathematicsFailure(ValueError):
    def __init__(self, code="INVALID_REQUEST"):
        self.code = code
        super().__init__({"INVALID_REQUEST": "Invalid mathematical operator request.",
                          "INVALID_NUMBER": "A numeric literal is outside the supported domain.",
                          "INTERMEDIATE_LIMIT": "An intermediate exceeds the arithmetic domain.",
                          "DIVISION_BY_ZERO": "Division by zero is not permitted.",
                          "OUTPUT_LIMIT": "Mathematical output exceeds the limit.",
                          "CONFIGURATION_ERROR": "Mathematical source revision mismatch."}[code])


def _hash(value):
    return hashlib.sha256(arithmetic.canonical(value)).hexdigest()


def source_fingerprint(calculation_revision):
    source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return _hash({"contract": CONTRACT, "source_sha256": hashlib.sha256(source).hexdigest(),
                  "calculation_revision": calculation_revision})


def _assert_revision(revision, calculation_revision):
    if type(revision) is not str or revision != source_fingerprint(calculation_revision):
        raise MathematicsFailure("CONFIGURATION_ERROR")
    arithmetic.assert_revision(calculation_revision)


def _object(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise MathematicsFailure()
        value[key] = item
    return value


def _parse(request):
    if (type(request) is not dict or set(request) != {"operation", "left_json", "right_json"}
            or any(type(v) is not str for v in request.values())
            or request["operation"] not in _OPERATIONS):
        raise MathematicsFailure()
    raw = [request["left_json"], request["right_json"]]
    try:
        if any(len(v) > 4000 for v in raw) or sum(len(v.encode("utf-8")) for v in raw) > 4096:
            raise MathematicsFailure()
        left, right = (json.loads(v, object_pairs_hook=_object) for v in raw)
    except (ValueError, RecursionError, UnicodeError):
        raise MathematicsFailure() from None
    op = request["operation"]

    def scalar(value):
        return type(value) is str and len(value) <= 20

    def vector(value, limit=16):
        return type(value) is list and 1 <= len(value) <= limit and all(scalar(x) for x in value)

    valid = False
    if op in _OPERATIONS[:4]:
        valid = scalar(left) and scalar(right)
        numbers = [left, right]
    elif op in ("sum", "mean"):
        valid = vector(left) and right is None
        numbers = left
    elif op == "dot":
        valid = vector(left) and vector(right) and len(left) == len(right)
        numbers = [*left, *right] if valid else []
    elif op == "polynomial":
        valid = vector(left, 8) and scalar(right)
        numbers = [*left, right] if valid else []
    else:
        valid = (type(left) is list and 1 <= len(left) <= 4 and all(vector(row, 4) for row in left)
                 and vector(right, 4) and all(len(row) == len(right) for row in left))
        numbers = [x for row in left for x in row] + right if valid else []
    if not valid:
        raise MathematicsFailure()
    return op, left, right, numbers


def _execute(parsed, primitive):
    op, left, right, numbers = parsed
    # Reuse the existing literal validator; validation receipts preserve lexical inputs.
    for number in numbers:
        primitive("add", number, "0", True)

    def step(operation, a, b):
        return primitive(operation, a, b, False)["result"]

    def total(values):
        value = "0"
        for item in values:
            value = step("add", value, item)
        return value

    def dot(a, b):
        value = "0"
        for x, y in zip(a, b, strict=True):
            product = step("multiply", x, y)
            value = step("add", value, product)
        return value

    if op in _OPERATIONS[:4]:
        return step(op, left, right)
    if op == "sum":
        return total(left)
    if op == "mean":
        return step("divide", total(left), str(len(left)))
    if op == "dot":
        return dot(left, right)
    if op == "matvec":
        return [dot(row, right) for row in left]
    value = left[0]
    if len(left) == 1:
        return step("add", value, "0")
    for coefficient in left[1:]:
        value = step("add", step("multiply", value, right), coefficient)
    return value


def _assemble(request, parsed, result, proofs, revision):
    core = {"contract": CONTRACT, "request": dict(request), "policy": dict(_POLICY),
            "implementation_revision": revision, "input_sha256": _hash({"contract": CONTRACT, "request": request}),
            "kind": "vector" if type(result) is list else "scalar", "result": result,
            "result_json": arithmetic.canonical(result).decode("ascii"),
            "scalar_result": None if type(result) is list else result,
            "input_checks": len(parsed[3]), "operator_calls": len(proofs) - len(parsed[3]),
            "inexact": any(r["inexact"] for r in proofs), "rounded": any(r["rounded"] for r in proofs),
            "arithmetic": proofs}
    if len(arithmetic.canonical(core)) > 65000:
        raise MathematicsFailure("OUTPUT_LIMIT")
    return {**core, "receipt_sha256": _hash(core)}


def calculate(request, *, expected_revision, calculation_revision):
    _assert_revision(expected_revision, calculation_revision)
    parsed = _parse(request)
    proofs = []

    def primitive(op, left, right, validation):
        check_execution_deadline()
        if len(proofs) >= 64:
            raise MathematicsFailure("OUTPUT_LIMIT")
        try:
            receipt = arithmetic.calculate({"operation": op, "left": left, "right": right},
                                           expected_revision=calculation_revision)
        except CalculationFailure as exc:
            code = ("INVALID_NUMBER" if validation else "DIVISION_BY_ZERO" if exc.code == "DIVISION_BY_ZERO"
                    else "INTERMEDIATE_LIMIT")
            raise MathematicsFailure(code) from None
        proofs.append(receipt)
        return receipt

    result = _execute(parsed, primitive)
    check_execution_deadline()
    return _assemble(request, parsed, result, proofs, expected_revision)


def _bounded(value, depth=0, budget=None):
    # Bound malformed persisted receipts before canonicalisation/replay.
    budget = [65536, 8192] if budget is None else budget
    budget[1] -= 1
    if depth > 8 or budget[1] < 0:
        raise ValueError("Receipt shape limit")
    if type(value) is str:
        if len(value) > 4096:
            raise ValueError("Receipt string limit")
        budget[0] -= len(value.encode("utf-8")) + 2
    elif type(value) is dict:
        for k, v in value.items():
            if type(k) is not str:
                raise ValueError("Receipt key type")
            _bounded(k, depth + 1, budget)
            _bounded(v, depth + 1, budget)
    elif type(value) is list:
        for v in value:
            _bounded(v, depth + 1, budget)
    elif value is None or type(value) is bool:
        budget[0] -= 5
    elif type(value) is int and value.bit_length() <= 64:
        budget[0] -= 24
    else:
        raise ValueError("Receipt value type")
    if budget[0] < 0:
        raise ValueError("Receipt size limit")


def verify(request, receipt, *, expected_revision, calculation_revision):
    _assert_revision(expected_revision, calculation_revision)
    try:
        _bounded(receipt)
        if (type(receipt) is not dict or type(receipt.get("arithmetic")) is not list
                or len(receipt["arithmetic"]) > 64 or len(arithmetic.canonical(receipt)) > 65536):
            return False
        parsed = _parse(request)
        supplied = receipt["arithmetic"]
        verified = []

        def primitive(op, left, right, validation):
            check_execution_deadline()
            index = len(verified)
            operation = {"operation": op, "left": left, "right": right}
            if index >= len(supplied) or not arithmetic.verify(operation, supplied[index],
                                                               expected_revision=calculation_revision):
                raise ValueError("Arithmetic proof mismatch")
            verified.append(supplied[index])
            return supplied[index]

        result = _execute(parsed, primitive)
        check_execution_deadline()
        return len(verified) == len(supplied) and arithmetic.canonical(receipt) == arithmetic.canonical(
            _assemble(request, parsed, result, verified, expected_revision))
    except (ValueError, TypeError, KeyError, RecursionError, UnicodeError):
        return False
