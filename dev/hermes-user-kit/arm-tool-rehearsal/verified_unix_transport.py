"""HTTPX transport whose actual request socket proves the caller-owned Unix peer.

DEV only, independent fixture, fixed URL; no retries, network fallback, or external
traffic. Combine its returned observations with ToolTurnWitness and server timings.
"""
import hashlib
import http.client
import json
from pathlib import Path
import socket
import struct
import threading

import httpx

from client_witness import BASE, KEY, MAX_REPLY, WitnessError, require
from server_identity import fingerprint

MAX_REQUEST_BYTES = 256 << 10

class _CheckedConnection(http.client.HTTPConnection):
    def __init__(self, path, pid, uid, identity, timeout):
        super().__init__("jarvis.invalid", timeout=timeout)
        self.path, self.pid, self.uid, self.identity = Path(path), pid, uid, identity
        self.peer_verified = False

    def connect(self):
        require(not self.peer_verified, "unexpected reconnect")
        require(fingerprint(self.path.lstat()) == self.identity, "fixture socket changed")
        candidate = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            candidate.settimeout(self.timeout)
            candidate.connect(str(self.path))
            peer = struct.unpack("3i", candidate.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
            require(peer[:2] == (self.pid, self.uid) and
                    fingerprint(self.path.lstat()) == self.identity, "request connected to another peer")
        except BaseException:
            candidate.close()
            raise
        self.peer_verified = True
        self.sock = candidate

class IdentifiedFixtureTransport(httpx.BaseTransport):
    """Pinned identity supplied by LiveIdentity; caller must also recheck after the final request."""
    def __init__(self, identity, process, uid, count=2, timeout=115):
        require(type(count) is int and count in (1, 2), "invalid wire limit")
        require(type(timeout) in (int, float) and 0 < timeout <= 195, "invalid response deadline")
        self.identity, self.process, self.uid, self.count = identity, process, uid, count
        self.timeout = timeout
        self.attempted = 0
        self.entries = []
        self.pending = False
        self.invalid = False
        self.lock = threading.Lock()

    def handle_request(self, request):
        with self.lock:
            self.attempted += 1
            if self.pending or self.invalid or self.attempted > self.count:
                self.invalid = True
                raise WitnessError("unexpected actual wire request")
            self.pending = True
        conn = None
        try:
            require(self.process.pid == self.identity.pid and self.process.poll() is None, "pinned process unavailable")
            require(str(request.url) == BASE + "/chat/completions" and request.method == "POST",
                    "unexpected wire target")
            require(request.headers.get("authorization") == "Bearer " + KEY, "unknown credential")
            raw = request.read()
            require(len(raw) <= MAX_REQUEST_BYTES, "fixture request too large")
            conn = _CheckedConnection(self.identity.sock, self.identity.pid, self.uid,
                                      self.identity.socket_identity, self.timeout)
            conn.request("POST", "/v1/chat/completions", body=raw, headers={
                "Authorization": "Bearer " + KEY, "Accept-Encoding": "identity",
                "Content-Type": "application/json", "Connection": "close",
            })
            require(conn.peer_verified, "no verified request socket")
            response = conn.getresponse()
            require(response.getheader("Content-Encoding", "identity") == "identity", "encoded reply not supported")
            reply = response.read(MAX_REPLY + 1)
            require(len(reply) <= MAX_REPLY, "fixture reply too large")
            with self.lock:
                require(not self.invalid, "concurrent request invalidated fixture")
                self.entries.append([hashlib.sha256(raw).hexdigest(), hashlib.sha256(reply).hexdigest()])
            try:
                payload=json.loads(reply)
                row=payload["choices"][0]
                msg=row["message"]
                reason=row["finish_reason"]
                evidence={"status":response.status,
                          "finish_reason":reason if reason in ("stop","tool_calls","length") else "other",
                          "native_tool_calls": len(msg["tool_calls"]) if type(msg.get("tool_calls")) is list else 0,
                          "content_bytes":len(msg["content"].encode()) if type(msg.get("content")) is str else 0}
            except (ValueError,TypeError,KeyError,IndexError):
                evidence={"status":response.status,"shape":"not a normal completion"}
            print("REDACTED_REPLY " + json.dumps(evidence,sort_keys=True),flush=True)
            return httpx.Response(response.status, headers=response.getheaders(), content=reply)
        except BaseException:
            with self.lock:
                self.invalid = True
            raise
        finally:
            if conn is not None:
                conn.close()
            with self.lock:
                self.pending = False

    def verified_pairs(self):
        with self.lock:
            require(not self.pending and not self.invalid and self.attempted == self.count
                    and len(self.entries) == self.count, "missing proof for a request or unexpected repeat")
            return [x.copy() for x in self.entries]
