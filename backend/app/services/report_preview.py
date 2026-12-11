"""Bounded local text previews; no export, retrieval, provider or Library writes.

Existing registry/Task13 records own persistence and authority. Source reads are
host provenance only. Supplied text is never certified as evidence or citations.
"""

import csv
import hashlib
import io
import json
import re
import unicodedata
from pathlib import Path

from app.services import calculation_receipts

CONTRACT = "report-preview/1"
_FIELDS = {"title", "narrative", "columns", "rows"}
_POLICY = {"max_input_bytes": 32768, "max_rows": 50, "max_columns": 8,
           "max_calculations": 8, "max_output_bytes_per_format": 65536,
           "csv_formula_policy": "apostrophe-prefix", "truncation": "reject"}


class PreviewFailure(ValueError):
    """Fixed safe errors; malformed source text is never echoed."""

    def __init__(self, code="INVALID_REQUEST"):
        self.code = code
        super().__init__({"INVALID_REQUEST": "Invalid report preview input.",
                          "INVALID_CALCULATION": "Calculation receipt is not verified.",
                          "CONFIGURATION_ERROR": "Report implementation revision mismatch.",
                          "OUTPUT_LIMIT": "Report preview output exceeds the limit."}[code])


def _hash(value):
    return hashlib.sha256(calculation_receipts.canonical(value)).hexdigest()


def source_fingerprint(calculation_revision):
    """Host-only LF-normalized source pin, also binding the decimal dependency."""
    source = Path(__file__).read_bytes().replace(b"\r\n", b"\n")
    return _hash({"contract": CONTRACT, "source_sha256": hashlib.sha256(source).hexdigest(),
                  "calculation_revision": calculation_revision})


def _assert_revision(revision, calculation_revision):
    if type(revision) is not str or revision != source_fingerprint(calculation_revision):
        raise PreviewFailure("CONFIGURATION_ERROR")


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PreviewFailure()
        result[key] = value
    return result


def _text(value, limit, *, nonempty=False):
    if type(value) is not str or len(value) > limit or (nonempty and not value.strip()):
        raise PreviewFailure()
    # Reject controls, bidi/zero-width formatting and invalid UTF-8 surrogates.
    if any(unicodedata.category(c).startswith("C") and c not in "\n\t" for c in value):
        raise PreviewFailure()
    return value


def _parse(request):
    if (type(request) is not dict or set(request) != {"report_json"}
            or type(request["report_json"]) is not str):
        raise PreviewFailure()
    raw = request["report_json"]
    if len(raw) > _POLICY["max_input_bytes"]:
        raise PreviewFailure()
    try:
        if len(raw.encode("utf-8")) > _POLICY["max_input_bytes"]:
            raise PreviewFailure()
        report = json.loads(raw, object_pairs_hook=_object)
    except (ValueError, RecursionError, UnicodeError):
        raise PreviewFailure() from None
    if type(report) is not dict or set(report) != _FIELDS:
        raise PreviewFailure()
    _text(report["title"], 120, nonempty=True)
    _text(report["narrative"], 2000)
    columns, rows = report["columns"], report["rows"]
    if type(columns) is not list or not 1 <= len(columns) <= _POLICY["max_columns"]:
        raise PreviewFailure()
    for column in columns:
        _text(column, 80, nonempty=True)
    if len(set(columns)) != len(columns) or type(rows) is not list or len(rows) > _POLICY["max_rows"]:
        raise PreviewFailure()
    if any(type(row) is not list or len(row) != len(columns) for row in rows):
        raise PreviewFailure()
    return report


def _markdown(text):
    # GFM may link escaped email/www text after decoding. Code spans prevent
    # that second pass. Keep table separators outside spans as inert entities.
    chunks = []
    for part in re.split(r"([|\n\t])", text):
        if part in {"|", "\n", "\t"}:
            chunks.append({"|": "&#124;", "\n": "&#10;", "\t": "&#9;"}[part])
        elif part:
            delimiter = "`" * (max((len(run) for run in re.findall(r"`+", part)), default=0) + 1)
            # Code spans strip one edge space only when both ends are spaced
            # and content is not all spaces. Preserve those original spaces.
            pad = " " if (part.startswith("`") or part.endswith("`")
                          or (part.startswith(" ") and part.endswith(" ") and part.strip(" "))) else ""
            chunks.append(delimiter + pad + part + pad + delimiter)
    return "".join(chunks)


def _csv_text(text):
    # Cover dangerous prefixes after Unicode whitespace, and leading tab/newline.
    if text.startswith(("\t", "\n")) or text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _render(request, revision, calculation_revision):
    report = _parse(request)
    resolved, provenance, escaped = [], [], []
    for r, row in enumerate(report["rows"]):
        result = []
        for c, cell in enumerate(row):
            if type(cell) is str:
                result.append(_text(cell, 256))
            else:
                if (type(cell) is not dict or set(cell) != {"calculation"}
                        or len(provenance) >= _POLICY["max_calculations"]):
                    raise PreviewFailure()
                receipt = cell["calculation"]
                if (type(receipt) is not dict or not calculation_receipts.verify(
                        receipt.get("request"), receipt, expected_revision=calculation_revision)):
                    raise PreviewFailure("INVALID_CALCULATION")
                result.append(receipt["result"])
                provenance.append({"row": r, "column": c, "input_sha256": receipt["input_sha256"],
                                   "receipt_sha256": receipt["receipt_sha256"],
                                   "implementation_revision": calculation_revision})
        resolved.append(result)
    markdown = "# " + _markdown(report["title"]) + "\n\n"
    markdown += "Supplied text is unverified; calculation cells are listed below. No citations verified.\n\n"
    if report["narrative"]:
        markdown += _markdown(report["narrative"]) + "\n\n"
    markdown += "| " + " | ".join(_markdown(v) for v in report["columns"]) + " |\n"
    markdown += "| " + " | ".join(["---"] * len(report["columns"])) + " |\n"
    markdown += "".join("| " + " | ".join(_markdown(v) for v in row) + " |\n" for row in resolved)
    if provenance:
        markdown += "\nVerified decimal cells (zero-based data row/column):\n"
        markdown += "".join(f"- {p['row']}/{p['column']}: {p['receipt_sha256']}\n" for p in provenance)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n", quoting=csv.QUOTE_ALL)
    verified_cells = {(p["row"], p["column"]) for p in provenance}
    for r, row in enumerate([report["columns"], *resolved], start=-1):
        values = []
        for c, value in enumerate(row):
            # Verified decimal results are numeric, including negative values.
            safe = value if (r, c) in verified_cells else _csv_text(value)
            if safe != value:
                escaped.append({"row": r, "column": c})
            values.append(safe)
        writer.writerow(values)
    csv_text = stream.getvalue()
    if any(len(text.encode("utf-8")) > _POLICY["max_output_bytes_per_format"]
           for text in (markdown, csv_text)):
        raise PreviewFailure("OUTPUT_LIMIT")
    core = {"contract": CONTRACT, "input_sha256": _hash({"contract": CONTRACT, "request": request}),
            "implementation_revision": revision, "policy": dict(_POLICY),
            "markdown": markdown, "csv": csv_text,
            "provenance": {"text": "supplied_unverified", "citations": "unsupported",
                           "calculations": provenance, "csv_escaped_cells": escaped},
            "markdown_sha256": hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
            "csv_sha256": hashlib.sha256(csv_text.encode("utf-8")).hexdigest()}
    return {**core, "receipt_sha256": _hash(core)}


def preview(request, *, expected_revision, calculation_revision):
    _assert_revision(expected_revision, calculation_revision)
    return _render(request, expected_revision, calculation_revision)


def verify(request, output, *, expected_revision, calculation_revision):
    """Re-render bounded input, reverify numeric evidence and compare exact receipt."""
    _assert_revision(expected_revision, calculation_revision)
    try:
        if type(output) is not dict:
            return False
        expected = _render(request, expected_revision, calculation_revision)
        return calculation_receipts.canonical(output) == calculation_receipts.canonical(expected)
    except (ValueError, TypeError, ArithmeticError, RecursionError):
        return False
