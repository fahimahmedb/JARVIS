#!/usr/bin/env python3
"""F24 R3 DEV: encrypted historical snapshot and native M05 token boundary.

Uses the exact M05 auth fixture and M06 GnuPG envelope. Synthetic-only.
No real authentication store, listener, token persistence, STOP or admission.
"""
import argparse
import hashlib
from pathlib import Path
import secrets
import subprocess
import tempfile
from types import SimpleNamespace
import m05_native_auth_probe as auth
import m06_f24_encrypted_dev as enc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    source = auth.load_sources(SimpleNamespace(source=parser.parse_args().source, extracts=None))
    with tempfile.TemporaryDirectory(prefix="m06-r3-") as tmp:
        root = Path(tmp)
        live = root / "synthetic-authority"
        live.mkdir(mode=0o700)
        basic, _, _ = auth.native_modules(source, live)
        cls = basic["BasicAuthProvider"]
        password = secrets.token_urlsafe(24)
        hashed = basic["hash_password"](password)
        signing_key = secrets.token_bytes(32)
        backup_key = secrets.token_urlsafe(32).encode()

        def provider(key):
            return cls(username="fixture-owner", password_hash=hashed, secret=key, ttl_seconds=120)

        def login(p):
            return p.complete_password_login(username="fixture-owner", password=password)

        def denied(p, session):
            assert p.verify_session(access_token=session.access_token) is None
            try:
                p.refresh_session(refresh_token=session.refresh_token)
            except auth.RefreshExpiredError:
                return
            raise AssertionError("old refresh accepted")

        initial = provider(signing_key)
        earlier = login(initial)
        initial.revoke_session(refresh_token=earlier.refresh_token)
        stale = login(initial)
        assert initial.verify_session(access_token=stale.access_token) is not None
        revoked = initial._revoked_path
        relative = revoked.relative_to(live).as_posix()
        before = revoked.read_bytes()
        snapshot = root / "old-snapshot"
        file = snapshot / relative
        file.parent.mkdir(parents=True)
        file.write_bytes(before)
        expected = {relative: hashlib.sha256(before).hexdigest()}
        ghome = root / "g"
        ghome.mkdir(mode=0o700)
        try:
            ciphertext = enc.seal(snapshot, expected, backup_key, ghome)
            assert before not in ciphertext
            initial.revoke_session(refresh_token=stale.refresh_token)
            current = revoked.read_bytes()
            assert current != before
            denied(provider(signing_key), stale)
            print("R3_REVOCATION current_authority_denies_old_session PASS", flush=True)

            restored = root / "quarantine"
            assert enc.open_bundle(ciphertext, expected, backup_key, ghome, restored)
            assert (restored / relative).read_bytes() == before and revoked.read_bytes() == current
            assert set(p.relative_to(restored).as_posix() for p in restored.rglob("*") if p.is_file()) == {relative}
            print("R3_REVOCATION encrypted_snapshot_restore_no_current_mutation PASS", flush=True)

            # Counterexample is isolated in quarantine; never overwrite current revocations.
            historical, _, _ = auth.native_modules(source, restored)
            def from_restored(key):
                return historical["BasicAuthProvider"](username="fixture-owner", password_hash=hashed,
                                                        secret=key, ttl_seconds=120)
            old_provider = from_restored(signing_key)
            assert old_provider.verify_session(access_token=stale.access_token) is not None
            assert old_provider.refresh_session(refresh_token=stale.refresh_token).access_token
            print("R3_REVOCATION COUNTEREXAMPLE restored_history_plus_old_key_readmits PASS", flush=True)

            # Reuse actual provider signing-key boundary; fixture controller
            # creates a fresh key outside backup, not a second revocation registry.
            fresh_key = secrets.token_bytes(32)
            rotated = from_restored(fresh_key)
            denied(rotated, stale)
            denied(rotated, earlier)
            new = login(rotated)
            assert rotated.verify_session(access_token=new.access_token) is not None
            assert revoked.read_bytes() == current
            denied(provider(signing_key), stale)
            print("R3_REVOCATION fresh_external_key_denies_old_and_accepts_fresh PASS", flush=True)
            print("PASS_F24_M05_REVOCATION_HANDOFF_DEV=4/4", flush=True)
            print("RESUME_AUTHORIZED=FALSE LISTENER_STARTED=FALSE STOP_QUALIFIED=FALSE", flush=True)
        finally:
            p = subprocess.run([enc.GPGCONF, "--homedir", str(ghome), "--kill", "gpg-agent"],
                               capture_output=True, timeout=5, check=False)
            assert p.returncode == 0
            print("OWN_GPG_AGENT_CLEANUP_EXIT", p.returncode, flush=True)


if __name__ == "__main__":
    main()
