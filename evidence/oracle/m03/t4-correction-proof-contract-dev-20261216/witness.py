import hashlib, re, sys, unittest
from types import MappingProxyType

MAIN_SHA = "b5efeaa47ccfcd24d294691df024e0be54174dfc"
SUPERVISOR_BLOB = "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea"
MODEL_BLOB = "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4"
SFD_BLOB = "99a8fec59204f49cb4bcb69516afae1b39f4db23"
STRATEGY_BLOB = "e03be74f55af497bd16dfaa9f65863d69dd3bea7"

OLD_SHA = "a" * 64
NEW_SHA = "b" * 64
FIXTURE_SHA = "f" * 64
EXPECTED_SHA = "e" * 64
DIFF_SHA = "d" * 64
FAILURE_EVIDENCE_SHA = "1" * 64
GREEN_EVIDENCE_SHA = "2" * 64

FAILURE = MappingProxyType({
    "claim_id": "claim-X",
    "failure_ref": "failure-1",
    "cause": "EXPECTED_RESULT_MISMATCH",
    "source_sha": OLD_SHA,
    "fixture_sha": FIXTURE_SHA,
    "expected_sha": EXPECTED_SHA,
    "assertion_id": "assertion-1",
    "evidence_sha": FAILURE_EVIDENCE_SHA,
})

def frozen(record):
    return MappingProxyType(dict(record))

FIXTURE_RUNS = MappingProxyType({
    "red-run-1": frozen({
        "claim_id": "claim-X", "failure_ref": "failure-1", "source_sha": OLD_SHA,
        "fixture_sha": FIXTURE_SHA, "expected_sha": EXPECTED_SHA,
        "assertion_id": "assertion-1", "evidence_sha": FAILURE_EVIDENCE_SHA,
        "outcome": "FAIL", "failure_cause": "EXPECTED_RESULT_MISMATCH",
        "producer_id": "builder-1", "reviewer_id": "reviewer-1", "oracle_id": "oracle-1",
    }),
    "green-run-1": frozen({
        "claim_id": "claim-X", "failure_ref": "failure-1", "source_sha": NEW_SHA,
        "fixture_sha": FIXTURE_SHA, "expected_sha": EXPECTED_SHA,
        "assertion_id": "assertion-1", "evidence_sha": GREEN_EVIDENCE_SHA,
        "outcome": "PASS", "failure_cause": None, "correction_diff_sha": DIFF_SHA,
        "producer_id": "builder-1", "reviewer_id": "reviewer-1", "oracle_id": "oracle-1",
    }),
    "green-still-fails": frozen({
        "claim_id": "claim-X", "failure_ref": "failure-1", "source_sha": NEW_SHA,
        "fixture_sha": FIXTURE_SHA, "expected_sha": EXPECTED_SHA,
        "assertion_id": "assertion-1", "evidence_sha": GREEN_EVIDENCE_SHA,
        "outcome": "FAIL", "failure_cause": "EXPECTED_RESULT_MISMATCH", "correction_diff_sha": DIFF_SHA,
        "producer_id": "builder-1", "reviewer_id": "reviewer-1", "oracle_id": "oracle-1",
    }),
    "green-wrong-fixture": frozen({
        "claim_id": "claim-X", "failure_ref": "failure-1", "source_sha": NEW_SHA,
        "fixture_sha": "9" * 64, "expected_sha": EXPECTED_SHA,
        "assertion_id": "assertion-1", "evidence_sha": GREEN_EVIDENCE_SHA,
        "outcome": "PASS", "failure_cause": None, "correction_diff_sha": DIFF_SHA,
        "producer_id": "builder-1", "reviewer_id": "reviewer-1", "oracle_id": "oracle-1",
    }),
    "red-wrong-cause": frozen({
        "claim_id": "claim-X", "failure_ref": "failure-1", "source_sha": OLD_SHA,
        "fixture_sha": FIXTURE_SHA, "expected_sha": EXPECTED_SHA,
        "assertion_id": "assertion-1", "evidence_sha": FAILURE_EVIDENCE_SHA,
        "outcome": "FAIL", "failure_cause": "OTHER_FAILURE",
        "producer_id": "builder-1", "reviewer_id": "reviewer-1", "oracle_id": "oracle-1",
    }),
    "oracle-run-1": frozen({
        "claim_id": "claim-X", "subject_sha": NEW_SHA, "assertion_id": "assertion-1",
        "fixture_sha": FIXTURE_SHA, "expected_sha": EXPECTED_SHA,
        "evidence_sha": GREEN_EVIDENCE_SHA, "oracle_id": "oracle-1", "verdict": "PASS",
    }),
    "oracle-wrong-evidence": frozen({
        "claim_id": "claim-X", "subject_sha": NEW_SHA, "assertion_id": "assertion-1",
        "fixture_sha": FIXTURE_SHA, "expected_sha": EXPECTED_SHA,
        "evidence_sha": "3" * 64, "oracle_id": "oracle-1", "verdict": "PASS",
    }),
})

REQUIRED = {
    "claim_id", "failure_ref", "failure_cause", "failed_source_sha",
    "corrected_source_sha", "correction_diff_sha", "fixture_sha",
    "expected_sha", "assertion_id", "failure_evidence_sha", "evidence_sha",
    "red_run_id", "green_run_id", "oracle_run_id",
    "producer_id", "reviewer_id", "oracle_id",
}

def verify_retry_proof(proof, failure, attempts_remaining, stop_active=False):
    if stop_active:
        return "BLOCK_GLOBAL_STOP"
    if type(attempts_remaining) is not int or attempts_remaining < 1:
        return "BLOCK_RETRY_EXHAUSTED"
    if not isinstance(proof, dict) or set(proof) != REQUIRED:
        return "UNKNOWN_INCOMPLETE_PROOF"
    expected_bindings = {
        "claim_id": failure["claim_id"],
        "failure_ref": failure["failure_ref"],
        "failure_cause": failure["cause"],
        "failed_source_sha": failure["source_sha"],
        "fixture_sha": failure["fixture_sha"],
        "expected_sha": failure["expected_sha"],
        "assertion_id": failure["assertion_id"],
        "failure_evidence_sha": failure["evidence_sha"],
    }
    if any(proof.get(k) != v for k, v in expected_bindings.items()):
        return "BLOCK_FAILURE_BINDING_MISMATCH"
    if proof["corrected_source_sha"] == proof["failed_source_sha"]:
        return "BLOCK_SOURCE_UNCHANGED"
    if not re.fullmatch(r"[0-9a-f]{64}", proof["correction_diff_sha"]):
        return "UNKNOWN_CORRECTION_DIFF_UNVERIFIED"
    if proof["producer_id"] == proof["reviewer_id"]:
        return "BLOCK_SELF_REVIEW"
    if proof["oracle_id"] in {proof["producer_id"], proof["reviewer_id"]}:
        return "BLOCK_ORACLE_NOT_INDEPENDENT"

    red = FIXTURE_RUNS.get(proof["red_run_id"])
    green = FIXTURE_RUNS.get(proof["green_run_id"])
    oracle = FIXTURE_RUNS.get(proof["oracle_run_id"])
    if red is None or green is None or oracle is None:
        return "UNKNOWN_RUN_NOT_VERIFIED"

    red_expected = {
        "claim_id": failure["claim_id"], "failure_ref": failure["failure_ref"],
        "source_sha": failure["source_sha"], "fixture_sha": failure["fixture_sha"],
        "expected_sha": failure["expected_sha"], "assertion_id": failure["assertion_id"],
        "evidence_sha": failure["evidence_sha"], "outcome": "FAIL",
        "failure_cause": failure["cause"], "producer_id": proof["producer_id"],
        "reviewer_id": proof["reviewer_id"], "oracle_id": proof["oracle_id"],
    }
    if any(red.get(k) != v for k, v in red_expected.items()):
        return "BLOCK_RED_RUN_MISMATCH"

    green_expected = {
        "claim_id": failure["claim_id"], "failure_ref": failure["failure_ref"],
        "source_sha": proof["corrected_source_sha"], "fixture_sha": failure["fixture_sha"],
        "expected_sha": failure["expected_sha"], "assertion_id": failure["assertion_id"],
        "evidence_sha": proof["evidence_sha"], "outcome": "PASS",
        "failure_cause": None, "correction_diff_sha": proof["correction_diff_sha"],
        "producer_id": proof["producer_id"], "reviewer_id": proof["reviewer_id"],
        "oracle_id": proof["oracle_id"],
    }
    if any(green.get(k) != v for k, v in green_expected.items()):
        return "BLOCK_GREEN_RUN_MISMATCH"

    oracle_expected = {
        "claim_id": failure["claim_id"], "subject_sha": proof["corrected_source_sha"],
        "assertion_id": failure["assertion_id"], "fixture_sha": failure["fixture_sha"],
        "expected_sha": failure["expected_sha"], "evidence_sha": proof["evidence_sha"],
        "oracle_id": proof["oracle_id"], "verdict": "PASS",
    }
    if any(oracle.get(k) != v for k, v in oracle_expected.items()):
        return "BLOCK_ORACLE_RUN_MISMATCH"
    return "ALLOW_ONE_RETRY"

def consume_retry(proof, failure, attempts_remaining, stop_active=False):
    verdict = verify_retry_proof(proof, failure, attempts_remaining, stop_active)
    if verdict != "ALLOW_ONE_RETRY":
        return verdict, attempts_remaining
    return "RETRY_CONSUMED", attempts_remaining - 1

def valid_proof():
    return {
        "claim_id": "claim-X", "failure_ref": "failure-1",
        "failure_cause": "EXPECTED_RESULT_MISMATCH",
        "failed_source_sha": OLD_SHA, "corrected_source_sha": NEW_SHA,
        "correction_diff_sha": DIFF_SHA, "fixture_sha": FIXTURE_SHA,
        "expected_sha": EXPECTED_SHA, "assertion_id": "assertion-1",
        "failure_evidence_sha": FAILURE_EVIDENCE_SHA, "evidence_sha": GREEN_EVIDENCE_SHA,
        "red_run_id": "red-run-1", "green_run_id": "green-run-1",
        "oracle_run_id": "oracle-run-1",
        "producer_id": "builder-1", "reviewer_id": "reviewer-1", "oracle_id": "oracle-1",
    }

class T4CorrectionProofFixture(unittest.TestCase):
    def test_exact_red_green_oracle_proof_allows_one_retry(self):
        p = valid_proof()
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "ALLOW_ONE_RETRY")

    def test_source_sha_change_alone_is_not_correction_proof(self):
        old_task = hashlib.sha256(("claim-X:" + OLD_SHA).encode()).hexdigest()
        new_task = hashlib.sha256(("claim-X:" + NEW_SHA).encode()).hexdigest()
        self.assertNotEqual(old_task, new_task)
        p = {"claim_id": "claim-X", "failure_ref": "failure-1", "corrected_source_sha": NEW_SHA}
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "UNKNOWN_INCOMPLETE_PROOF")

    def test_missing_red_run_is_unknown(self):
        p = valid_proof()
        p["red_run_id"] = "missing-red"
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "UNKNOWN_RUN_NOT_VERIFIED")

    def test_red_run_must_match_original_failure_cause(self):
        p = valid_proof()
        p["red_run_id"] = "red-wrong-cause"
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_RED_RUN_MISMATCH")

    def test_green_run_must_clear_the_same_failure_cause(self):
        p = valid_proof()
        p["green_run_id"] = "green-still-fails"
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_GREEN_RUN_MISMATCH")

    def test_red_and_green_must_use_the_same_fixture(self):
        p = valid_proof()
        p["green_run_id"] = "green-wrong-fixture"
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_GREEN_RUN_MISMATCH")

    def test_correction_diff_must_bind_to_green_run(self):
        p = valid_proof()
        p["correction_diff_sha"] = "4" * 64
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_GREEN_RUN_MISMATCH")

    def test_reviewer_must_differ_from_producer(self):
        p = valid_proof()
        p["reviewer_id"] = p["producer_id"]
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_SELF_REVIEW")

    def test_oracle_must_differ_from_producer_and_reviewer(self):
        p = valid_proof()
        p["oracle_id"] = p["reviewer_id"]
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_ORACLE_NOT_INDEPENDENT")

    def test_oracle_must_bind_exact_green_evidence(self):
        p = valid_proof()
        p["oracle_run_id"] = "oracle-wrong-evidence"
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "BLOCK_ORACLE_RUN_MISMATCH")

    def test_missing_oracle_is_unknown(self):
        p = valid_proof()
        p["oracle_run_id"] = "missing-oracle"
        self.assertEqual(verify_retry_proof(p, FAILURE, 1), "UNKNOWN_RUN_NOT_VERIFIED")

    def test_global_stop_blocks_even_with_valid_proof(self):
        self.assertEqual(verify_retry_proof(valid_proof(), FAILURE, 1, stop_active=True), "BLOCK_GLOBAL_STOP")

    def test_no_retry_slot_blocks(self):
        self.assertEqual(verify_retry_proof(valid_proof(), FAILURE, 0), "BLOCK_RETRY_EXHAUSTED")

    def test_one_retry_is_consumed_once(self):
        p = valid_proof()
        self.assertEqual(consume_retry(p, FAILURE, 1), ("RETRY_CONSUMED", 0))
        self.assertEqual(consume_retry(p, FAILURE, 0), ("BLOCK_RETRY_EXHAUSTED", 0))

    def test_caller_cannot_supply_trusted_run_index(self):
        with self.assertRaises(TypeError):
            verify_retry_proof(valid_proof(), FAILURE, 1, trusted_runs={"forged": {"verdict": "PASS"}})

if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(T4CorrectionProofFixture)
    )
    print("PYTHON_VERSION=" + sys.version.split()[0])
    print("TESTS=15")
    print("RESULT=" + ("PASS" if result.wasSuccessful() else "FAIL"))
    print("SCOPE=synthetic T4 correction-proof contract only; fixed fixture run index, no JARVIS package/controller/SQLite/GitMemory/runtime/Oracle/Quant")
    print("AUTHENTICITY_LIMIT=fixture run index is not an authenticated external trust source; product remains UNKNOWN/PARK")
    print("PROCESS_EXIT=" + ("0" if result.wasSuccessful() else "1"))
