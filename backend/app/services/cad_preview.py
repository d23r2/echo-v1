"""Bounded rectangular sketch candidate; never launches CAD or writes a file.

Exact geometry uses supplied millimetres; numeric receipts reuse decimal-l0/1.
DXF structure is deterministic, native importer compatibility requires acceptance.
"""

import hashlib
import json
import re
from pathlib import Path

from app.providers.base import check_execution_deadline
from app.services import calculation_receipts

CONTRACT = "rectangle-cad-preview/1"
_DIMENSION = re.compile(r"(0|[1-9][0-9]{0,5})(\.[0-9]{1,6})?")
_POLICY = {"max_input_bytes": 1024, "max_output_bytes": 8192,
           "unit": "mm", "plane": "XY", "origin": "lower_left",
           "shape": "axis_aligned_rectangle", "dxf_version": "AC1015",
           "native_import_verified": False, "design_certification": False,
           "input_evidence": "supplied_unverified", "export": False}


class CadFailure(ValueError):
    """Safe fixed errors, no source input or exception detail."""

    def __init__(self, code="INVALID_REQUEST"):
        self.code = code
        super().__init__({"INVALID_REQUEST": "Invalid rectangle preview input.",
                          "CONFIGURATION_ERROR": "CAD preview implementation revision mismatch.",
                          "OUTPUT_LIMIT": "CAD preview output exceeds the limit."}[code])


def _hash(value):
    return hashlib.sha256(calculation_receipts.canonical(value)).hexdigest()


def source_fingerprint(calculation_revision):
    source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return _hash({"contract": CONTRACT, "source_sha256": hashlib.sha256(source).hexdigest(),
                  "calculation_revision": calculation_revision})


def _assert_revision(revision, calculation_revision):
    if type(revision) is not str or revision != source_fingerprint(calculation_revision):
        raise CadFailure("CONFIGURATION_ERROR")
    calculation_receipts.assert_revision(calculation_revision)


def _object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise CadFailure()
        obj[key] = value
    return obj


def _parse(request):
    if (type(request) is not dict or set(request) != {"cad_json"}
            or type(request["cad_json"]) is not str):
        raise CadFailure()
    raw = request["cad_json"]
    if len(raw) > _POLICY["max_input_bytes"]:
        raise CadFailure()
    try:
        if len(raw.encode("utf-8")) > _POLICY["max_input_bytes"]:
            raise CadFailure()
        data = json.loads(raw, object_pairs_hook=_object)
    except (ValueError, UnicodeError, RecursionError):
        raise CadFailure() from None
    if type(data) is not dict or set(data) != {"width_mm", "height_mm"}:
        raise CadFailure()
    for value in data.values():
        if (type(value) is not str or len(value) > 13 or _DIMENSION.fullmatch(value) is None
                or not any(c in "123456789" for c in value)):
            raise CadFailure()
    return data


def _operation(data, index, receipts):
    if index == 0:
        return {"operation": "multiply", "left": data["width_mm"], "right": data["height_mm"]}
    if index == 1:
        return {"operation": "add", "left": data["width_mm"], "right": data["height_mm"]}
    return {"operation": "multiply", "left": receipts[1]["result"], "right": "2"}


def _fixed(value):
    # Validated nonnegative literal; exact lexical formatting, no arithmetic/context.
    whole, _, fraction = value.partition(".")
    return whole + "." + fraction.ljust(6, "0")


def _geometry(data):
    zero, width, height = "0.000000", _fixed(data["width_mm"]), _fixed(data["height_mm"])
    return [[zero, zero], [width, zero], [width, height], [zero, height]]


def _dxf(vertices):
    # Minimal fixed ASCII DXF R2000 candidate: one closed LWPOLYLINE, no text,
    # paths, blocks, scripts, application commands, XDATA or external references.
    lines = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1015",
             "9", "$INSUNITS", "70", "4", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES",
             "0", "LWPOLYLINE", "100", "AcDbEntity", "8", "0", "100", "AcDbPolyline",
             "90", "4", "70", "1"]
    for x, y in vertices:
        lines.extend(["10", x, "20", y])
    return "\n".join([*lines, "0", "ENDSEC", "0", "EOF", ""])


def _assemble(data, receipts, revision):
    vertices = _geometry(data)
    text = _dxf(vertices)
    core = {"contract": CONTRACT, "request": data, "policy": dict(_POLICY),
            "implementation_revision": revision,
            "input_sha256": _hash({"contract": CONTRACT, "request": data}),
            "geometry": {"vertices_mm": vertices, "closed": True},
            "quantities": {"area": {"value": receipts[0]["result"], "unit": "mm2",
                                    "inexact": receipts[0]["inexact"], "rounded": receipts[0]["rounded"]},
                           "perimeter": {"value": receipts[2]["result"], "unit": "mm",
                                         "inexact": receipts[2]["inexact"], "rounded": receipts[2]["rounded"]}},
            "arithmetic": receipts, "dxf": text,
            "dxf_sha256": hashlib.sha256(text.encode("ascii")).hexdigest()}
    output = {**core, "receipt_sha256": _hash(core)}
    if len(calculation_receipts.canonical(output)) > _POLICY["max_output_bytes"]:
        raise CadFailure("OUTPUT_LIMIT")
    return output


def preview(request, *, expected_revision, calculation_revision):
    _assert_revision(expected_revision, calculation_revision)
    data, receipts = _parse(request), []
    for index in range(3):
        check_execution_deadline()
        receipts.append(calculation_receipts.calculate(_operation(data, index, receipts),
                        expected_revision=calculation_revision))
    return _assemble(data, receipts, expected_revision)


def verify(request, output, *, expected_revision, calculation_revision):
    _assert_revision(expected_revision, calculation_revision)
    try:
        if type(output) is not dict or len(calculation_receipts.canonical(output)) > 8192:
            return False
        data = _parse(request)
        receipts = output.get("arithmetic")
        if type(receipts) is not list or len(receipts) != 3:
            return False
        for index, receipt in enumerate(receipts):
            check_execution_deadline()
            if not calculation_receipts.verify(_operation(data, index, receipts), receipt,
                                               expected_revision=calculation_revision):
                return False
        expected = _assemble(data, receipts, expected_revision)
        return calculation_receipts.canonical(output) == calculation_receipts.canonical(expected)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        return False
