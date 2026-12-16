"""Source-bound tests for the M02 explicit-context diagnostic acceptance oracle."""
from __future__ import annotations

import ast
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
CANDIDATE = (
    REPO_ROOT
    / "evidence"
    / "oracle"
    / "reuse"
    / "m02-dedicated-model-20261213"
    / "explicit-context-denial-dev.py"
)
EXPECTED = [("POST", "http", "127.0.0.1", 8081, "/v1/chat/completions")]


def _candidate_predicates():
    outer = ast.parse(CANDIDATE.read_text(encoding="utf-8"))
    dev_value = None
    for node in outer.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "DEV_SCRIPT"
            for target in node.targets
        ):
            dev_value = ast.literal_eval(node.value)
            break
    if not isinstance(dev_value, str):
        raise AssertionError("DEV_SCRIPT_NOT_FOUND")

    inner = ast.parse(dev_value)
    calls = [
        node
        for node in ast.walk(inner)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "need"
        and len(node.args) >= 2
        and isinstance(node.args[1], ast.Constant)
    ]
    sequence = next(
        node for node in calls
        if node.args[1].value == "DIAG_UNEXPECTED_HTTP_SEQUENCE"
    )
    side_effects = next(
        node for node in calls
        if node.args[1].value == "DIAG_SCOPE"
    )
    return sequence, side_effects


def _need(condition, label):
    if not condition:
        raise AssertionError(label)


class ExactHttpSequenceOracleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.predicates = _candidate_predicates()

    def evaluate(self, attempts, calls=None, callbacks=None):
        namespace = {
            "attempts": attempts,
            "calls": [] if calls is None else calls,
            "callbacks": [] if callbacks is None else callbacks,
            "need": _need,
        }
        for node in self.predicates:
            expression = ast.fix_missing_locations(ast.Expression(body=node))
            eval(compile(expression, "<candidate-DEV_SCRIPT>", "eval"), namespace)

    def test_exact_single_post_positive(self):
        self.evaluate(EXPECTED.copy())

    def test_old_four_gets_then_post_is_rejected(self):
        old = [
            ("GET", "http", "127.0.0.1", 8081, "/api/v1/models"),
            ("GET", "http", "127.0.0.1", 8081, "/api/tags"),
            ("GET", "http", "127.0.0.1", 8081, "/v1/props"),
            ("GET", "http", "127.0.0.1", 8081, "/version"),
            EXPECTED[0],
        ]
        with self.assertRaisesRegex(AssertionError, "DIAG_UNEXPECTED_HTTP_SEQUENCE"):
            self.evaluate(old)

    def test_no_attempt_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([])

    def test_get_only_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([("GET", "http", "127.0.0.1", 8081, "/api/tags")])

    def test_duplicate_post_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate(EXPECTED * 2)

    def test_wrong_scheme_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([("POST", "https", "127.0.0.1", 8081, "/v1/chat/completions")])

    def test_wrong_host_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([("POST", "http", "localhost", 8081, "/v1/chat/completions")])

    def test_wrong_port_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([("POST", "http", "127.0.0.1", 80, "/v1/chat/completions")])

    def test_wrong_path_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([("POST", "http", "127.0.0.1", 8081, "/v1/props")])

    def test_non_post_is_rejected(self):
        with self.assertRaises(AssertionError):
            self.evaluate([("PUT", "http", "127.0.0.1", 8081, "/v1/chat/completions")])

    def test_handler_side_effect_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, "DIAG_SCOPE"):
            self.evaluate(EXPECTED.copy(), calls=[("LOT-A", "TESTS_PASS")])

    def test_callback_side_effect_is_rejected(self):
        with self.assertRaisesRegex(AssertionError, "DIAG_SCOPE"):
            self.evaluate(EXPECTED.copy(), callbacks=[("call-id", "lookup_receipt")])


if __name__ == "__main__":
    unittest.main(verbosity=2)
