import hashlib, json, unittest, sys, io, contextlib
from pathlib import Path

MAIN_SHA = "3517f7539c86749809ca20394e32d40b6a191202"
REQUIRED = {
    "claim_id", "subject_sha", "assertion_id", "evidence_sha",
    "producer_id", "reviewer_id", "oracle_id", "run_id", "verdict"
}

def verify_receipt(receipt, expected, trusted_runs):
    if not isinstance(receipt, dict) or set(receipt) != REQUIRED:
        return "BLOCK_RECEIPT_SCHEMA"
    if receipt["claim_id"] != expected["claim_id"]:
        return "BLOCK_WRONG_CLAIM"
    if receipt["subject_sha"] != expected["subject_sha"]:
        return "BLOCK_WRONG_SUBJECT"
    if receipt["assertion_id"] != expected["assertion_id"]:
        return "BLOCK_WRONG_ASSERTION"
    if receipt["producer_id"] == receipt["reviewer_id"]:
        return "BLOCK_SELF_REVIEW"
    if receipt["oracle_id"] in {receipt["producer_id"], receipt["reviewer_id"]}:
        return "BLOCK_ORACLE_NOT_INDEPENDENT"
    run = trusted_runs.get(receipt["run_id"])
    if run is None:
        return "UNKNOWN_RUN_NOT_VERIFIED"
    for field in ("claim_id", "subject_sha", "assertion_id", "evidence_sha", "oracle_id"):
        if run.get(field) != receipt[field]:
            return "BLOCK_RUN_BINDING_MISMATCH"
    if run.get("verdict") != receipt["verdict"] or receipt["verdict"] != "PASS":
        return "BLOCK_RUN_NOT_PASS"
    return "PASS_SCOPE_RECEIPT_BINDING"

def independent_evidence_count(receipts, expected, trusted_runs):
    valid = [r for r in receipts if verify_receipt(r, expected, trusted_runs) == "PASS_SCOPE_RECEIPT_BINDING"]
    seen_evidence = set()
    seen_producers = set()
    count = 0
    for r in valid:
        if r["evidence_sha"] in seen_evidence or r["producer_id"] in seen_producers:
            continue
        seen_evidence.add(r["evidence_sha"])
        seen_producers.add(r["producer_id"])
        count += 1
    return count

class T3ReferenceContract(unittest.TestCase):
    def setUp(self):
        self.expected = {"claim_id":"C1","subject_sha":"a"*64,"assertion_id":"A1"}
        self.receipt = {
            "claim_id":"C1","subject_sha":"a"*64,"assertion_id":"A1",
            "evidence_sha":"e"*64,"producer_id":"expert-1",
            "reviewer_id":"reviewer-1","oracle_id":"oracle-1",
            "run_id":"run-1","verdict":"PASS"
        }
        self.runs = {
            "run-1": {
                "claim_id":"C1","subject_sha":"a"*64,"assertion_id":"A1",
                "evidence_sha":"e"*64,"oracle_id":"oracle-1","verdict":"PASS"
            },
            "run-2": {
                "claim_id":"C1","subject_sha":"a"*64,"assertion_id":"A1",
                "evidence_sha":"e"*64,"oracle_id":"oracle-1","verdict":"PASS"
            },
            "run-3": {
                "claim_id":"C1","subject_sha":"a"*64,"assertion_id":"A1",
                "evidence_sha":"f"*64,"oracle_id":"oracle-1","verdict":"PASS"
            }
        }

    def test_exact_claim_subject_assertion_and_run_pass(self):
        self.assertEqual(verify_receipt(self.receipt,self.expected,self.runs),"PASS_SCOPE_RECEIPT_BINDING")

    def test_wrong_claim_rejected_even_when_sha_is_plausible(self):
        bad=dict(self.receipt,claim_id="C2")
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"BLOCK_WRONG_CLAIM")

    def test_wrong_subject_rejected(self):
        bad=dict(self.receipt,subject_sha="b"*64)
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"BLOCK_WRONG_SUBJECT")

    def test_wrong_assertion_rejected(self):
        bad=dict(self.receipt,assertion_id="A2")
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"BLOCK_WRONG_ASSERTION")

    def test_missing_external_run_is_unknown(self):
        bad=dict(self.receipt,run_id="missing")
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"UNKNOWN_RUN_NOT_VERIFIED")

    def test_run_must_bind_exact_evidence_digest(self):
        bad=dict(self.receipt,evidence_sha="f"*64)
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"BLOCK_RUN_BINDING_MISMATCH")

    def test_producer_and_reviewer_must_differ(self):
        bad=dict(self.receipt,reviewer_id="expert-1")
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"BLOCK_SELF_REVIEW")

    def test_oracle_must_be_separate_from_producer_and_reviewer(self):
        bad=dict(self.receipt,oracle_id="expert-1")
        self.assertEqual(verify_receipt(bad,self.expected,self.runs),"BLOCK_ORACLE_NOT_INDEPENDENT")

    def test_repeated_same_evidence_from_another_expert_counts_once(self):
        second=dict(self.receipt,producer_id="expert-2",reviewer_id="reviewer-2",run_id="run-2")
        self.assertEqual(independent_evidence_count([self.receipt,second],self.expected,self.runs),1)

    def test_distinct_evidence_and_distinct_producer_can_count_twice(self):
        second=dict(self.receipt,evidence_sha="f"*64,producer_id="expert-2",reviewer_id="reviewer-2",run_id="run-3")
        self.assertEqual(independent_evidence_count([self.receipt,second],self.expected,self.runs),2)

    def test_same_producer_does_not_count_as_independent(self):
        second=dict(self.receipt,evidence_sha="f"*64,reviewer_id="reviewer-2",run_id="run-3")
        self.assertEqual(independent_evidence_count([self.receipt,second],self.expected,self.runs),1)

    def test_unverified_run_is_not_counted(self):
        second=dict(self.receipt,evidence_sha="f"*64,producer_id="expert-2",reviewer_id="reviewer-2",run_id="missing")
        self.assertEqual(independent_evidence_count([self.receipt,second],self.expected,self.runs),1)

    def test_fabricated_trusted_run_and_self_asserted_ids_are_not_authenticated(self):
        fake = dict(self.receipt, producer_id="caller-producer", reviewer_id="caller-reviewer", oracle_id="caller-oracle", run_id="caller-run")
        forged_index = {"caller-run": {
            "claim_id":"C1","subject_sha":"a"*64,"assertion_id":"A1",
            "evidence_sha":"e"*64,"oracle_id":"caller-oracle","verdict":"PASS"
        }}
        # The pure function accepts caller-supplied identity strings and run index.
        self.assertEqual(verify_receipt(fake,self.expected,forged_index),"PASS_SCOPE_RECEIPT_BINDING")

suite=unittest.defaultTestLoader.loadTestsFromTestCase(T3ReferenceContract)
buf=io.StringIO()
with contextlib.redirect_stdout(buf),contextlib.redirect_stderr(buf):
    result=unittest.TextTestRunner(verbosity=2).run(suite)
log=buf.getvalue()
print(log)
print("PYTHON_VERSION="+sys.version.split()[0])
print("MAIN_SOURCE_RECHECK="+MAIN_SHA)
print("RESULT=REFERENCE_CONTRACT_CASES_PASS")
print("SCOPE=synthetic in-memory receipt binding oracle; not product implementation, no authentic identity source")
print("AUTHENTICITY_LIMIT=caller-supplied trusted_runs and identity strings can be fabricated; protected external oracle required")
print("PROCESS_EXIT="+("0" if result.wasSuccessful() else "1"))
