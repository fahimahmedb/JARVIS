import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
_REPO_ROOT = str(pathlib.Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from v27_m05_finish_proof import (
    ProofStatus, ChatCallResult, RegressionEntry,
    check_regression, compute_content_hash, finish_m05,
    invoke_chat_proof_caller, run_regression_check,
    validate_proof, _CHAT_AVAILABLE,
)


class TestChatWiring(unittest.TestCase):
    def test_chat_call_always_attempted(self):
        r = invoke_chat_proof_caller({"content": "test proof"})
        self.assertTrue(r.attempted)
        self.assertIsInstance(r, ChatCallResult)

    def test_chat_available_matches_flag(self):
        r = invoke_chat_proof_caller({"content": "x"})
        self.assertEqual(r.available, _CHAT_AVAILABLE)

    def test_chat_success_branch(self):
        r = invoke_chat_proof_caller({"content": "x"})
        if _CHAT_AVAILABLE:
            self.assertTrue(r.success)
            self.assertEqual(r.detail, "chat call succeeded")
        else:
            self.assertFalse(r.success)
            self.assertIn("unavailable", r.detail)

    def test_chat_failure_blocks_finish(self):
        failed = ChatCallResult(attempted=True, available=True, success=False, detail="boom")
        r = finish_m05({"content": "x"}, 1.0, 0.5, run_suite=False, _chat_override=failed)
        self.assertEqual(r.status, ProofStatus.BLOCKED)
        self.assertIn("Chat caller failed", r.message)

    def test_chat_unavailable_does_not_block(self):
        unavail = ChatCallResult(attempted=True, available=False, success=False, detail="n/a")
        r = finish_m05({"content": "x"}, 1.0, 0.5, run_suite=False, _chat_override=unavail)
        self.assertEqual(r.status, ProofStatus.VALIDATED)


class TestValidateProof(unittest.TestCase):
    def test_valid(self):
        rec = validate_proof({"id": "p1", "content": "evidence", "metadata": {"t": "x"}})
        self.assertIsNotNone(rec)
        self.assertEqual(rec.proof_id, "p1")
        self.assertEqual(len(rec.content_hash), 16)

    def test_negative_inputs(self):
        for bad in (None, 42, [], {"id": "x"}, {"content": ""}, {"content": "   "}):
            self.assertIsNone(validate_proof(bad))

    def test_non_dict_metadata_coerced(self):
        rec = validate_proof({"content": "ok", "metadata": "bad"})
        self.assertEqual(rec.metadata, {})


class TestCheckRegression(unittest.TestCase):
    def test_improvement_passes(self):
        self.assertTrue(check_regression("s", 1.0, 0.9).non_regressing)

    def test_regression_blocks(self):
        self.assertFalse(check_regression("s", 1.0, 2.0).non_regressing)

    def test_boundary_tolerance(self):
        self.assertTrue(check_regression("s", 1.0, 1.1, tolerance=0.1).non_regressing)

    def test_over_tolerance_blocks(self):
        self.assertFalse(check_regression("s", 1.0, 1.101, tolerance=0.1).non_regressing)

    def test_failed_or_skipped_blocks(self):
        self.assertFalse(check_regression("s", 1.0, 0.5, tests_failed=3).non_regressing)
        self.assertFalse(check_regression("s", 1.0, 0.5, tests_skipped=2).non_regressing)

    def test_is_regression_entry(self):
        self.assertIsInstance(check_regression("s", 1.0, 1.0), RegressionEntry)


class TestRegressionCheck(unittest.TestCase):
    def test_internal_checks_all_pass(self):
        stats = run_regression_check()
        self.assertGreater(stats["run"], 0)
        self.assertEqual(stats["failed"], 0)
        self.assertEqual(stats["skipped"], 0)
        self.assertEqual(stats["passed"], stats["run"])

    def test_repeated_calls_no_recursion(self):
        for _ in range(3):
            stats = run_regression_check()
            self.assertEqual(stats["failed"], 0)
            self.assertEqual(stats["run"], 10)


class TestFinishM05(unittest.TestCase):
    def test_nominal_no_suite(self):
        r = finish_m05({"id": "p1", "content": "data"}, 0.95, 0.90, run_suite=False)
        self.assertEqual(r.status, ProofStatus.VALIDATED)
        self.assertTrue(r.evidence_preserved)
        self.assertIsNotNone(r.proof)
        self.assertTrue(r.chat_call.attempted)

    def test_nominal_with_suite(self):
        r = finish_m05({"content": "proof"}, 1.0, 0.9, run_suite=True)
        self.assertEqual(r.status, ProofStatus.VALIDATED)
        self.assertEqual(r.regression.tests_failed, 0)
        self.assertEqual(r.regression.tests_skipped, 0)
        self.assertEqual(r.regression.tests_passed, r.regression.tests_run)
        self.assertGreater(r.regression.tests_run, 0)

    def test_missing_proof_blocks_and_preserves(self):
        r = finish_m05(None, 1.0, 0.5)
        self.assertEqual(r.status, ProofStatus.BLOCKED)
        self.assertIsNone(r.proof)
        self.assertTrue(r.evidence_preserved)
        self.assertFalse(r.chat_call.attempted)

    def test_invalid_payload_blocks(self):
        r = finish_m05({"content": ""}, 1.0, 0.5)
        self.assertEqual(r.status, ProofStatus.BLOCKED)

    def test_regression_blocks(self):
        r = finish_m05({"content": "x"}, 1.0, 2.0, run_suite=False)
        self.assertEqual(r.status, ProofStatus.BLOCKED)

    def test_negative_boundary_does_not_advance(self):
        r = finish_m05({"content": "x"}, 1.0, 1.002, tolerance=0.001, run_suite=False)
        self.assertEqual(r.status, ProofStatus.BLOCKED)
        self.assertTrue(r.evidence_preserved)
        self.assertFalse(r.regression.non_regressing)

    def test_boundary_tolerance_validates(self):
        r = finish_m05({"content": "x"}, 1.0, 1.001, tolerance=0.001, run_suite=False)
        self.assertEqual(r.status, ProofStatus.VALIDATED)


class TestContentHash(unittest.TestCase):
    def test_deterministic_and_distinct(self):
        self.assertEqual(compute_content_hash("abc"), compute_content_hash("abc"))
        self.assertNotEqual(compute_content_hash("a"), compute_content_hash("b"))
        self.assertEqual(len(compute_content_hash("x")), 16)


if __name__ == "__main__":
    unittest.main()
