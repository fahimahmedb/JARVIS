import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import v27_m01_m03_rollback_receipt_replay_gate as gate
import release_inventory

INV_SHA = "a" * 64
MINI_MANIFEST = {"source_version": "v1", "files": [
    {"path": "a.py", "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", "size": 0, "containment": "package-contained"}]}


class NominalTests(unittest.TestCase):
    def test_valid_allows(self):
        r = gate.bind_replay_gate(gate.make_receipt(5, INV_SHA), INV_SHA, 3)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)
        self.assertTrue(r["cockpit_projection"])

    def test_epoch_equal_boundary(self):
        self.assertEqual(gate.bind_replay_gate(gate.make_receipt(3, INV_SHA), INV_SHA, 3)["verdict"], gate.VERDICT_ALLOW)

    def test_replay_picks_highest(self):
        r = gate.replay_after_rollback([gate.make_receipt(2, INV_SHA), gate.make_receipt(8, INV_SHA)], INV_SHA, 3)
        self.assertEqual(r["verdict"], gate.VERDICT_ALLOW)

    def test_gate_hook_true(self):
        self.assertTrue(gate.gate_hook({"inventory_sha256": INV_SHA}, [gate.make_receipt(5, INV_SHA)], 3))


class InvalidInputTests(unittest.TestCase):
    def test_bad_inventory_sha(self):
        self.assertIn(gate.REASON_INVALID_INVENTORY_SHA, gate.bind_replay_gate(gate.make_receipt(1, INV_SHA), "xyz", 1)["reasons"])

    def test_bool_epoch_rejects(self):
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, gate.bind_replay_gate(gate.make_receipt(1, INV_SHA), INV_SHA, True)["reasons"])

    def test_negative_epoch(self):
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, gate.bind_replay_gate(gate.make_receipt(1, INV_SHA), INV_SHA, -1)["reasons"])

    def test_float_epoch(self):
        self.assertIn(gate.REASON_INVALID_ROLLBACK_EPOCH, gate.bind_replay_gate(gate.make_receipt(1, INV_SHA), INV_SHA, 3.0)["reasons"])

    def test_bool_receipt_epoch(self):
        r = gate.make_receipt(1, INV_SHA); r["epoch"] = True
        self.assertIn(gate.REASON_MALFORMED_EPOCH, gate.bind_replay_gate(r, INV_SHA, 1)["reasons"])

    def test_float_receipt_epoch(self):
        r = gate.make_receipt(1, INV_SHA); r["epoch"] = 5.0
        self.assertIn(gate.REASON_MALFORMED_EPOCH, gate.bind_replay_gate(r, INV_SHA, 3)["reasons"])


class NegativeTests(unittest.TestCase):
    def test_missing_receipt(self):
        self.assertIn(gate.REASON_MISSING_RECEIPT, gate.bind_replay_gate(None, INV_SHA, 1)["reasons"])

    def test_empty_list(self):
        self.assertIn(gate.REASON_MISSING_RECEIPT, gate.replay_after_rollback([], INV_SHA, 1)["reasons"])

    def test_digest_mismatch(self):
        self.assertIn(gate.REASON_DIGEST_MISMATCH, gate.bind_replay_gate(gate.make_receipt(5, "b" * 64), INV_SHA, 3)["reasons"])

    def test_bind_mismatch(self):
        r = gate.make_receipt(5, INV_SHA); r["bind_sha256"] = "bad"
        self.assertIn(gate.REASON_INVENTORY_BIND, gate.bind_replay_gate(r, INV_SHA, 3)["reasons"])

    def test_stale_epoch(self):
        self.assertIn(gate.REASON_STALE_EPOCH, gate.bind_replay_gate(gate.make_receipt(1, INV_SHA), INV_SHA, 5)["reasons"])

    def test_all_invalid_aggregates(self):
        r1 = {"epoch": None, "inventory_sha256": INV_SHA}
        r2 = {"epoch": 9, "inventory_sha256": "b" * 64, "bind_sha256": "x" * 64}
        result = gate.replay_after_rollback([r1, r2], INV_SHA, 1)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertFalse(result["cockpit_projection"])

    def test_valid_lower_over_invalid_higher(self):
        self.assertEqual(gate.replay_after_rollback([gate.make_receipt(4, INV_SHA), {"epoch": 99, "inventory_sha256": "f" * 64}], INV_SHA, 3)["verdict"], gate.VERDICT_ALLOW)


class IntegrationTests(unittest.TestCase):
    def test_project_allow_real_inv(self):
        inv = release_inventory.build_inventory(MINI_MANIFEST)
        r = gate.make_receipt(10, inv["inventory_sha256"])
        result = gate.project_after_rollback(inv, [r], 5)
        self.assertEqual(result["verdict"], gate.VERDICT_ALLOW)
        self.assertTrue(result["cockpit_projection"])

    def test_project_stale_blocks(self):
        inv = release_inventory.build_inventory(MINI_MANIFEST)
        r = gate.make_receipt(1, inv["inventory_sha256"])
        result = gate.project_after_rollback(inv, [r], 5)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertFalse(result["cockpit_projection"])

    def test_project_missing_denies(self):
        inv = release_inventory.build_inventory(MINI_MANIFEST)
        result = gate.project_after_rollback(inv, None, 5)
        self.assertEqual(result["verdict"], gate.VERDICT_DENY)
        self.assertIn(gate.REASON_MISSING_RECEIPT, result["reasons"])

    def test_regression_wrong_inv_digest_denies(self):
        inv = release_inventory.build_inventory(MINI_MANIFEST)
        r = gate.make_receipt(10, "f" * 64)
        result = gate.project_after_rollback(inv, [r], 5)
        self.assertIn(gate.REASON_DIGEST_MISMATCH, result["reasons"])
        self.assertFalse(result["cockpit_projection"])

    def test_gate_hook_false_on_stale(self):
        inv = release_inventory.build_inventory(MINI_MANIFEST)
        self.assertFalse(gate.gate_hook(inv, [gate.make_receipt(0, inv["inventory_sha256"])], 5))

    def test_schema_present(self):
        r = gate.bind_replay_gate(gate.make_receipt(1, INV_SHA), INV_SHA, 0)
        self.assertEqual(r["schema"], gate.SCHEMA)


if __name__ == "__main__":
    unittest.main()
