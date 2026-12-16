"""Source-derived reproduction of Hermes BasicAuthProvider revocation durability.

This is deliberately not a full Hermes import or runtime test. It transcribes the
pinned source's HMAC binding, token envelope, process-local unsaved store, and
revocation merge/write control flow into a stdlib-only isolated harness.
"""
import base64
import hashlib
import hmac
import json
import os
import platform
import sys
import tempfile
from pathlib import Path

NOW = 1_800_000_000
REFRESH_TTL = 30 * 24 * 60 * 60
TTL = 12 * 60 * 60


class UnsavedStore:
    def __init__(self):
        self.entries = {}

    def snapshot(self, now):
        self.entries = {sid: exp for sid, exp in self.entries.items() if exp > now}
        return dict(self.entries)

    def record(self, entries, now):
        self.entries = {sid: exp for sid, exp in self.entries.items() if exp > now}
        for sid, exp in entries.items():
            if exp > now and exp > self.entries.get(sid, 0):
                self.entries[sid] = exp

    def discard_persisted(self, written):
        for sid, written_exp in written.items():
            if self.entries.get(sid, 0) <= written_exp:
                self.entries.pop(sid, None)


process_stores = {}


def process_unsaved(home_key):
    if home_key not in process_stores:
        process_stores[home_key] = UnsavedStore()
    return process_stores[home_key]


def sign(payload, secret):
    raw = json.dumps(payload, separators=(",", ":")).encode()
    sig = hmac.new(secret, raw, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(raw + sig).decode()


def unsign(token, secret, kind):
    try:
        blob = base64.urlsafe_b64decode(token.encode())
        if len(blob) <= 32:
            return None
        raw, sig = blob[:-32], blob[-32:]
        expected = hmac.new(secret, raw, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected):
            return None
        payload = json.loads(raw)
    except Exception:
        return None
    if payload.get("kind") != kind or payload.get("exp", 0) <= NOW:
        return None
    return payload


def read_json_or_empty(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}


def atomic_json_write(path, data, mode=0o600):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".tmp")
    tmp.write_text(json.dumps(data))
    os.chmod(tmp, mode)
    os.replace(tmp, path)


class Provider:
    def __init__(
        self,
        path,
        *,
        secret,
        username="admin",
        password_hash="stable-hash",
        credential_id="stable-password",
    ):
        binding = b"\0".join(
            (
                b"hermes-dashboard-basic-session",
                username.encode(),
                (credential_id or password_hash).encode(),
            )
        )
        self.secret = hmac.new(secret, binding, hashlib.sha256).digest()
        self.path = Path(path)
        self.revoked = {}
        self.unsaved = process_unsaved("same-hermes-home")

    def mint(self, sid):
        claims = {"sub": "admin", "jti": "jti-fixed", "sid": sid}
        return (
            sign({**claims, "kind": "access", "exp": NOW + TTL}, self.secret),
            sign({**claims, "kind": "refresh", "exp": NOW + REFRESH_TTL}, self.secret),
        )

    def _load_revoked(self):
        stored = read_json_or_empty(self.path)
        self.revoked.update(
            {str(k): v for k, v in stored.items() if isinstance(v, int)}
        )
        for sid, exp in self.unsaved.snapshot(NOW).items():
            if exp > self.revoked.get(sid, 0):
                self.revoked[sid] = exp

    def _revoke(self, payload, writer=atomic_json_write):
        if payload is None or not payload.get("sid"):
            return
        now = NOW
        self._load_revoked()
        self.revoked = {
            sid: exp for sid, exp in self.revoked.items() if exp > now
        }
        self.revoked[str(payload["sid"])] = now + max(TTL, REFRESH_TTL)
        snapshot = dict(self.revoked)
        try:
            writer(self.path, snapshot, mode=0o600)
        except OSError:
            self.unsaved.record(snapshot, now)
        else:
            self.unsaved.discard_persisted(snapshot)

    def revoke_session(self, token, writer=atomic_json_write):
        self._revoke(unsign(token, self.secret, "refresh"), writer)

    def revoke_access_session(self, token, writer=atomic_json_write):
        self._revoke(unsign(token, self.secret, "access"), writer)

    def verify_access(self, token):
        payload = unsign(token, self.secret, "access")
        if payload is None:
            return False
        self._load_revoked()
        return self.revoked.get(str(payload.get("sid")), 0) <= NOW

    def refresh_allowed(self, token):
        payload = unsign(token, self.secret, "refresh")
        if payload is None:
            return False
        self._load_revoked()
        return self.revoked.get(str(payload.get("sid")), 0) <= NOW


def main():
    stable_secret = b"stable-signing-secret-material-32b"
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "failed" / "dashboard_auth" / "basic-revoked-sessions.json"
        global process_stores
        process_stores = {}
        p1 = Provider(path, secret=stable_secret)
        at, rt = p1.mint("sid-fail-both")
        failed_writes = []

        def fail_write(*args, **kwargs):
            failed_writes.append(1)
            raise OSError("simulated persistent read-only/full disk")

        # auth_logout invokes both Basic revoke methods. Both writes fail here.
        p1.revoke_session(rt, fail_write)
        p1.revoke_access_session(at, fail_write)
        assert len(failed_writes) == 2 and not path.exists()
        assert not p1.verify_access(at) and not p1.refresh_allowed(rt)

        # A new process loses the module-level unsaved store; stable key/credential remain.
        process_stores = {}
        p2 = Provider(path, secret=stable_secret)
        assert p2.secret == p1.secret
        assert p2.verify_access(at) and p2.refresh_allowed(rt)

        # Counterexample/control: one failed write followed by one successful write persists.
        path2 = Path(td) / "control" / "dashboard_auth" / "basic-revoked-sessions.json"
        process_stores = {}
        p3 = Provider(path2, secret=stable_secret)
        at2, rt2 = p3.mint("sid-first-fail-second-success")
        calls = [0]

        def fail_once_then_write(path, data, mode=0o600):
            calls[0] += 1
            if calls[0] == 1:
                raise OSError("first write fails")
            atomic_json_write(path, data, mode=mode)

        p3.revoke_session(rt2, fail_once_then_write)
        p3.revoke_access_session(at2, fail_once_then_write)
        assert calls[0] == 2 and path2.exists()
        process_stores = {}
        p4 = Provider(path2, secret=stable_secret)
        assert not p4.verify_access(at2) and not p4.refresh_allowed(rt2)

    print(
        {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "scenario_both_writes_fail": "ACCESS_AND_REFRESH_ACCEPTED_AFTER_RESTART",
            "scenario_first_fails_second_succeeds": "ACCESS_AND_REFRESH_DENIED_AFTER_RESTART",
            "assertions": 10,
            "scope": "source-derived harness; not full Hermes package or runtime",
        }
    )


if __name__ == "__main__":
    main()
