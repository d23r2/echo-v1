"""Finite DC scenario reports composed from existing verified numeric/preview tools.

No new simulator, expression language, store or export. Inputs are assumptions,
not observations; replay certifies arithmetic and report consistency only.
"""

import hashlib
import json
from pathlib import Path

from app.providers.base import check_execution_deadline
from app.services import calculation_receipts, engineering_calculation, report_preview

CONTRACT = "dc-sweep-report/1"
_POLICY = {"max_input_bytes": 2048, "max_scenarios": 8, "max_output_bytes": 32768,
           "model": "ideal_dc_P=V*I", "input_evidence": "supplied_unverified",
           "design_certification": False, "citations": "unsupported", "export": False}


class ScenarioFailure(ValueError):
    """Fixed errors, without user input or underlying exception text."""

    def __init__(self, code="INVALID_REQUEST"):
        self.code = code
        super().__init__({"INVALID_REQUEST": "Invalid DC scenario report input.",
                          "CONFIGURATION_ERROR": "Scenario implementation revision mismatch.",
                          "OUTPUT_LIMIT": "Scenario report output exceeds the limit."}[code])


def _hash(value):
    return hashlib.sha256(calculation_receipts.canonical(value)).hexdigest()


def source_fingerprint(calculation_revision, engineering_revision, report_revision):
    source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return _hash({"contract": CONTRACT, "source_sha256": hashlib.sha256(source).hexdigest(),
                  "dependencies": _dependencies(calculation_revision, engineering_revision, report_revision)})


def _dependencies(calculation_revision, engineering_revision, report_revision):
    return {"decimal-l0/1": calculation_revision, "engineering-l0/1": engineering_revision,
            "report-preview/1": report_revision}


def _assert_revision(revision, calculation_revision, engineering_revision, report_revision):
    if (type(revision) is not str
            or revision != source_fingerprint(calculation_revision, engineering_revision, report_revision)
            or engineering_revision != engineering_calculation.source_fingerprint(calculation_revision)
            or report_revision != report_preview.source_fingerprint(calculation_revision)):
        raise ScenarioFailure("CONFIGURATION_ERROR")
    calculation_receipts.assert_revision(calculation_revision)


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ScenarioFailure()
        result[key] = value
    return result


def _parse(request):
    if (type(request) is not dict or set(request) != {"scenario_json"}
            or type(request["scenario_json"]) is not str):
        raise ScenarioFailure()
    raw = request["scenario_json"]
    if len(raw) > _POLICY["max_input_bytes"]:
        raise ScenarioFailure()
    try:
        if len(raw.encode("utf-8")) > _POLICY["max_input_bytes"]:
            raise ScenarioFailure()
        data = json.loads(raw, object_pairs_hook=_object)
    except (ValueError, UnicodeError, RecursionError):
        raise ScenarioFailure() from None
    if (type(data) is not dict or set(data) != {"title", "voltage", "currents"}
            or type(data["title"]) is not str or not 1 <= len(data["title"]) <= 80
            or type(data["voltage"]) is not str or len(data["voltage"]) > 20
            or type(data["currents"]) is not list or not 1 <= len(data["currents"]) <= 8
            or any(type(v) is not str or len(v) > 20 for v in data["currents"])):
        raise ScenarioFailure()
    return data


def _engineering_request(data, current):
    return {"engineering_json": json.dumps({"mode": "dc_power", "voltage": data["voltage"],
                                           "current": current}, sort_keys=True, separators=(",", ":"))}


def _report_request(data, scenarios):
    report = {"title": data["title"],
              "narrative": "Ideal DC P=V*I at " + data["voltage"] + " V. Supplied currents are assumptions; "
                           "no measurement, physical validation, uncertainty estimate or design certification.",
              "columns": ["Scenario", "Current (A)", "Power (W)", "Inexact", "Rounded"],
              "rows": [[str(i + 1), current, {"calculation": scenario["arithmetic"]},
                        str(scenario["inexact"]).lower(), str(scenario["rounded"]).lower()]
                       for i, (current, scenario) in enumerate(zip(data["currents"], scenarios, strict=True))]}
    return {"report_json": json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True)}


def _assemble(data, scenarios, report, revision, dependencies):
    core = {"contract": CONTRACT, "request": data, "policy": dict(_POLICY),
            "input_sha256": _hash({"contract": CONTRACT, "request": data}),
            "implementation_revision": revision, "dependencies": dependencies,
            "scenarios": scenarios, "report": report}
    output = {**core, "receipt_sha256": _hash(core)}
    if len(calculation_receipts.canonical(output)) > _POLICY["max_output_bytes"]:
        raise ScenarioFailure("OUTPUT_LIMIT")
    return output


def render(request, *, expected_revision, calculation_revision, engineering_revision, report_revision):
    _assert_revision(expected_revision, calculation_revision, engineering_revision, report_revision)
    data = _parse(request)
    scenarios = []
    for current in data["currents"]:
        check_execution_deadline()
        scenarios.append(engineering_calculation.calculate(_engineering_request(data, current),
                         expected_revision=engineering_revision, calculation_revision=calculation_revision))
    check_execution_deadline()
    report = report_preview.preview(_report_request(data, scenarios), expected_revision=report_revision,
                                    calculation_revision=calculation_revision)
    return _assemble(data, scenarios, report, expected_revision,
                     _dependencies(calculation_revision, engineering_revision, report_revision))


def verify(request, output, *, expected_revision, calculation_revision, engineering_revision, report_revision):
    """Replay every ordered scenario, then reconstruct its exact safe report."""
    _assert_revision(expected_revision, calculation_revision, engineering_revision, report_revision)
    try:
        if type(output) is not dict or len(calculation_receipts.canonical(output)) > _POLICY["max_output_bytes"]:
            return False
        data = _parse(request)
        scenarios = output.get("scenarios")
        if type(scenarios) is not list or len(scenarios) != len(data["currents"]):
            return False
        for current, scenario in zip(data["currents"], scenarios, strict=True):
            check_execution_deadline()
            if not engineering_calculation.verify(_engineering_request(data, current), scenario,
                    expected_revision=engineering_revision, calculation_revision=calculation_revision):
                return False
        check_execution_deadline()
        report = output.get("report")
        if not report_preview.verify(_report_request(data, scenarios), report,
                expected_revision=report_revision, calculation_revision=calculation_revision):
            return False
        expected = _assemble(data, scenarios, report, expected_revision,
                             _dependencies(calculation_revision, engineering_revision, report_revision))
        return calculation_receipts.canonical(output) == calculation_receipts.canonical(expected)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        return False
