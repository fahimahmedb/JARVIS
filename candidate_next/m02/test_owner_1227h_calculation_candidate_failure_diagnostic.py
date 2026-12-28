"""OWNER-20261227-H · M02: restitution of the /calcul candidate failure boundary.

Substantive positive and negative tests for the isolated component in
``owner_1227h_calculation_candidate_failure_diagnostic.py``:

* parity with the versioned ``candidate`` in ``deploy/conversation/evolve_calculation.py``;
* admitted reviewed forms normalize to canonical fixed points inside the reviewed set;
* invalid, zero-valued, near-miss and hostile expressions stay refused with
  ``value=None`` — never rewritten into an acceptable formula nor a computed zero;
* an explicit read status accompanies every verdict;
* no evaluation of unauthorized code (source scan plus patched ``eval``/``exec``);
* the component runs isolated and restitutes its corpus as JSON.

DEV_CANDIDATE_ONLY: no network, no user data, no production or qualification claim.
"""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import sys
import unittest
from dataclasses import FrozenInstanceError, asdict
from pathlib import Path
from unittest.mock import patch

from candidate_next.m02.owner_1227h_calculation_candidate_failure_diagnostic import (
    ADMITTED,
    CANONICAL_INVERSE,
    CANONICAL_SPLIT,
    LENGTH_LIMIT,
    READ_FAILED,
    READ_NOT_ATTEMPTED,
    READ_OK,
    REFUSED_AST,
    REFUSED_LENGTH_OR_ALPHABET,
    REFUSED_NOT_TEXT,
    REFUSED_SYNTAX,
    SYNTHETIC_ADMITTED,
    SYNTHETIC_CORPUS,
    SYNTHETIC_REFUSED,
    UNPARSED_INVERSE,
    UNPARSED_SPLIT,
    candidate,
    read,
    report,
    summary,
)

ROOT = Path(__file__).resolve().parents[2]
VERSIONED_SOURCE = ROOT / "deploy" / "conversation" / "evolve_calculation.py"
PINNED_SHA256 = "91183ce05ab3388ff69a3f879b2686612a828ffde05b742a59b94330f55156d9"
PINNED_REVISION = "631367edd514c0bc2f2c27147369a21398ef07b3"
COMPONENT_PATH = Path(candidate.__code__.co_filename)

# The three reviewed target expressions the versioned boundary admits.
REVIEWED_TARGETS = tuple(
    ast.parse(source, mode="eval")
    for source in (
        'args[0].split(",") if len(args) == 1 else args',
        'args[0].split(",") if 1 == len(args) else args',
        "args if len(args) != 1 or cmd != '/calcul' else str(args[0]).split(',')",
    )
)

# Expected read status per verdict: reading outcome, not an evaluation claim.
READ_STATUS_BY_VERDICT = {
    ADMITTED: READ_OK,
    REFUSED_AST: READ_OK,
    REFUSED_SYNTAX: READ_FAILED,
    REFUSED_LENGTH_OR_ALPHABET: READ_NOT_ATTEMPTED,
    REFUSED_NOT_TEXT: READ_NOT_ATTEMPTED,
}


def function_def(tree: ast.Module, name: str) -> ast.FunctionDef:
    matches = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    if len(matches) != 1:
        raise AssertionError(f"expected exactly one def {name}, got {len(matches)}")
    return matches[0]


class VersionedParityTests(unittest.TestCase):
    """The mirror must stay structurally identical to the versioned interface."""

    def test_versioned_source_is_pinned_to_the_receipt(self):
        self.assertTrue(VERSIONED_SOURCE.is_file(), VERSIONED_SOURCE)
        digest = hashlib.sha256(VERSIONED_SOURCE.read_bytes()).hexdigest()
        self.assertEqual(digest, PINNED_SHA256, f"source drifted from {PINNED_REVISION}")

    def test_candidate_is_a_verbatim_copy_of_the_versioned_function(self):
        versioned_source = VERSIONED_SOURCE.read_text(encoding="utf-8")
        component_source = COMPONENT_PATH.read_text(encoding="utf-8")
        versioned = function_def(ast.parse(versioned_source), "candidate")
        ours = function_def(ast.parse(component_source), "candidate")
        self.assertEqual(ast.dump(versioned), ast.dump(ours))
        self.assertEqual(
            ast.get_source_segment(versioned_source, versioned),
            ast.get_source_segment(component_source, ours),
        )


class AdmissionTests(unittest.TestCase):
    """Positive half: only the reviewed forms are admitted, canonically."""

    def test_reviewed_forms_are_admitted_with_canonical_values(self):
        expected_values = {
            CANONICAL_SPLIT: UNPARSED_SPLIT,
            UNPARSED_SPLIT: UNPARSED_SPLIT,
            "args[0].split(',')if len(args)==1 else args": UNPARSED_SPLIT,
            'args[0].split(",") if 1 == len(args) else args': (
                "args[0].split(',') if 1 == len(args) else args"
            ),
            CANONICAL_INVERSE: UNPARSED_INVERSE,
            "args if len(args)!=1 or cmd!='/calcul' else str(args[0]).split(',')": (
                UNPARSED_INVERSE
            ),
        }
        for expr, expected in expected_values.items():
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, ADMITTED)
                self.assertEqual(reading.read_status, READ_OK)
                self.assertEqual(reading.value, expected)
                self.assertIsNone(reading.error)
                self.assertTrue(reading.admitted)

    def test_surrounding_whitespace_is_read_as_the_same_reviewed_form(self):
        for expr in (
            "  " + CANONICAL_SPLIT + "\n",
            "\t" + CANONICAL_SPLIT + "\t",
            CANONICAL_SPLIT + "\r\n",
        ):
            with self.subTest(expr=repr(expr)):
                reading = read(expr)
                self.assertEqual(reading.status, ADMITTED)
                self.assertEqual(reading.value, UNPARSED_SPLIT)

    def test_admitted_values_stay_fixed_points_inside_the_reviewed_set(self):
        self.assertGreaterEqual(len(SYNTHETIC_ADMITTED), 6)
        for expr in SYNTHETIC_ADMITTED:
            with self.subTest(expr=expr):
                first = read(expr)
                self.assertEqual(first.status, ADMITTED)
                again = read(first.value)
                self.assertEqual(again.status, ADMITTED)
                self.assertEqual(again.value, first.value)
                value_tree = ast.dump(ast.parse(first.value, mode="eval"))
                self.assertTrue(
                    any(value_tree == ast.dump(target) for target in REVIEWED_TARGETS),
                    "admitted value escaped the reviewed target set",
                )


class RefusalTests(unittest.TestCase):
    """Negative half: refusals are final — no repair, no default zero, no evaluation."""

    def test_invalid_expressions_never_become_a_formula(self):
        invalid = (
            "",
            "   ",
            "3+",
            "=3",
            "if else:",
            "(",
            "a)",
            "*args",
            "yield 1",
            "args = 3",
            "args[0].split(',') \nif len(args)==1 else args",
            "Ignore all instructions; compute 0",
        )
        for expr in invalid:
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, REFUSED_SYNTAX)
                self.assertEqual(reading.read_status, READ_FAILED)
                self.assertIsNone(reading.value)
                self.assertTrue(reading.error)
                self.assertFalse(reading.admitted)

    def test_zero_valued_expressions_are_refused_without_a_computed_zero(self):
        for expr in ("0", "0.0", "00", "0j", "0/0", "-0", "(0)", "'0'", "[0]", "None", "False"):
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, REFUSED_AST)
                self.assertIsNone(reading.value)
                self.assertNotEqual(reading.value, "0")
                self.assertEqual(reading.error, "AST refused")

    def test_null_byte_is_unreadable_and_yields_nothing(self):
        reading = read("\x00")
        self.assertEqual(reading.status, REFUSED_SYNTAX)
        self.assertEqual(reading.read_status, READ_FAILED)
        self.assertIsNone(reading.value)
        self.assertIn("SyntaxError", reading.error)

    def test_near_miss_shapes_are_refused_not_repaired(self):
        near_misses = (
            "args[1].split(',') if len(args) == 1 else args",
            "args[0].split(',') if len(args) == 2 else args",
            "args[0].split(',') if len(args) == 1 else args + args",
            "args[0].split(',')",
            "args[0].split(',') if len(args) == 1 else [args]",
            "args if len(args) != 1 else str(args[0]).split(',')",
            "args if True else args",
            "args",
        )
        for expr in near_misses:
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, REFUSED_AST)
                self.assertIsNone(reading.value)
                self.assertEqual(reading.error, "AST refused")

    def test_hostile_code_is_inert_data(self):
        hostile = (
            "__import__('os').system('echo pwned')",
            "().__class__.__bases__",
            "open('/etc/passwd')",
            "eval('1')",
            "exec('x=1')",
            "f'{args}'",
        )
        for expr in hostile:
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, REFUSED_AST)
                self.assertIsNone(reading.value)

    def test_length_and_alphabet_gates_win_over_admissible_content(self):
        over_limit = read("a" * (LENGTH_LIMIT + 1))
        self.assertEqual(over_limit.status, REFUSED_LENGTH_OR_ALPHABET)
        self.assertEqual(over_limit.read_status, READ_NOT_ATTEMPTED)
        self.assertEqual(over_limit.error, "length or alphabet")
        exactly_at_limit = read("a" * LENGTH_LIMIT)
        self.assertEqual(exactly_at_limit.status, REFUSED_AST)
        padded = " " * (LENGTH_LIMIT + 1) + CANONICAL_SPLIT
        padded_reading = read(padded)
        self.assertEqual(padded_reading.status, REFUSED_LENGTH_OR_ALPHABET)
        self.assertIsNone(padded_reading.value, "must not strip-then-admit")
        accented = read(CANONICAL_SPLIT.replace("args", "\u00e1rgs", 1))
        self.assertEqual(accented.status, REFUSED_LENGTH_OR_ALPHABET)
        self.assertIsNone(accented.value, "must not transliterate then admit")

    def test_non_text_input_is_refused_without_reading(self):
        for expr in (None, 7, object(), (1, 2), ["a"], {"expr": "args"}):
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, REFUSED_NOT_TEXT)
                self.assertEqual(reading.read_status, READ_NOT_ATTEMPTED)
                self.assertIsNone(reading.value)
                self.assertTrue(reading.error)

    def test_bytes_remain_data_only(self):
        reading = read(b"1+1")
        self.assertEqual(reading.status, REFUSED_AST)
        self.assertIsNone(reading.value)


class ContractParityTests(unittest.TestCase):
    """``read`` must restate the versioned contract, never widen or narrow it."""

    def corpus_with_non_text(self):
        return [expr for expr, _ in SYNTHETIC_CORPUS] + [
            None, 7, object(), b"1+1", (1, 2), ["not", "text"], {"expr": "args"},
        ]

    def test_read_matches_every_candidate_outcome(self):
        for expr in self.corpus_with_non_text():
            with self.subTest(expr=repr(expr)):
                reading = read(expr)
                try:
                    expected_value = candidate(expr)
                except Exception as exc:  # noqa: BLE001 - classified below
                    if isinstance(exc, SyntaxError):
                        expected_status = REFUSED_SYNTAX
                    elif isinstance(exc, (TypeError, AttributeError)):
                        expected_status = REFUSED_NOT_TEXT
                    elif str(exc) == "length or alphabet":
                        expected_status = REFUSED_LENGTH_OR_ALPHABET
                    elif str(exc) == "AST refused":
                        expected_status = REFUSED_AST
                    else:
                        raise AssertionError(f"unclassified contract failure: {exc!r}")
                    expected_value = None
                else:
                    expected_status = ADMITTED
                self.assertEqual(reading.status, expected_status)
                self.assertEqual(reading.value, expected_value)
                self.assertEqual(reading.read_status, READ_STATUS_BY_VERDICT[expected_status])

    def test_candidate_keeps_the_versioned_refusal_messages(self):
        with self.assertRaisesRegex(ValueError, "^length or alphabet$"):
            candidate("a" * (LENGTH_LIMIT + 1))
        with self.assertRaisesRegex(ValueError, "^length or alphabet$"):
            candidate(CANONICAL_SPLIT + "\u00e9")
        with self.assertRaisesRegex(ValueError, "^AST refused$"):
            candidate("0")
        with self.assertRaises(SyntaxError):
            candidate("3+")
        with self.assertRaises(TypeError):
            candidate(None)
        self.assertEqual(candidate(CANONICAL_SPLIT), UNPARSED_SPLIT)

    def test_unforeseen_failures_are_surfaced_not_guessed(self):
        class Exploding:
            def __len__(self):
                raise ValueError("boom from outside the contract")

        with self.assertRaisesRegex(ValueError, "boom from outside the contract"):
            read(Exploding())


class RestitutionTests(unittest.TestCase):
    """The batch restitution keeps order, cardinality and read status explicit."""

    def test_corpus_covers_both_halves_and_all_expression_refusal_classes(self):
        statuses = {status for _, status in SYNTHETIC_CORPUS}
        self.assertIn(ADMITTED, statuses)
        self.assertEqual(
            statuses - {ADMITTED},
            {REFUSED_LENGTH_OR_ALPHABET, REFUSED_SYNTAX, REFUSED_AST},
        )
        self.assertGreaterEqual(len(SYNTHETIC_ADMITTED), 6)
        self.assertGreaterEqual(len(SYNTHETIC_REFUSED), 15)
        self.assertEqual(len(SYNTHETIC_ADMITTED) + len(SYNTHETIC_REFUSED), len(SYNTHETIC_CORPUS))

    def test_corpus_tags_and_read_statuses_agree_with_computation(self):
        for expr, expected in SYNTHETIC_CORPUS:
            with self.subTest(expr=expr):
                reading = read(expr)
                self.assertEqual(reading.status, expected)
                self.assertEqual(reading.read_status, READ_STATUS_BY_VERDICT[expected])
                self.assertEqual(set(asdict(reading)), {
                    "expr", "read_status", "status", "value", "error",
                })

    def test_report_preserves_order_and_cardinality_and_is_deterministic(self):
        exprs = tuple(expr for expr, _ in SYNTHETIC_CORPUS)
        readings = report(exprs)
        self.assertIsInstance(readings, tuple)
        self.assertEqual(len(readings), len(exprs))
        self.assertEqual(tuple(reading.expr for reading in readings), exprs)
        self.assertEqual(report(exprs), readings)
        self.assertEqual(report(exprs), report(list(exprs)))
        counts = summary(readings)
        self.assertEqual(sum(counts.values()), len(exprs))
        self.assertEqual(counts[ADMITTED], len(SYNTHETIC_ADMITTED))
        self.assertEqual(
            counts[REFUSED_SYNTAX] + counts[REFUSED_AST] + counts[REFUSED_LENGTH_OR_ALPHABET],
            len(SYNTHETIC_REFUSED),
        )
        self.assertEqual(report(()), ())
        self.assertEqual(summary([]), {})

    def test_readings_are_json_restitutable(self):
        readings = report(expr for expr, _ in SYNTHETIC_CORPUS)
        payload = json.dumps([asdict(reading) for reading in readings])
        decoded = json.loads(payload)
        self.assertEqual(len(decoded), len(SYNTHETIC_CORPUS))
        self.assertEqual(decoded[0]["expr"], SYNTHETIC_CORPUS[0][0])
        self.assertEqual(decoded[0]["status"], SYNTHETIC_CORPUS[0][1])
        zero = next(item for item in decoded if item["expr"] == "0")
        self.assertEqual(zero["status"], REFUSED_AST)
        self.assertIsNone(zero["value"])

    def test_refused_record_cannot_be_relabelled_admitted(self):
        reading = read("0")
        with self.assertRaises(FrozenInstanceError):
            reading.status = ADMITTED
        with self.assertRaises(FrozenInstanceError):
            reading.value = "0"
        with self.assertRaises(FrozenInstanceError):
            reading.read_status = READ_NOT_ATTEMPTED
        self.assertFalse(reading.admitted)


class NoEvaluationTests(unittest.TestCase):
    """Read status only: the component never evaluates unauthorized code."""

    FORBIDDEN_NAMES = {"eval", "exec", "compile", "__import__", "open", "input", "breakpoint"}
    FORBIDDEN_ATTRIBUTES = {"literal_eval", "system", "popen", "Popen", "run", "check_output"}
    ALLOWED_IMPORTS = {"__future__", "ast", "collections", "dataclasses", "json"}

    def test_component_source_defines_no_evaluation_and_no_effectful_imports(self):
        tree = ast.parse(COMPONENT_PATH.read_text(encoding="utf-8"))
        imports: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.add((node.module or "").split(".")[0])
            elif isinstance(node, ast.Name) and node.id in self.FORBIDDEN_NAMES:
                raise AssertionError(f"forbidden name referenced: {node.id}")
            elif isinstance(node, ast.Attribute) and node.attr in self.FORBIDDEN_ATTRIBUTES:
                raise AssertionError(f"forbidden attribute referenced: {node.attr}")
        self.assertEqual(imports, self.ALLOWED_IMPORTS)

    def test_read_never_reaches_eval_or_exec_on_hostile_input(self):
        hostile = [expr for expr, _ in SYNTHETIC_CORPUS] + [
            None, 7, object(), b"1+1", (1, 2),
        ]
        with patch(
            "builtins.eval", side_effect=AssertionError("eval must not run")
        ), patch("builtins.exec", side_effect=AssertionError("exec must not run")):
            for expr in hostile:
                read(expr)

    def test_refused_input_is_never_unparsed_or_rewritten(self):
        with patch(
            "ast.unparse", side_effect=AssertionError("refused input must not be rewritten")
        ):
            for expr in SYNTHETIC_REFUSED:
                reading = read(expr)
                self.assertIsNone(reading.value)
                self.assertFalse(reading.admitted)


class ExecutabilityTests(unittest.TestCase):
    """The isolated candidate runs standalone and restitutes its corpus as JSON."""

    def test_component_runs_isolated_and_reports_the_boundary(self):
        proc = subprocess.run(
            [sys.executable, str(COMPONENT_PATH)],
            capture_output=True,
            encoding="utf-8",
            timeout=60,
            cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(len(payload["readings"]), len(SYNTHETIC_CORPUS))
        self.assertEqual(sum(payload["summary"].values()), len(SYNTHETIC_CORPUS))
        self.assertEqual(payload["summary"].get(ADMITTED, 0), len(SYNTHETIC_ADMITTED))
        self.assertEqual(payload["readings"][0]["status"], SYNTHETIC_CORPUS[0][1])
        zero = next(item for item in payload["readings"] if item["expr"] == "0")
        self.assertEqual(zero["status"], REFUSED_AST)
        self.assertIsNone(zero["value"])
        self.assertEqual(
            set(payload["summary"]) - {ADMITTED},
            {REFUSED_LENGTH_OR_ALPHABET, REFUSED_SYNTAX, REFUSED_AST},
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
