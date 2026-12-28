import sys, pathlib, hashlib, unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m01_m03_release_rollback_receipt_freshness_gate as gate

INV_SHA = "a" * 64
FRESH = {"status": gate.STATUS_SYNTHESIZED, "blocking_gates": []}
STALE = {"status": gate.STATUS_BLOCKED, "blocking_gates": ["source_freshness"]}


def make_receipt(epoch, inv=INV_SHA):
    return {
        "epoch": epoch,
        "inventory_sha256": inv,
        "bind_sha256": hashlib.sha256(inv.encode()).hexdigest(),
    }


class NominalTests(unittest.TestCase):
    def test_fresh_allows_with_delta(self):
        r = gate.gate_release([make_receipt(10)], INV_SHA, 5, FRESH)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)
        self.assertTrue(r["cockpit_projection"])
        self.assertEqual(r["regression_delta"], 5)

    def test_epoch_equal_boundary(self):
        r = gate.gate_release([make_receipt(3)], INV_SHA, 3, FRESH)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(r["regression_delta"], 0)

    def test_picks_highest_epoch(self):
        r = gate.gate_release([make_receipt(2), make_receipt(8)], INV_SHA, 3, FRESH)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)
        self.assertEqual(r["regression_delta"], 5)

    def test_gate_hook_true(self):
        self.assertTrue(gate.gate_hook({"inventory_sha256": INV_SHA}, [make_receipt(5)], 3, FRESH))

    def test_schema(self):
        r = gate.gate_release([make_receipt(1)], INV_SHA, 0, FRESH)
        self.assertEqual(r["schema"], gate.SCHEMA)

    def test_valid_lower_over_invalid_higher(self):
        bad = {"epoch": 99, "inventory_sha256": "f" * 64, "bind_sha256": "x" * 64}
        r = gate.gate_release([make_receipt(4), bad], INV_SHA, 3, FRESH)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)


class NegativeTests(unittest.TestCase):
    def test_stale_freshness_blocks(self):
        r = gate.gate_release([make_receipt(10)], INV_SHA, 5, STALE)
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertFalse(r["cockpit_projection"])
        self.assertIn(gate.REASON_STALE_CONTEXT_FRESHNESS, r["reasons"])
        self.assertIsNone(r["regression_delta"])

    def test_none_freshness_blocks(self):
        r = gate.gate_release([make_receipt(10)], INV_SHA, 5, None)
        self.assertIn(gate.REASON_MISSING_FRESHNESS_REPORT, r["reasons"])

    def test_missing_receipt_denies(self):
        r = gate.gate_release(None, INV_SHA, 1, FRESH)
        self.assertIn(gate.REASON_MISSING_RECEIPT, r["reasons"])

    def test_all_stale_epochs_denies(self):
        r = gate.gate_release([make_receipt(1), make_receipt(2)], INV_SHA, 5, FRESH)
        self.assertIn(gate.REASON_STALE_EPOCH, r["reasons"])

    def test_bad_inv_sha_denies(self):
        r = gate.gate_release([make_receipt(1)], "xyz", 1, FRESH)
        self.assertIn(gate.REASON_INVALID_INVENTORY_SHA, r["reasons"])

    def test_digest_mismatch(self):
        r = gate.gate_release([make_receipt(5, "b" * 64)], INV_SHA, 3, FRESH)
        self.assertIn(gate.REASON_DIGEST_MISMATCH, r["reasons"])

    def test_bind_tamper_denies(self):
        rec = make_receipt(5)
        rec["bind_sha256"] = "bad"
        r = gate.gate_release([rec], INV_SHA, 3, FRESH)
        self.assertIn(gate.REASON_INVENTORY_BIND, r["reasons"])

    def test_empty_list_denies(self):
        r = gate.gate_release([], INV_SHA, 1, FRESH)
        self.assertIn(gate.REASON_MISSING_RECEIPT, r["reasons"])

    def test_all_invalid_receipts_denies(self):
        r1 = {"epoch": None, "inventory_sha256": INV_SHA}
        r2 = {"epoch": 9, "inventory_sha256": "b" * 64, "bind_sha256": "x" * 64}
        result = gate.gate_release([r1, r2], INV_SHA, 1, FRESH)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertFalse(result["cockpit_projection"])


class AdversarialTests(unittest.TestCase):
    def test_bool_epoch_rejects(self):
        r = gate.gate_release([make_receipt(1)], INV_SHA, True, FRESH)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, r["reasons"])

    def test_negative_epoch(self):
        r = gate.gate_release([make_receipt(1)], INV_SHA, -1, FRESH)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, r["reasons"])

    def test_bool_receipt_epoch(self):
        rec = make_receipt(1)
        rec["epoch"] = True
        r = gate.gate_release([rec], INV_SHA, 1, FRESH)
        self.assertIn(gate.REASON_MALFORMED_EPOCH, r["reasons"])

    def test_float_epoch_rejects(self):
        r = gate.gate_release([make_receipt(1)], INV_SHA, 3.0, FRESH)
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, r["reasons"])

    def test_blocking_gates_stale(self):
        report = {"status": "synthesized", "blocking_gates": ["ctx"]}
        r = gate.gate_release([make_receipt(5)], INV_SHA, 3, report)
        self.assertIn(gate.REASON_STALE_CONTEXT_FRESHNESS, r["reasons"])

    def test_float_receipt_epoch(self):
        rec = make_receipt(1)
        rec["epoch"] = 5.0
        r = gate.gate_release([rec], INV_SHA, 3, FRESH)
        self.assertIn(gate.REASON_MALFORMED_EPOCH, r["reasons"])

    def test_hook_false_on_stale_context(self):
        self.assertFalse(gate.gate_hook({"inventory_sha256": INV_SHA}, [make_receipt(9)], 3, STALE))

    def test_non_dict_receipt(self):
        r = gate.gate_release(["not-a-receipt"], INV_SHA, 1, FRESH)
        self.assertEqual(r["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_MISSING_RECEIPT, r["reasons"])


if __name__ == "__main__":
    unittest.main()
