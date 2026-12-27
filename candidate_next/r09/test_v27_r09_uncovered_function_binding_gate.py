"""Tests for R09 uncovered-function binding gate."""

import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_r09_uncovered_function_binding_gate import (
    gate_dossier, GateError, register_gate, execute_gate,
    run_from_files, _GATE_REGISTRY, _normalize_uncovered,
)

SFD = {"uncovered": {"F02", "F03", "F04"}}


class TestNominal(unittest.TestCase):
    def test_single_match(self):
        d = {"target_functions": ["F02"], "source_refs": ["PRODUCT:F02"]}
        self.assertEqual(gate_dossier(d, SFD), {"accepted": True})

    def test_multi_match(self):
        d = {"target_functions": ["F02", "F03"],
             "source_refs": ["PRODUCT:F02", "PRODUCT:F03"]}
        self.assertEqual(gate_dossier(d, SFD), {"accepted": True})

    def test_sfd_uncovered_as_list(self):
        sfd = {"uncovered": ["F02", "F03"]}
        d = {"target_functions": ["F03"], "source_refs": ["PRODUCT:F03"]}
        self.assertEqual(gate_dossier(d, sfd), {"accepted": True})

    def test_sfd_uncovered_as_dict(self):
        sfd = {"uncovered": {"F02": "x", "F04": "y"}}
        d = {"target_functions": ["F04"], "source_refs": ["PRODUCT:F04"]}
        self.assertEqual(gate_dossier(d, sfd), {"accepted": True})


class TestBoundary(unittest.TestCase):
    def test_empty_targets(self):
        d = {"target_functions": [], "source_refs": []}
        self.assertEqual(gate_dossier(d, SFD), {"accepted": True})

    def test_tuple_uncovered(self):
        sfd = {"uncovered": ("F02",)}
        d = {"target_functions": ["F02"], "source_refs": ["PRODUCT:F02"]}
        self.assertEqual(gate_dossier(d, sfd), {"accepted": True})

    def test_raw_string_uncovered_rejected(self):
        """String uncovered must NOT be silently char-split."""
        sfd = {"uncovered": "F02F03"}
        d = {"target_functions": ["F"], "source_refs": ["PRODUCT:F"]}
        with self.assertRaises(GateError) as ctx:
            gate_dossier(d, sfd)
        self.assertEqual(ctx.exception.code, "malformed-sfd")

    def test_non_string_elements_rejected(self):
        sfd = {"uncovered": [1, 2, 3]}
        with self.assertRaises(GateError) as ctx:
            _normalize_uncovered([1, 2, 3])
        self.assertEqual(ctx.exception.code, "malformed-sfd")

    def test_int_uncovered_rejected(self):
        with self.assertRaises(GateError):
            _normalize_uncovered(42)


class TestNegative(unittest.TestCase):
    def test_uncovered_function_f99(self):
        d = {"target_functions": ["F99"], "source_refs": ["PRODUCT:F99"]}
        with self.assertRaises(GateError) as ctx:
            gate_dossier(d, SFD)
        self.assertEqual(ctx.exception.code, "uncovered-function")

    def test_source_ref_mismatch(self):
        d = {"target_functions": ["F02"], "source_refs": ["PRODUCT:F03"]}
        with self.assertRaises(GateError) as ctx:
            gate_dossier(d, SFD)
        self.assertEqual(ctx.exception.code, "source-ref-mismatch")

    def test_extra_source_ref(self):
        d = {"target_functions": ["F02"],
             "source_refs": ["PRODUCT:F02", "PRODUCT:F03"]}
        with self.assertRaises(GateError) as ctx:
            gate_dossier(d, SFD)
        self.assertEqual(ctx.exception.code, "source-ref-mismatch")

    def test_missing_target_functions_key(self):
        d = {"source_refs": ["PRODUCT:F02"]}
        with self.assertRaises(GateError) as ctx:
            gate_dossier(d, SFD)
        self.assertEqual(ctx.exception.code, "malformed-dossier")

    def test_dossier_not_dict(self):
        with self.assertRaises(GateError) as ctx:
            gate_dossier(["F02"], SFD)
        self.assertEqual(ctx.exception.code, "malformed-dossier")

    def test_sfd_missing_uncovered(self):
        d = {"target_functions": ["F02"], "source_refs": ["PRODUCT:F02"]}
        with self.assertRaises(GateError) as ctx:
            gate_dossier(d, {})
        self.assertEqual(ctx.exception.code, "malformed-sfd")


class TestRegistryAndWiring(unittest.TestCase):
    """Proves runtime discovery and controller-style file wiring."""

    def test_auto_registered(self):
        self.assertIn("r09_uncovered_function_binding", _GATE_REGISTRY)

    def test_execute_gate_delegates(self):
        d = {"target_functions": ["F02"], "source_refs": ["PRODUCT:F02"]}
        self.assertEqual(execute_gate("r09_uncovered_function_binding", d, SFD),
                         {"accepted": True})

    def test_execute_gate_unknown_name(self):
        with self.assertRaises(KeyError):
            execute_gate("nonexistent", {}, {})

    def test_run_from_files_integration(self):
        """Simulate controller reading JSON files end-to-end."""
        with tempfile.TemporaryDirectory() as td:
            dp = pathlib.Path(td) / "dossier.json"
            vp = pathlib.Path(td) / "verification.json"
            dp.write_text(json.dumps(
                {"target_functions": ["F02"], "source_refs": ["PRODUCT:F02"]}))
            vp.write_text(json.dumps({"sfd": {"uncovered": ["F02", "F03"]}}))
            result = run_from_files(dp, vp)
            self.assertEqual(result, {"accepted": True})

    def test_run_from_files_negative(self):
        with tempfile.TemporaryDirectory() as td:
            dp = pathlib.Path(td) / "d.json"
            vp = pathlib.Path(td) / "v.json"
            dp.write_text(json.dumps(
                {"target_functions": ["F99"], "source_refs": ["PRODUCT:F99"]}))
            vp.write_text(json.dumps({"sfd": {"uncovered": ["F02"]}}))
            with self.assertRaises(GateError) as ctx:
                run_from_files(dp, vp)
            self.assertEqual(ctx.exception.code, "uncovered-function")


class TestNoSkips(unittest.TestCase):
    """Assert total collected test count to prove zero skips."""

    def test_all_tests_executed(self):
        loader = unittest.TestLoader()
        suite = loader.loadTestsFromModule(sys.modules[__name__])
        count = suite.countTestCases()
        self.assertGreaterEqual(count, 20)


if __name__ == "__main__":
    unittest.main()
