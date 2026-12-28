import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m01"))

from v27_m03_m05_abstention_cockpit_replay_gate import (
    AbstentionCockpitGate, GateRefusal, EpochState, canonical,
    cockpit_consume_epoch, cockpit_replay_epoch, PRODUCT_REFS,
    REASON_EPOCH_MISMATCH, REASON_DUPLICATE_REPLAY, REASON_UNCONSUMED_OVERWRITE, REASON_CONSUMER_REFUSAL,
)
from consumer_8f73b84c99a6 import ReceiptSource, CANONICAL_TASK_ID


class TestNominalIntegration(unittest.TestCase):
    def test_consumer_consumes_once_per_epoch(self):
        gate = AbstentionCockpitGate()
        gate.begin_epoch(1)
        receipt = gate.consume_via_adapter(1, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        self.assertEqual(receipt["epoch"], 1)
        self.assertEqual(set(receipt["product_refs"]), {"PRODUCT:F01", "PRODUCT:F02"})
        self.assertIn("receipt_sha256", receipt)

    def test_cockpit_shows_one_recovery_receipt_after_abstention(self):
        _, blob = cockpit_consume_epoch(5, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        replay = cockpit_replay_epoch(5, persisted_blob=blob)
        self.assertEqual(replay["epoch"], 5)
        self.assertEqual(len(replay["product_refs"]), 2)

    def test_replay_is_idempotent(self):
        _, blob = cockpit_consume_epoch(3, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        r1 = cockpit_replay_epoch(3, persisted_blob=blob)
        r2 = cockpit_replay_epoch(3, persisted_blob=blob)
        self.assertEqual(canonical(r1), canonical(r2))


class TestBoundary(unittest.TestCase):
    def test_epoch_zero_valid(self):
        _, blob = cockpit_consume_epoch(0, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        r = cockpit_replay_epoch(0, persisted_blob=blob)
        self.assertEqual(r["epoch"], 0)

    def test_serialize_deserialize_roundtrip(self):
        g = AbstentionCockpitGate()
        g.begin_epoch(7)
        g.consume_via_adapter(7, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        g2 = AbstentionCockpitGate()
        g2.load_state(g.serialize())
        self.assertEqual(g2.state.epoch, 7)
        self.assertTrue(g2.state.consumed)

    def test_product_refs_binding(self):
        g = AbstentionCockpitGate()
        self.assertEqual(g.product_refs, PRODUCT_REFS)


class TestNegativeIntegration(unittest.TestCase):
    def test_epoch_mismatch_fails_like_integration(self):
        g = AbstentionCockpitGate()
        g.begin_epoch(1)
        with self.assertRaises(GateRefusal) as ctx:
            g.consume_via_adapter(99, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_MISMATCH)

    def test_duplicate_replay_after_restart_rejected(self):
        _, blob = cockpit_consume_epoch(42, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        with self.assertRaises(GateRefusal) as ctx:
            cockpit_consume_epoch(42, ReceiptSource.canonical(), CANONICAL_TASK_ID, prior_blob=blob)
        self.assertEqual(ctx.exception.reason, REASON_DUPLICATE_REPLAY)

    def test_revoked_source_rejected_via_consumer(self):
        g = AbstentionCockpitGate()
        g.begin_epoch(1)
        revoked = ReceiptSource.canonical().with_revoked(CANONICAL_TASK_ID)
        with self.assertRaises(GateRefusal) as ctx:
            g.consume_via_adapter(1, revoked, CANONICAL_TASK_ID)
        self.assertEqual(ctx.exception.reason, REASON_CONSUMER_REFUSAL)

    def test_duplicate_source_rejected_via_consumer(self):
        g = AbstentionCockpitGate()
        g.begin_epoch(1)
        dup = ReceiptSource.canonical().with_extra_payload('{"fake":1}', CANONICAL_TASK_ID)
        with self.assertRaises(GateRefusal) as ctx:
            g.consume_via_adapter(1, dup, CANONICAL_TASK_ID)
        self.assertEqual(ctx.exception.reason, REASON_CONSUMER_REFUSAL)

    def test_unconsumed_overwrite_rejected(self):
        g = AbstentionCockpitGate()
        g.begin_epoch(1)
        with self.assertRaises(GateRefusal) as ctx:
            g.begin_epoch(2)
        self.assertEqual(ctx.exception.reason, REASON_UNCONSUMED_OVERWRITE)

    def test_replay_wrong_epoch_rejected(self):
        _, blob = cockpit_consume_epoch(10, ReceiptSource.canonical(), CANONICAL_TASK_ID)
        with self.assertRaises(GateRefusal) as ctx:
            cockpit_replay_epoch(99, persisted_blob=blob)
        self.assertEqual(ctx.exception.reason, REASON_EPOCH_MISMATCH)


if __name__ == "__main__":
    unittest.main()
