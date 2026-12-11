"""Bounded unit conversion and ideal DC power via existing decimal-l0/1.

No expression parser, dimensional framework, provider or persistence. The host
reads source only to check provenance. Hashes are integrity checks, not signatures.
"""

import hashlib
import json
from pathlib import Path

from app.services import calculation_receipts

CONTRACT = "engineering-l0/1"
# (dimension, exact decimal exponent relative to the named SI base unit).
_UNITS = {"mm": ("length", -3), "cm": ("length", -2), "m": ("length", 0),
          "km": ("length", 3), "mV": ("voltage", -3), "V": ("voltage", 0),
          "kV": ("voltage", 3), "mA": ("current", -3), "A": ("current", 0),
          "kA": ("current", 3), "mW": ("power", -3), "W": ("power", 0),
          "kW": ("power", 3)}
_POLICY = {"max_input_bytes": 1024, "arithmetic": "decimal-l0/1",
           "scale": 6, "rounding": "ROUND_HALF_EVEN", "steps": 1,
           "unit_table": "SI-decimal-prefixes/1", "design_certification": False}


class EngineeringFailure(ValueError):
    """Fixed errors; never echo input or unexpected exception details."""

    def __init__(self, code="INVALID_REQUEST"):
        self.code = code
        super().__init__({"INVALID_REQUEST": "Invalid engineering calculation input.",
                          "INCOMPATIBLE_UNITS": "Unsupported or incompatible units.",
                          "CONFIGURATION_ERROR": "Engineering implementation revision mismatch."}[code])


def _hash(value):
    return hashlib.sha256(calculation_receipts.canonical(value)).hexdigest()


def source_fingerprint(calculation_revision):
    source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return _hash({"contract": CONTRACT, "source_sha256": hashlib.sha256(source).hexdigest(),
                  "calculation_revision": calculation_revision})


def _assert_revision(revision, calculation_revision):
    if type(revision) is not str or revision != source_fingerprint(calculation_revision):
        raise EngineeringFailure("CONFIGURATION_ERROR")
    calculation_receipts.assert_revision(calculation_revision)


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise EngineeringFailure()
        obj[key] = value
    return obj


def _prepare(request):
    if (type(request) is not dict or set(request) != {"engineering_json"}
            or type(request["engineering_json"]) is not str):
        raise EngineeringFailure()
    raw = request["engineering_json"]
    if len(raw) > _POLICY["max_input_bytes"]:
        raise EngineeringFailure()
    try:
        if len(raw.encode("utf-8")) > _POLICY["max_input_bytes"]:
            raise EngineeringFailure()
        data = json.loads(raw, object_pairs_hook=_object)
    except (ValueError, UnicodeError, RecursionError):
        raise EngineeringFailure() from None
    if (type(data) is not dict or any(type(v) is not str or len(v) > 20 for v in data.values())):
        raise EngineeringFailure()
    mode = data.get("mode")
    if mode == "convert" and set(data) == {"mode", "value", "from_unit", "to_unit"}:
        source, target = _UNITS.get(data["from_unit"]), _UNITS.get(data["to_unit"])
        if source is None or target is None or source[0] != target[0]:
            raise EngineeringFailure("INCOMPATIBLE_UNITS")
        exponent = source[1] - target[1]
        factor = str(10**exponent) if exponent >= 0 else "0." + "0" * (-exponent - 1) + "1"
        operation = {"operation": "multiply", "left": data["value"], "right": factor}
        meaning = {"quantity": source[0], "unit": data["to_unit"],
                   "rule": "value * exact_prefix_factor", "factor": factor}
    elif mode == "dc_power" and set(data) == {"mode", "voltage", "current"}:
        operation = {"operation": "multiply", "left": data["voltage"], "right": data["current"]}
        meaning = {"quantity": "power", "unit": "W", "rule": "P=V*I (DC)",
                   "input_units": {"voltage": "V", "current": "A"}}
    else:
        raise EngineeringFailure()
    return data, operation, meaning


def _assemble(data, meaning, arithmetic, revision):
    core = {"contract": CONTRACT, "request": data, "policy": dict(_POLICY),
            "implementation_revision": revision,
            "input_sha256": _hash({"contract": CONTRACT, "request": data}),
            "quantity": {**meaning, "value": arithmetic["result"]},
            "inexact": arithmetic["inexact"], "rounded": arithmetic["rounded"],
            "arithmetic": arithmetic}
    return {**core, "receipt_sha256": _hash(core)}


def calculate(request, *, expected_revision, calculation_revision):
    _assert_revision(expected_revision, calculation_revision)
    data, operation, meaning = _prepare(request)
    arithmetic = calculation_receipts.calculate(operation, expected_revision=calculation_revision)
    return _assemble(data, meaning, arithmetic, expected_revision)


def verify(request, output, *, expected_revision, calculation_revision):
    """Replay arithmetic independently and reconstruct dimensional meaning/receipt.

    Rehashing a wrong result or relabelling its units never verifies it. Fresh
    host authority/deadlines remain the registry and Task13's responsibility.
    """
    _assert_revision(expected_revision, calculation_revision)
    try:
        if type(output) is not dict or len(calculation_receipts.canonical(output)) > 8192:
            return False
        data, operation, meaning = _prepare(request)
        arithmetic = output.get("arithmetic")
        if not calculation_receipts.verify(operation, arithmetic, expected_revision=calculation_revision):
            return False
        expected = _assemble(data, meaning, arithmetic, expected_revision)
        return calculation_receipts.canonical(output) == calculation_receipts.canonical(expected)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        return False
