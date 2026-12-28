import copy
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_m02_m04_release_grounding_gate import gate_release

SHA = "a" * 64


def fixture():
    inventory = {
        "schema": "inventory/1", "candidate_id": "cand-1",
        "source_version": "src-v1", "inventory_sha256": "inv-hash",
        "files": [{"path": "pkg/mod.py", "sha256": SHA, "source_version": "src-v1"}],
    }
    abstention = {"candidate_id": "cand-1", "abstained": False,
                  "status": "GROUNDED", "grounding_complete": True}
    provenance = {
        "candidate_id": "cand-1", "manifest_sha256": "inv-hash",
        "entries": [{"path": "pkg/mod.py", "sha256": SHA, "source_ref": "src-v1"}],
    }
    return inventory, abstention, provenance


class ReleaseGateTests(unittest.TestCase):
    def test_consistent_evidence_allows_release(self):
        inv, abst, prov = fixture()
        result = gate_release("cand-1", inv, abst, prov)
        self.assertTrue(result["ready"])
        self.assertEqual(result["decision"], "ALLOW")
        self.assertEqual(result["reasons"], [])

    def test_abstention_without_reason_fails_closed(self):
        inv, abst, prov = fixture()
        abst = {"candidate_id": "cand-1", "abstained": True, "status": "ABSTAIN"}
        result = gate_release("cand-1", inv, abst, prov)
        self.assertEqual(result["decision"], "BLOCK")
        self.assertIn("M02_ABSTENTION_MISSING_REASON", result["reasons"])
        self.assertIn("M02_ABSTAINED_GROUNDING_INCOMPLETE", result["reasons"])

    def test_reasoned_abstention_still_blocks_release(self):
        inv, abst, prov = fixture()
        abst = {"candidate_id": "cand-1", "abstained": True,
                "status": "ABSTAIN", "reason": "NO_GROUNDING"}
        result = gate_release("cand-1", inv, abst, prov)
        self.assertFalse(result["ready"])
        self.assertNotIn("M02_ABSTENTION_MISSING_REASON", result["reasons"])
        self.assertIn("M02_ABSTAINED_GROUNDING_INCOMPLETE", result["reasons"])

    def test_manifest_hash_mismatch_blocks_release(self):
        inv, abst, prov = fixture()
        prov["manifest_sha256"] = "different"
        result = gate_release("cand-1", inv, abst, prov)
        self.assertEqual(result["decision"], "BLOCK")
        self.assertIn("PROVENANCE_HASH_MISMATCH", result["reasons"])

    def test_source_ref_mismatch_blocks_release(self):
        inv, abst, prov = fixture()
        prov["entries"][0]["source_ref"] = "src-v2"
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("PROVENANCE_SOURCE_MISMATCH", result["reasons"])

    def test_missing_source_ref_blocks_release(self):
        inv, abst, prov = fixture()
        del prov["entries"][0]["source_ref"]
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("PROVENANCE_SOURCE_REF_MISSING", result["reasons"])

    def test_digest_mismatch_and_missing_coverage_block_release(self):
        inv, abst, prov = fixture()
        prov["entries"][0]["sha256"] = "b" * 64
        prov["entries"].append({"path": "extra.py", "sha256": SHA, "source_ref": "src-v1"})
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("PROVENANCE_DIGEST_MISMATCH", result["reasons"])
        self.assertNotIn("PROVENANCE_COVERAGE_INCOMPLETE", result["reasons"])

    def test_incomplete_coverage_blocks_release(self):
        inv, abst, prov = fixture()
        prov["entries"] = []
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("PROVENANCE_COVERAGE_INCOMPLETE", result["reasons"])

    def test_candidate_mismatch_blocks_release(self):
        inv, abst, prov = fixture()
        prov["candidate_id"] = "cand-2"
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("CANDIDATE_MISMATCH", result["reasons"])

    def test_explicit_grounding_failure_blocks(self):
        inv, abst, prov = fixture()
        abst["grounding_complete"] = False
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("GROUNDING_INCOMPLETE", result["reasons"])

    def test_empty_inventory_and_matching_empty_provenance_allows(self):
        inv = {"schema": "inventory/1", "candidate_id": "cand-1",
               "source_version": "src-v1", "inventory_sha256": "empty-hash", "files": []}
        abst = {"candidate_id": "cand-1", "abstained": False}
        prov = {"candidate_id": "cand-1", "inventory_sha256": "empty-hash", "entries": []}
        result = gate_release("cand-1", inv, abst, prov)
        self.assertTrue(result["ready"])

    def test_missing_reason_and_unknown_status_fail_closed(self):
        inv, abst, prov = fixture()
        result = gate_release("cand-1", inv, {}, prov)
        self.assertIn("INVALID_ABSTENTION_EVIDENCE", result["reasons"])

    def test_malformed_provenance_fails_closed_without_mutation(self):
        inv, abst, prov = fixture()
        before = copy.deepcopy(inv)
        result = gate_release("cand-1", inv, abst, None)
        self.assertEqual(result["decision"], "BLOCK")
        self.assertIn("INVALID_PROVENANCE_EVIDENCE", result["reasons"])
        self.assertEqual(inv, before)

    def test_path_traversal_in_provenance_is_rejected(self):
        inv, abst, prov = fixture()
        prov["entries"][0]["path"] = "../pkg/mod.py"
        result = gate_release("cand-1", inv, abst, prov)
        self.assertIn("PROVENANCE_ENTRY_INVALID", result["reasons"])


if __name__ == "__main__":
    unittest.main()
