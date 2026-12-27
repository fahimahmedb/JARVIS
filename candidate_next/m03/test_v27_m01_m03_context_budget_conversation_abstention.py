import sys, pathlib, json, hashlib, unittest, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m01_m03_context_budget_conversation_abstention import (
    BudgetReceipt, BudgetStatus, ConversationAbstentionGate,
    ingest_m01_report, ABSTENTION_MESSAGE, ABSTENTION_SCHEMA,
    M01_SCHEMA_PREFIX, M01_STATUS_ADMISSIBLE,
)

def _m01_report(status="admissible", headroom=4096.0, sha_override=None):
    frontier = [{"config_id": "cfg-64k", "memory_headroom_mib": headroom, "rank": 1}]
    schema = M01_SCHEMA_PREFIX + ".v1"
    payload = {"schema": schema, "ceilings": {"ram_ceiling_mib": 32768.0}, "frontier": frontier}
    digest = sha_override or hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {"schema": schema, "status": status, "frontier": frontier,
            "ceilings": {"ram_ceiling_mib": 32768.0}, "frontier_sha256": digest}


class TestProvenanceIngestion(unittest.TestCase):
    def test_valid_m01_report_ingested(self):
        gate = ConversationAbstentionGate()
        gate.ingest_m01(_m01_report())
        self.assertTrue(gate.current_receipt.provenance_verified)
        self.assertEqual(gate.current_receipt.headroom_mib, 4096.0)

    def test_invalid_schema_rejected(self):
        report = _m01_report()
        report["schema"] = "bogus.schema"
        with self.assertRaises(ValueError):
            ingest_m01_report(report)

    def test_digest_mismatch_yields_unverified(self):
        r = ingest_m01_report(_m01_report(sha_override="a" * 64))
        self.assertFalse(r.provenance_verified)
        self.assertEqual(r.status, BudgetStatus.EXHAUSTED)

    def test_digest_mismatch_abstains_despite_headroom(self):
        gate = ConversationAbstentionGate(now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report(headroom=999999.0, sha_override="b" * 64))
        res = gate.process_turn("t1", "hi", tool_fn=lambda m: {"called": True})
        self.assertTrue(res["abstained"])
        self.assertEqual(gate.tool_call_count, 0)

    def test_disqualified_m01_status_abstains(self):
        gate = ConversationAbstentionGate()
        gate.ingest_m01(_m01_report(status="disqualified"))
        res = gate.process_turn("t1", "hi")
        self.assertTrue(res["abstained"])


class TestNominalAbstention(unittest.TestCase):
    def test_exhausted_budget_abstains(self):
        gate = ConversationAbstentionGate(now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report(headroom=-1.0))
        res = gate.process_turn("t1", "hello", tool_fn=lambda m: {"out": "called"})
        self.assertTrue(res["abstained"])
        self.assertEqual(res["message"], ABSTENTION_MESSAGE)
        self.assertEqual(res["schema"], ABSTENTION_SCHEMA)
        self.assertEqual(gate.tool_call_count, 0)

    def test_available_budget_allows_tool(self):
        gate = ConversationAbstentionGate()
        gate.ingest_m01(_m01_report())
        res = gate.process_turn("t1", "go", tool_fn=lambda m: {"out": m})
        self.assertFalse(res["abstained"])
        self.assertEqual(gate.tool_call_count, 1)

    def test_turn_preserved_on_abstention(self):
        gate = ConversationAbstentionGate(now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report(status="disqualified"))
        gate.process_turn("t1", "preserve me")
        self.assertEqual(gate.turns[0].user_message, "preserve me")


class TestBoundaryNegative(unittest.TestCase):
    def test_absent_receipt_denies(self):
        gate = ConversationAbstentionGate()
        res = gate.process_turn("t1", "hi")
        self.assertTrue(res["abstained"])
        self.assertEqual(res["budget_status"], "absent")

    def test_stale_receipt_denies(self):
        gate = ConversationAbstentionGate(now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report())
        gate._now_fn = lambda: 2000.0
        res = gate.process_turn("t1", "hi")
        self.assertEqual(res["budget_status"], "stale")

    def test_headroom_below_threshold(self):
        gate = ConversationAbstentionGate(min_headroom_mib=10000.0)
        gate.ingest_m01(_m01_report(headroom=500.0))
        res = gate.process_turn("t1", "hi")
        self.assertEqual(res["budget_status"], "exhausted")

    def test_headroom_at_threshold_is_available(self):
        gate = ConversationAbstentionGate(min_headroom_mib=100.0, now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report(headroom=100.0))
        res = gate.process_turn("t1", "hi", tool_fn=lambda m: {"ok": True})
        self.assertFalse(res["abstained"])
        self.assertEqual(gate.tool_call_count, 1)

    def test_no_provenance_rejects_direct_ingest(self):
        gate = ConversationAbstentionGate()
        bad = BudgetReceipt(provenance_verified=False)
        with self.assertRaises(ValueError):
            gate.ingest_receipt(bad)


class TestRetryDedup(unittest.TestCase):
    def test_retry_no_dup(self):
        gate = ConversationAbstentionGate(now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report(status="disqualified"))
        gate.process_turn("t1", "msg")
        r2 = gate.process_turn("t1", "msg")
        self.assertEqual(r2["action"], "deduplicated")
        self.assertEqual(gate.tool_call_count, 0)
        self.assertEqual(len(gate.turns), 1)

    def test_retry_does_not_emit_second_tool_call(self):
        calls = []
        gate = ConversationAbstentionGate(now_fn=lambda: 1000.0)
        gate.ingest_m01(_m01_report())
        gate.process_turn("t1", "msg", tool_fn=lambda m: calls.append(m) or {"ok": True})
        r2 = gate.process_turn("t1", "msg", tool_fn=lambda m: calls.append(m) or {"ok": True})
        self.assertEqual(r2["action"], "deduplicated")
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(gate.turns), 1)


if __name__ == "__main__":
    unittest.main()
