from pathlib import Path
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx
from client_witness import BASE, KEY, WitnessError
from verified_unix_transport import IdentifiedFixtureTransport, _CheckedConnection

class Peer(unittest.TestCase):
    def run_peer(self, pid):
        candidate = Mock()
        candidate.getsockopt.return_value = struct.pack("3i", pid, 1001, 1001)
        with patch("verified_unix_transport.fingerprint", return_value=(99,)), \
                patch("verified_unix_transport.Path.lstat"), \
                patch("verified_unix_transport.socket.socket", return_value=candidate):
            conn = _CheckedConnection(Path("/some/fixture.sock"), 45, 1001, (99,), 5)
            if pid != 45:
                with self.assertRaises(WitnessError): conn.connect()
                candidate.close.assert_called_once()
                self.assertFalse(conn.peer_verified)
            else:
                conn.connect()
                self.assertTrue(conn.peer_verified)
                candidate.connect.assert_called_once_with("/some/fixture.sock")
                with self.assertRaises(WitnessError): conn.connect()
    
    def test_exact_peer(self): self.run_peer(45)
    def test_mismatch(self): self.run_peer(44)

class Wire(unittest.TestCase):
    def setUp(self):
        self.p = SimpleNamespace(pid=45, poll=lambda: None)
        self.identity = SimpleNamespace(pid=45, sock="/fixture/a", socket_identity=(111,))
        self.transport = IdentifiedFixtureTransport(self.identity, self.p, uid=1001)
        self.conn = Mock(peer_verified=True)
        self.conn.getresponse.return_value.getheaders.return_value = [("content-type","application/json")]
        self.conn.getresponse.return_value.getheader.return_value = "identity"
        self.conn.getresponse.return_value.read.return_value = b"{}"
        self.conn.getresponse.return_value.status = 200
        scope = patch("verified_unix_transport._CheckedConnection", return_value=self.conn)
        self.open = scope.start()
        self.addCleanup(scope.stop)
    
    def request(self, data=b'{}', url=BASE + "/chat/completions"):
        return self.transport.handle_request(httpx.Request("POST", url, content=data,
                      headers={"Authorization":"Bearer " + KEY}))
    
    def test_two_replies(self):
        self.request(b'{"step":1}')
        self.request(b'{"step":2}')
        pairs = self.transport.verified_pairs()
        self.assertNotEqual(pairs[0][0], pairs[1][0])
        self.assertEqual(self.conn.close.call_count, 2)
        self.assertEqual(self.open.call_count, 2)
    
    def test_unsigned_peer_not_accepted(self):
        self.conn.peer_verified = False
        with self.assertRaises(WitnessError): self.request()
        with self.assertRaises(WitnessError): self.transport.verified_pairs()
    
    def test_no_external_destination(self):
        with self.assertRaises(WitnessError): self.request(url="https://else.invalid/v1/chat/completions")
        self.open.assert_not_called()
    
    def test_refuse_third_even_after_pass(self):
        self.request()
        self.request()
        with self.assertRaises(WitnessError): self.request()
        with self.assertRaises(WitnessError): self.transport.verified_pairs()
        self.assertEqual(self.open.call_count,2)
    
    def test_reject_process_exit(self):
        self.p.poll = lambda: 0
        with self.assertRaises(WitnessError): self.request()
        self.open.assert_not_called()
    
    def test_no_partial_pairs(self):
        self.request()
        with self.assertRaises(WitnessError): self.transport.verified_pairs()
    
    def test_size_cap(self):
        with self.assertRaises(WitnessError): self.request(b"z"*((256 << 10)+1))
        self.open.assert_not_called()

if __name__ == "__main__":
    unittest.main()
