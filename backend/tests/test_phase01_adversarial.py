"""Repaired owner-pasted Grok suite: injection survives setup; exact oracle is exercised.

No submitted test result is reused as a local pass. Effects are denied with test
stubs on reviewed pure calls, not claimed to be an OS sandbox.
"""

import copy
import decimal
import hashlib
import json
import os
import random
import socket
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from app.services import deterministic_calculation as candidate

REVISION = "0" * 64
GOLDEN = [
    ("add", "0.1", "0.2", "0.300000", False, False),
    ("subtract", "1", "2", "-1.000000", False, False),
    ("multiply", "12.5", "4", "50.000000", False, False),
    ("divide", "1", "8", "0.125000", False, False),
    ("divide", "1", "3", "0.333333", True, True),
    ("divide", "2.469133", "2", "1.234566", True, True),
    ("divide", "2.469131", "2", "1.234566", True, True),
    ("divide", "-2.469133", "2", "-1.234566", True, True),
    ("add", "-0", "0", "0.000000", False, False),
    ("multiply", "0.000001", "0.000001", "0.000000", True, True),
    ("multiply", "999999999999.999999", "999999999999.999999",
     "999999999999999998000000.000000", True, True),
    ("divide", "999999999999.999999", "0.000001", "999999999999999999.000000", False, False),
]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()


def independent_oracle(operation, left, right):
    """Exact rational multiply/divide; round magnitude once using integer half-even."""
    a, b = Fraction(left), Fraction(right)
    if operation == "add":
        value = a + b
    elif operation == "subtract":
        value = a - b
    elif operation == "multiply":
        value = a * b  # no flooring/scaled-integer information loss
    elif operation == "divide":
        value = a / b
    else:
        raise ValueError("Unknown oracle operation")
    scaled = abs(value) * 1_000_000
    n, rem = divmod(scaled.numerator, scaled.denominator)
    n += 2 * rem > scaled.denominator or (2 * rem == scaled.denominator and n % 2 == 1)
    whole, part = divmod(n, 1_000_000)
    text = ("-" if value < 0 and n else "") + f"{whole}.{part:06d}"
    return text, value != Fraction(text)


def snapshot(context):
    return (context.prec, context.rounding, context.Emin, context.Emax, context.capitals,
            context.clamp, dict(context.flags), dict(context.traps))


def run_suite(calculate, failure_type, *, test_names=None):
    """Explicit closure injection; setUp never overwrites the supplied adapter."""
    class Adversarial(unittest.TestCase):
        def setUp(self):
            self.calculate, self.Failure = calculate, failure_type

        def call(self, op, left, right, revision=REVISION):
            return self.calculate({"operation": op, "left": left, "right": right},
                                  implementation_revision=revision)

        def test_golden(self):
            for op, left, right, result, inexact, rounded in GOLDEN:
                with self.subTest(op=op, left=left, right=right):
                    receipt = self.call(op, left, right)
                    self.assertEqual((receipt["result"], receipt["inexact"], receipt["rounded"]),
                                     (result, inexact, rounded))
                    # The repaired oracle is USED for every golden input.
                    self.assertEqual(independent_oracle(op, left, right), (result, inexact))
                    self.assertIs(type(receipt["inexact"]), bool)
                    self.assertIs(type(receipt["rounded"]), bool)
                    core = {k: v for k, v in receipt.items() if k != "receipt_sha256"}
                    self.assertEqual(receipt["receipt_sha256"], hashlib.sha256(canonical(core)).hexdigest())

        def test_reference_receipt(self):
            receipt = self.call("add", "0.1", "0.2")
            self.assertEqual(receipt["input_sha256"],
                             "0c7eefdacd8cd1fe4f6850a22b1f5b7952c462f43f21d72d13d855ba554ca97e")
            self.assertEqual(receipt["receipt_sha256"],
                             "bbba7ce2fff246ed58c660c4de78463ded5c1e17eb5f8e04eee97a8a534703b5")

        def test_oracle_generated_cases(self):
            rng = random.Random(1501)
            values = ["0", "-0", "0.000001", "-0.000001", "2.469133", "-0.333333"]
            for _ in range(120):
                n = rng.randrange(-(10**18 - 1), 10**18)
                values.append(("-" if n < 0 else "") + f"{abs(n) // 1_000_000}.{abs(n) % 1_000_000:06d}")
            for i, left in enumerate(values):
                right = values[(i * 17 + 5) % len(values)]
                for op in ("add", "subtract", "multiply", "divide"):
                    if op == "divide" and Fraction(right) == 0:
                        continue
                    expected = independent_oracle(op, left, right)
                    receipt = self.call(op, left, right)
                    self.assertEqual((receipt["result"], receipt["inexact"]), expected, (op, left, right))

        def test_ambient_and_concurrent_isolation(self):
            def worker(i):
                with decimal.localcontext() as ctx:
                    ctx.prec = 1 + i % 7
                    ctx.rounding = (decimal.ROUND_UP, decimal.ROUND_DOWN, decimal.ROUND_FLOOR)[i % 3]
                    ctx.Emin, ctx.Emax, ctx.clamp, ctx.capitals = -3, 3, i % 2, i % 2
                    for signal in ctx.flags:
                        ctx.flags[signal] = bool(i % 2)
                        ctx.traps[signal] = True
                    before = snapshot(ctx)
                    row = GOLDEN[i % len(GOLDEN)]
                    receipt = self.call(*row[:3])
                    self.assertEqual(snapshot(ctx), before)
                    self.assertEqual((receipt["result"], receipt["inexact"], receipt["rounded"]), row[3:])
                    return receipt
            before = snapshot(decimal.getcontext())
            with ThreadPoolExecutor(max_workers=8) as pool:
                outputs = list(pool.map(worker, range(128)))
            self.assertEqual(len(outputs), 128)
            self.assertEqual(snapshot(decimal.getcontext()), before)
            for i, receipt in enumerate(outputs):
                self.assertEqual(receipt, self.call(*GOLDEN[i % len(GOLDEN)][:3]))

        def test_invalid_and_precedence(self):
            valid = {"operation": "add", "left": "1", "right": "2"}
            vectors = [("DIVISION_BY_ZERO", {"operation": "divide", "left": "0", "right": z}, REVISION)
                       for z in ("0", "-0", "0.000000", "-0.000000")]
            bad = ["", "1e2", "NaN", "Infinity", "+1", "01", ".5", "1.", " 1", "1 ",
                   "1\n", "\u0661", "0.0000001", "1000000000000", "1" * 10000,
                   "__import__('os').system('synthetic-marker')"]
            for value in bad:
                for side in ("left", "right"):
                    vectors.append(("INVALID_OPERAND", {**valid, side: value}, REVISION))
            for value in (1, True, None, [], {}):
                vectors.append(("INVALID_REQUEST", {**valid, "left": value}, REVISION))
            vectors += [("INVALID_REQUEST", {**valid, "precision": "9"}, REVISION),
                        ("INVALID_REQUEST", {**valid, "operation": "pow", "left": 1}, REVISION),
                        ("UNSUPPORTED_OPERATION", {**valid, "operation": "pow", "left": "bad"}, REVISION),
                        ("INVALID_OPERAND", {"operation": "divide", "left": "bad", "right": "0"}, REVISION),
                        ("CONFIGURATION_ERROR", {"bad": 1}, "X" * 64)]
            for code, request, revision in vectors:
                with self.assertRaises(self.Failure) as cm:
                    self.calculate(request, implementation_revision=revision)
                self.assertEqual(cm.exception.code, code)
                self.assertNotIn("synthetic-marker", str(cm.exception))

        def test_lexical_shape_and_immutability(self):
            request = {"right": "0", "left": "1.0", "operation": "add"}
            before = copy.deepcopy(request)
            a = self.calculate(request, implementation_revision=REVISION)
            self.assertEqual(request, before)
            b = self.call("add", "1.00", "0")
            self.assertEqual(a["result"], b["result"])
            self.assertNotEqual(a["input_sha256"], b["input_sha256"])
            self.assertEqual(a, self.call("add", "1.0", "0"))
            self.assertEqual(set(a), {"contract", "request", "policy", "result", "inexact", "rounded",
                                      "implementation_revision", "input_sha256", "receipt_sha256"})
            self.assertEqual(self.call("multiply", "0.100000", "0.100000")["rounded"], True)

        def test_effect_denial(self):
            attempts = []
            def deny(*args, **kwargs):
                attempts.append(True)
                raise AssertionError("Forbidden effect attempted")
            targets = [(socket.socket, "connect"), (socket.socket, "connect_ex"),
                       (socket, "create_connection"), (socket, "getaddrinfo"),
                       (subprocess, "Popen"), (subprocess, "run"), (os, "system"),
                       (os, "popen"), (os, "open"), (os, "write"),
                       (Path, "write_text"), (Path, "write_bytes"), (Path, "unlink")]
            import builtins
            with ExitStack() as stack:
                for obj, name in targets:
                    stack.enter_context(patch.object(obj, name, deny))
                for name in ("open", "eval", "exec", "__import__"):
                    stack.enter_context(patch.object(builtins, name, deny))
                for row in GOLDEN:
                    self.assertEqual(self.call(*row[:3])["result"], row[3])
            self.assertEqual(attempts, [])

    suite = (unittest.defaultTestLoader.loadTestsFromTestCase(Adversarial) if test_names is None
             else unittest.TestSuite(Adversarial(name) for name in test_names))
    result = unittest.TestResult()
    suite.run(result)
    return result


def test_repaired_grok_suite():
    result = run_suite(candidate.calculate, candidate.CalculationFailure)
    assert result.testsRun == 7
    assert not result.errors, result.errors
    assert not result.failures, result.failures


def test_adapter_injection_is_not_overwritten():
    calls = []
    def adapter(request, *, implementation_revision):
        calls.append(request)
        return candidate.calculate(request, implementation_revision=implementation_revision)
    result = run_suite(adapter, candidate.CalculationFailure, test_names=["test_reference_receipt"])
    assert calls
    assert not result.errors, result.errors
    assert not result.failures, result.failures


def test_oracle_multiplication_does_not_truncate_or_floor_negative_ties():
    assert independent_oracle("multiply", "0.000001", "0.500001") == ("0.000001", True)
    assert independent_oracle("multiply", "-0.000001", "0.500000") == ("0.000000", True)


def test_broken_oracle_is_actually_detected(monkeypatch):
    monkeypatch.setitem(run_suite.__globals__, "independent_oracle", lambda *args: ("999.000000", False))
    result = run_suite(candidate.calculate, candidate.CalculationFailure,
                       test_names=["test_oracle_generated_cases"])
    assert result.failures and not result.errors
