import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_scoped_tool_schema_drift_continuity_gate import (
    ContinuityGate, FieldSpec, GateDecision, ProvenanceRecord,
    REFUSAL_CODE, ToolSchema,
)


def _v1():
    return ToolSchema("search", "1.0.0",
                      (FieldSpec("query", "str"), FieldSpec("limit", "int", False)))


def _v2():
    return ToolSchema("search", "2.0.0",
                      (FieldSpec("query", "str"), FieldSpec("top_k", "int", False)))


def _v3_type_drift():
    return ToolSchema("search", "3.0.0",
                      (FieldSpec("query", "str"), FieldSpec("limit", "str", False)))


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = ContinuityGate()
        self.gate.register_schema(_v1())

    def test_compatible_paraphrase_passes(self):
        d = self.gate.check("search", "c1", "1.0.0", {"query": "hello"})
        self.assertTrue(d.passed)
        self.assertIsNone(d.refusal_code)

    def test_optional_field_present_passes(self):
        d = self.gate.check("search", "c2", "1.0.0", {"query": "x", "limit": 5})
        self.assertTrue(d.passed)


class TestBoundary(unittest.TestCase):
    def setUp(self):
        self.gate = ContinuityGate()
        self.gate.register_schema(_v1())

    def test_missing_required_rejected(self):
        d = self.gate.check("search", "c3", "1.0.0", {"limit": 10})
        self.assertFalse(d.passed)
        self.assertEqual(d.refusal_code, REFUSAL_CODE)

    def test_empty_schema_passes(self):
        g = ContinuityGate()
        g.register_schema(ToolSchema("noop", "1.0.0", ()))
        self.assertTrue(g.check("noop", "c4", "1.0.0", {}).passed)

    def test_unknown_type_name_fail_closed(self):
        g = ContinuityGate()
        g.register_schema(ToolSchema("t", "1.0.0", (FieldSpec("x", "unknown_type"),)))
        d = g.check("t", "u1", "1.0.0", {"x": "anything"})
        self.assertFalse(d.passed)
        self.assertIn("Unknown type", d.detail)


class TestSchemaDrift(unittest.TestCase):
    def setUp(self):
        self.gate = ContinuityGate()
        self.gate.register_schema(_v2())

    def test_stale_version_rejected(self):
        d = self.gate.check("search", "c5", "1.0.0", {"query": "hi"})
        self.assertFalse(d.passed)
        self.assertEqual(d.refusal_code, REFUSAL_CODE)

    def test_coercion_unknown_field_rejected(self):
        d = self.gate.check("search", "c6", "2.0.0", {"query": "hi", "limit": 3})
        self.assertFalse(d.passed)
        self.assertIn("limit", d.detail)


class TestTypeDrift(unittest.TestCase):
    def setUp(self):
        self.gate = ContinuityGate()
        self.gate.register_schema(_v3_type_drift())

    def test_int_for_str_rejected(self):
        d = self.gate.check("search", "td1", "3.0.0", {"query": "x", "limit": 99})
        self.assertFalse(d.passed)
        self.assertIn("Type drift", d.detail)

    def test_bool_for_int_rejected(self):
        g = ContinuityGate()
        g.register_schema(_v1())
        d = g.check("search", "td2", "1.0.0", {"query": "x", "limit": True})
        self.assertFalse(d.passed)

    def test_float_for_int_rejected(self):
        g = ContinuityGate()
        g.register_schema(_v1())
        d = g.check("search", "td3", "1.0.0", {"query": "x", "limit": 3.14})
        self.assertFalse(d.passed)


class TestRejectStale(unittest.TestCase):
    def setUp(self):
        self.gate = ContinuityGate()
        self.gate.register_schema(_v1())
        rec = ProvenanceRecord("p1", "search", "1.0.0", "fp1", {"query": "orig"})
        self.gate.record_provenance(rec)

    def test_reject_stale_returns_decision(self):
        decision, snap = self.gate.reject_stale("p1")
        self.assertFalse(decision.passed)
        self.assertEqual(decision.refusal_code, REFUSAL_CODE)
        self.assertIsNotNone(snap)

    def test_reject_stale_marks_status(self):
        _, snap = self.gate.reject_stale("p1")
        self.assertEqual(snap.status, "rejected_stale")

    def test_reject_stale_preserves_args(self):
        _, snap = self.gate.reject_stale("p1")
        self.assertEqual(snap.original_args["query"], "orig")

    def test_unknown_call_returns_decision(self):
        decision, snap = self.gate.reject_stale("nope")
        self.assertFalse(decision.passed)
        self.assertIsNone(snap)

    def test_no_mutation_after_reject(self):
        self.gate.reject_stale("p1")
        rec = self.gate.get_provenance("p1")
        self.assertEqual(rec.original_args["query"], "orig")
        self.assertEqual(rec.status, "rejected_stale")


class TestAdversarial(unittest.TestCase):
    def test_unregistered_tool(self):
        g = ContinuityGate()
        d = g.check("ghost", "x", "1.0.0", {"a": 1})
        self.assertEqual(d.refusal_code, "SCHEMA_NOT_FOUND")

    def test_cross_version_drift_full(self):
        g = ContinuityGate()
        g.register_schema(_v1())
        self.assertTrue(g.check("search", "v1", "1.0.0", {"query": "hi", "limit": 5}).passed)
        g.register_schema(_v3_type_drift())
        d = g.check("search", "v3", "3.0.0", {"query": "hi", "limit": 5})
        self.assertFalse(d.passed)
        self.assertIn("Type drift", d.detail)

    def test_provenance_independent(self):
        g = ContinuityGate()
        g.register_schema(_v1())
        g.record_provenance(ProvenanceRecord("p", "search", "1.0.0", "fp", {"q": "v"}))
        rec = g.get_provenance("p")
        rec.original_args["q"] = "MUT"
        _, snap = g.reject_stale("p")
        self.assertEqual(snap.original_args["q"], "v")


if __name__ == "__main__":
    unittest.main()
