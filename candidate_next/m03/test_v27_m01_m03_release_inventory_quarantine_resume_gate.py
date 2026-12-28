import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))

import release_inventory
import consumer_8f73b84c99a6
from v27_m01_m03_release_inventory_quarantine_resume_gate import (
    evaluate_gate, build_resume_admission, make_rollback_receipt,
    QuarantineRefusal, REASON_INTEGRITY_FAILURE, REASON_CHECKSUM_MISMATCH,
    REASON_DUPLICATE_KEY, REASON_INVENTORY_MISSING, REASON_MISSING_RECEIPT,
    REASON_STALE_RECEIPT,
)


def _valid_manifest():
    content = b"hello world"
    sha = release_inventory.digest(content)
    return {"source_version": "v-test-1",
            "files": [{"path": "src/app.py", "sha256": sha, "size": len(content),
                       "containment": "package-contained", "content": content}]}


class TestRealM01Integration(unittest.TestCase):
    def test_build_inventory_then_gate_admits(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        result = evaluate_gate(inv, make_rollback_receipt(inv))
        self.assertTrue(result["allowed"])
        self.assertEqual(result["inventory_sha256"], inv["inventory_sha256"])

    def test_inventory_hash_recomputed_from_content(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        rcpt = make_rollback_receipt(inv)
        inv["files"][0]["sha256"] = "0" * 64  # tamper, keep declared hash
        with self.assertRaises(QuarantineRefusal) as ctx:
            evaluate_gate(inv, rcpt)
        self.assertEqual(ctx.exception.reason, REASON_INTEGRITY_FAILURE)

    def test_real_consumer_receipt_is_bound_to_inventory(self):
        source = consumer_8f73b84c99a6.ReceiptSource.canonical()
        receipt = consumer_8f73b84c99a6.consume(source)
        self.assertEqual(receipt["status"], "CONSUMED_LOCAL")
        self.assertIn("archive_sha256", receipt["evidence"])
        # real fixture archive does not match a freshly built candidate inventory
        with self.assertRaises(QuarantineRefusal) as ctx:
            build_resume_admission(_valid_manifest(), receipt_source=source)
        self.assertEqual(ctx.exception.reason, REASON_CHECKSUM_MISMATCH)

    def test_resume_admitted_with_candidate_bound_receipt(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        result = build_resume_admission(_valid_manifest(), make_rollback_receipt(inv))
        self.assertTrue(result["allowed"])
        self.assertEqual(result["reason"], "RESUME_ADMITTED")

    def test_revoked_receipt_blocks(self):
        source = consumer_8f73b84c99a6.ReceiptSource.canonical().with_revoked()
        with self.assertRaises(consumer_8f73b84c99a6.Refusal):
            build_resume_admission(_valid_manifest(), receipt_source=source)


class TestNegative(unittest.TestCase):
    def test_none_inventory(self):
        with self.assertRaises(QuarantineRefusal) as ctx:
            evaluate_gate(None, {"status": "CONSUMED_LOCAL", "evidence": {}})
        self.assertEqual(ctx.exception.reason, REASON_INVENTORY_MISSING)

    def test_none_receipt(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        with self.assertRaises(QuarantineRefusal) as ctx:
            evaluate_gate(inv, None)
        self.assertEqual(ctx.exception.reason, REASON_MISSING_RECEIPT)

    def test_checksum_mismatch_blocks(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        rcpt = {"status": "CONSUMED_LOCAL", "evidence": {"archive_sha256": "f" * 64}}
        with self.assertRaises(QuarantineRefusal) as ctx:
            evaluate_gate(inv, rcpt)
        self.assertEqual(ctx.exception.reason, REASON_CHECKSUM_MISMATCH)

    def test_duplicate_path_rejected_on_build(self):
        manifest = {"source_version": "v1", "files": [
            {"path": "a.py", "sha256": "a" * 64, "size": 1, "containment": "package-contained"},
            {"path": "a.py", "sha256": "b" * 64, "size": 1, "containment": "package-contained"}]}
        with self.assertRaises(release_inventory.InventoryError):
            release_inventory.build_inventory(manifest)

    def test_duplicate_key_in_gate(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        inv["files"].append(dict(inv["files"][0]))
        with self.assertRaises(QuarantineRefusal) as ctx:
            evaluate_gate(inv, make_rollback_receipt(inv))
        self.assertEqual(ctx.exception.reason, REASON_DUPLICATE_KEY)

    def test_stale_status_blocks(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        rcpt = {"status": "PENDING", "evidence": {"archive_sha256": inv["inventory_sha256"]}}
        with self.assertRaises(QuarantineRefusal) as ctx:
            evaluate_gate(inv, rcpt)
        self.assertEqual(ctx.exception.reason, REASON_STALE_RECEIPT)

    def test_no_mutation_on_failure(self):
        inv = release_inventory.build_inventory(_valid_manifest())
        rcpt = {"status": "CONSUMED_LOCAL", "evidence": {"archive_sha256": "f" * 64}}
        inv_before = release_inventory.canonical(inv)
        rcpt_before = release_inventory.canonical(rcpt)
        with self.assertRaises(QuarantineRefusal):
            evaluate_gate(inv, rcpt)
        self.assertEqual(release_inventory.canonical(inv), inv_before)
        self.assertEqual(release_inventory.canonical(rcpt), rcpt_before)


if __name__ == "__main__":
    unittest.main()
