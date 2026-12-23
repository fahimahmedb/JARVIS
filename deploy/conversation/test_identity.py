import socket
import unittest
import chat


class IdentityTests(unittest.TestCase):
    def test_simulator_cannot_claim_qwen_by_name(self):
        first, second = socket.socketpair()
        with first, second:
            record = chat.model_record(chat.observe_peer(first), chat.MODEL)
        self.assertIsNone(record["model"])
        self.assertNotIn("expected_model_sha256", record)

    def test_disagreeing_alias(self):
        self.assertIsNone(chat.model_record(True, "TEST-ONLY")["model"])

    def test_observed_is_not_an_independent_attestation(self):
        record = chat.model_record(True, chat.MODEL)
        self.assertEqual(record["model_evidence"], "local_peer_and_mapped_file")
        self.assertNotIn("model_sha256", record)
