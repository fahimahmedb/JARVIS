import sys, pathlib, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from v27_m02_m04_corroborated_grounding_handoff_gate import (
    CorroboratedGroundingGate, GroundingSource, HandoffRequest,
    CorroborationEvidence, process_handoff, get_default_gate,
    content_hash, M02GroundingPipeline, M04Consumer,
)


class TestNominal(unittest.TestCase):
    def setUp(self):
        self.gate = CorroboratedGroundingGate()

    def test_two_agreeing_accepted(self):
        req = HandoffRequest("a.py", [GroundingSource("s1", "h"), GroundingSource("s2", "h")])
        ev = self.gate.evaluate(req)
        self.assertTrue(ev.accepted)
        self.assertEqual(ev.reason, "corroborated")

    def test_three_two_agree(self):
        req = HandoffRequest("e.py", [GroundingSource("s1","h1"),GroundingSource("s2","h1"),GroundingSource("s3","h2")])
        ev = self.gate.evaluate(req)
        self.assertTrue(ev.accepted)
        self.assertEqual(ev.source_count, 3)

    def test_largest_group(self):
        req = HandoffRequest("m.py",[GroundingSource("s1","h1"),GroundingSource("s2","h1"),GroundingSource("s3","h2"),GroundingSource("s4","h2"),GroundingSource("s5","h2")])
        ev = self.gate.evaluate(req)
        self.assertEqual(ev.corroborated_sources, ["s3","s4","s5"])

    def test_content_hash_util(self):
        self.assertEqual(len(content_hash(b"hello")), 64)


class TestBoundary(unittest.TestCase):
    def test_zero_confidence_ok(self):
        gate = CorroboratedGroundingGate(min_confidence=0.0)
        req = HandoffRequest("z.py",[GroundingSource("s1","h",0.0),GroundingSource("s2","h",0.0)])
        self.assertTrue(gate.evaluate(req).accepted)

    def test_one_confidence_ok(self):
        gate = CorroboratedGroundingGate(min_confidence=1.0)
        req = HandoffRequest("o.py",[GroundingSource("s1","h",1.0),GroundingSource("s2","h",1.0)])
        self.assertTrue(gate.evaluate(req).accepted)

    def test_min_conf_blocks(self):
        gate = CorroboratedGroundingGate(min_confidence=0.5)
        req = HandoffRequest("low.py",[GroundingSource("s1","h",0.3),GroundingSource("s2","h",0.4)])
        self.assertEqual(gate.evaluate(req).reason, "below_min_confidence")

    def test_dup_source_id_single(self):
        req = HandoffRequest("d.py",[GroundingSource("s1","hx"),GroundingSource("s1","hx")])
        self.assertEqual(CorroboratedGroundingGate().evaluate(req).reason, "single_source_only")


class TestNegative(unittest.TestCase):
    def setUp(self):
        self.gate = CorroboratedGroundingGate()

    def test_no_sources(self):
        self.assertEqual(self.gate.evaluate(HandoffRequest("x.py",[])).reason, "no_sources_provided")

    def test_single_source(self):
        self.assertEqual(self.gate.evaluate(HandoffRequest("b.py",[GroundingSource("s1","h")])).reason, "single_source_only")

    def test_contradictory(self):
        req = HandoffRequest("d.py",[GroundingSource("s1","ha"),GroundingSource("s2","hb")])
        self.assertEqual(self.gate.evaluate(req).reason, "contradictory_sources")

    def test_empty_hash_raises(self):
        with self.assertRaises(ValueError):
            GroundingSource("s1", "")

    def test_bool_conf_raises(self):
        with self.assertRaises(ValueError):
            GroundingSource("s1", "h", True)


class TestM04FilePathBinding(unittest.TestCase):
    """M04Consumer must reject evidence whose file_path mismatches the request."""

    def test_mismatched_evidence_rejected(self):
        m04 = M04Consumer()
        req = HandoffRequest("real.py",[GroundingSource("a","h"),GroundingSource("b","h")])
        bad_ev = CorroborationEvidence(file_path="other.py", accepted=True, reason="corroborated")
        self.assertFalse(m04.accept(req, bad_ev))
        self.assertEqual(m04.rejected, ["real.py"])
        self.assertEqual(m04.consumed, [])

    def test_matching_evidence_accepted(self):
        m04 = M04Consumer()
        req = HandoffRequest("real.py",[GroundingSource("a","h"),GroundingSource("b","h")])
        good_ev = CorroborationEvidence(file_path="real.py", accepted=True, reason="corroborated")
        self.assertTrue(m04.accept(req, good_ev))
        self.assertEqual(m04.consumed, ["real.py"])


class TestIntegrationWiring(unittest.TestCase):
    """Full M02->gate->M04 wiring: pipeline feeds consumer, consumer binds path."""

    def test_m02_submits_m04_accepts(self):
        gate = CorroboratedGroundingGate()
        m02 = M02GroundingPipeline(gate)
        m04 = M04Consumer()
        req = HandoffRequest("good.py",[GroundingSource("a","h1"),GroundingSource("b","h1")])
        ev = m02.submit(req)
        self.assertTrue(ev.accepted)
        self.assertTrue(m04.accept(req, ev))
        self.assertEqual(m04.consumed, ["good.py"])

    def test_m02_submits_m04_refuses_single(self):
        gate = CorroboratedGroundingGate()
        m02 = M02GroundingPipeline(gate)
        m04 = M04Consumer()
        req = HandoffRequest("bad.py",[GroundingSource("only","h")])
        ev = m02.submit(req)
        self.assertFalse(ev.accepted)
        self.assertFalse(m04.accept(req, ev))
        self.assertEqual(m04.rejected, ["bad.py"])

    def test_regression_naive_accepts_gate_rejects(self):
        req = HandoffRequest("r.py",[GroundingSource("s1","only")])
        self.assertTrue(bool(req.sources))  # naive accepts
        gate = CorroboratedGroundingGate()
        m02 = M02GroundingPipeline(gate)
        m04 = M04Consumer()
        ev = m02.submit(req)
        self.assertFalse(ev.accepted)  # gate rejects
        self.assertFalse(m04.accept(req, ev))

    def test_module_process_handoff(self):
        req = HandoffRequest("int.py",[GroundingSource("x","hx"),GroundingSource("y","hx")])
        self.assertTrue(process_handoff(req).accepted)

    def test_default_gate_singleton(self):
        self.assertIs(get_default_gate(), get_default_gate())


if __name__ == "__main__":
    unittest.main()
