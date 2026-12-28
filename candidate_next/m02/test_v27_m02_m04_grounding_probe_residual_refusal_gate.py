import sys
import pathlib
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "m04"))

from v27_m02_m04_grounding_probe_residual_refusal_gate import (
    compute_receipt_digest, gate_handoff, grounding_citation_count, connect_turn,
)
from civil_allocation_residual import PhaseAllocation


def _receipt(points, family="alpha"):
    return {"receipt_id": "use:{}:l1".format(family), "phase": "use", "family": family,
            "epoch": 1, "build": "b1", "seq": 0, "lesson_tid": "l1", "program": "p",
            "model_calls": 0, "control": None,
            "points": [{"x": x, "y": y, "tid": t, "lesson": "l1", "program": "p", "model_calls": 0} for x, y, t in points],
            "retirement": {"tid": "r1", "retired": True, "absent_verified": True, "model_calls": 0}}


class TestCitation(unittest.TestCase):
    def test_two(self):
        self.assertEqual(grounding_citation_count(_receipt([(1,2,"t1"),(3,4,"t2")])), 2)
    def test_zero(self):
        self.assertEqual(grounding_citation_count(_receipt([])), 0)
    def test_no_tid(self):
        r = _receipt([]); r["points"] = [{"x":1,"y":2}]
        self.assertEqual(grounding_citation_count(r), 0)


class TestGateRefusal(unittest.TestCase):
    def test_zero_citation_refuses(self):
        t = gate_handoff(_receipt([]))
        self.assertFalse(t.allowed)
        self.assertEqual(t.reason, "ZERO_CITATION_GROUNDING_PROBE")
        self.assertEqual(t.m04_allocations, ())
        self.assertEqual(t.m04_remainder, 0)

    def test_digest_mismatch_blocks(self):
        r = _receipt([(1,2,"t1")])
        t = gate_handoff(r, expected_digest="0"*16)
        self.assertFalse(t.allowed)
        self.assertEqual(t.reason, "DIGEST_MISMATCH")
        self.assertEqual(t.m04_allocations, ())
        self.assertEqual(t.m04_remainder, 0)


class TestGateAllow(unittest.TestCase):
    def test_grounded_consumes_m04(self):
        r = _receipt([(1,2,"t1"),(3,4,"t2"),(5,6,"t3")])
        t = gate_handoff(r)
        self.assertTrue(t.allowed)
        self.assertEqual(t.reason, "GROUNDED")
        self.assertEqual(len(t.m04_allocations), 1)
        self.assertIsInstance(t.m04_allocations[0], PhaseAllocation)
        self.assertEqual(t.m04_allocations[0].allocated_units, 3)
        self.assertEqual(t.m04_remainder, 0)

    def test_digest_match(self):
        r = _receipt([(1,2,"t1")])
        d = compute_receipt_digest(r)
        t = gate_handoff(r, expected_digest=d)
        self.assertTrue(t.allowed)

    def test_single_citation(self):
        r = _receipt([(1,2,"t1")])
        t = gate_handoff(r)
        self.assertTrue(t.allowed)
        self.assertEqual(t.m04_allocations[0].allocated_units, 1)


class TestConnectTurn(unittest.TestCase):
    def test_trace_fields(self):
        r = _receipt([(1,2,"t1")])
        t = connect_turn(r)
        self.assertEqual(t.citation_count, 1)
        self.assertTrue(t.m02_receipt_digest)
        self.assertTrue(t.allowed)

    def test_zero_refuses(self):
        t = connect_turn(_receipt([]))
        self.assertFalse(t.allowed)
        self.assertEqual(t.citation_count, 0)
        self.assertEqual(t.m04_allocations, ())


class TestAdversarial(unittest.TestCase):
    def test_missing_points_key(self):
        r = {"receipt_id": "x", "phase": "train"}
        t = gate_handoff(r)
        self.assertFalse(t.allowed)
        self.assertEqual(t.reason, "ZERO_CITATION_GROUNDING_PROBE")

    def test_mismatch_no_residual_write(self):
        r = _receipt([(1,2,"a"),(3,4,"b")])
        t = gate_handoff(r, expected_digest="deadbeefdeadbeef")
        self.assertFalse(t.allowed)
        self.assertEqual(len(t.m04_allocations), 0)

    def test_trace_id_is_digest(self):
        r = _receipt([(1,2,"t1")])
        t = connect_turn(r)
        self.assertEqual(t.trace_id, t.m02_receipt_digest)


if __name__ == "__main__":
    unittest.main()
