from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from client_witness import WitnessError
from native_tool_evidence import observe_admitted_tool_cycle, read_server_log
from server_identity import LiveIdentity
from test_server_generation_witness import example

class Combined(unittest.TestCase):
    def setUp(self):
        self.p = SimpleNamespace(pid=45)
        shape = Path("/fixture")
        self.identity = LiveIdentity(45, shape/"exe", shape/"model", shape/"sock", (), (), ())
        self.reply = {"wire_sha256": [["a", "b"], ["c","d"]], "tool_calls": 1}
        self.server = b"start\n" + example(0) + example(1)
        self.trace = []

    def observe(self, peers=None, preflight=b"start\n", after=None):
        def fake_native(agent_class, registry, witness):
            self.trace.append("native")
            self.assertIs(witness.transport.identity, self.identity)
            self.assertIs(witness.transport.process, self.p)
            return self.reply
        if after is None: after = self.server
        with patch("native_tool_evidence.LiveIdentity.same_process", return_value={"attested": True}) as identity, \
             patch("native_tool_evidence.read_server_log", side_effect=[preflight, after]), \
             patch("native_tool_evidence.IdentifiedFixtureTransport.verified_pairs", return_value=self.reply["wire_sha256"] if peers is None else peers), \
             patch("native_tool_evidence.run_tool_fixture", side_effect=fake_native):
            result = observe_admitted_tool_cycle(self.p, self.identity, object, object(), "/fixture/log")
            self.assertEqual(identity.call_count, 2)
            return result
    
    def test_components_linked_without_promotion(self):
        report = self.observe()
        self.assertEqual(report["server"]["completed_tasks"], 2)
        self.assertEqual(self.trace, ["native"])
        self.assertEqual(report["scope"], "tool canary evidence, cleanup pending")
        self.assertFalse(report["production_qualified"])
    
    def test_mismatch_unix_hash_rejected(self):
        with self.assertRaises(WitnessError): self.observe(peers=[["a","mismatch"],["c","d"]])
    
    def test_old_log_rejected_before_agent_runs(self):
        with self.assertRaises(WitnessError): self.observe(preflight=example())
        self.assertEqual(self.trace, [])
    
    def test_rotated_log_rejected(self):
        with self.assertRaises(WitnessError): self.observe(after=b"reset\n"+example(0)+example(1))
    
    def test_only_one_generation_rejected(self):
        with self.assertRaises(ValueError): self.observe(after=b"start\n"+example())
    
    def test_wrong_log_not_process_stdout_rejected(self):
        import os
        with tempfile.TemporaryDirectory() as td:
            path = Path(td).resolve()/"log"
            path.touch()
            with self.assertRaises(WitnessError):
                read_server_log(os.getpid(), path)
    
if __name__ == "__main__":
    unittest.main()
