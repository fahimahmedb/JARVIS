#!/usr/bin/env python3
"""F24 DEV: pinned native SQLite capture -> encrypted transfer -> quarantine restore.

Synthetic three non-store DBs only. Independent fixture generation/rows,
native SQLite snapshots, existing GnuPG envelope, fresh quarantine.
No production key lifecycle, runtime authority, activation, or real project.
"""
import argparse
import contextlib
import hashlib
from pathlib import Path
import secrets
import subprocess
import tempfile

import m06_f24_snapshot_dev as capture
import m06_f24_strict_patch as patch
import m06_f24_sqlite_dev as db
import m06_f24_encrypted_dev as encrypted


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    source = parser.parse_args().source
    original = capture.read_pinned(source, "backup.py")
    atomic = capture.read_pinned(source, "backup_atomic.py")
    candidate = patch.patch_text(original.decode("utf-8")).encode()
    assert capture.blob(candidate) == "f3d76b118907af80e427699ca6731ec20fc03023"
    scope = capture.make_scope(candidate, atomic)
    native_copy, native_restore, integrity = db.native_parts(source)
    scope["_snapshot_db"] = native_copy
    scope["is_zeroed_sqlite_file"] = lambda path: not any(path.read_bytes())
    with tempfile.TemporaryDirectory(prefix="m06-db-enc-") as tmp, contextlib.ExitStack() as stack:
        root = Path(tmp)
        home = root / "synthetic-source"
        home.mkdir()
        (home / "auth.json").write_bytes(b"synthetic-excluded-marker")
        connections = db.seed(home, stack)
        db.write_epoch(connections, 1)
        assert all(Path(str(home / rel) + "-wal").stat().st_size > 32 for rel in db.DBS)
        sid = db.capture_checked(scope, home, "baseline", 1, integrity)
        assert sid
        snapshot = home / "state-snapshots" / sid
        assert db.check_group(snapshot, 1, integrity)
        expected = capture.inventory(snapshot)
        assert set(expected) == set(db.DBS) | {"manifest.json"}
        gpg_home = root / "gpg"
        gpg_home.mkdir(mode=0o700)
        key = secrets.token_urlsafe(32).encode()
        try:
            ciphertext = encrypted.seal(snapshot, expected, key, gpg_home)
            assert b"SQLite format 3" not in ciphertext
            archive = root / "backup.gpg"
            archive.write_bytes(ciphertext)
            archive.chmod(0o600)
            archive_hash = hashlib.sha256(ciphertext).hexdigest()
            print("ENCRYPTED_ARCHIVE", len(ciphertext), archive_hash, flush=True)
            for case in ("nominal", "tampered", "wrong_key", "stale_expected_generation"):
                transfer = root / ("transfer-" + case)
                target = root / ("quarantine-" + case)
                data = archive.read_bytes()
                secret = key
                if case == "tampered":
                    data = data[:-12] + bytes([data[-12] ^ 1]) + data[-11:]
                if case == "wrong_key":
                    secret = secrets.token_urlsafe(32).encode()
                try:
                    opened = encrypted.open_bundle(data, expected, secret, gpg_home, transfer)
                except encrypted.Refused:
                    assert case in ("tampered", "wrong_key")
                    assert not transfer.exists() and not target.exists()
                    print("ENCRYPTED_DB_ROUNDTRIP", case, "REFUSED_PRE_RESTORE PASS", flush=True)
                    continue
                assert opened and case in ("nominal", "stale_expected_generation")
                assert capture.inventory(transfer) == expected
                result = db.recover(transfer, target, expected,
                                    2 if case == "stale_expected_generation" else 1,
                                    integrity, native_restore)
                if case == "nominal":
                    assert result is True and db.check_group(target, 1, integrity)
                    assert not (target / "auth.json").exists()
                    assert set(capture.inventory(target)) == set(db.DBS)
                else:
                    assert result is False and not target.exists()
                assert capture.inventory(snapshot) == expected
                assert hashlib.sha256(archive.read_bytes()).hexdigest() == archive_hash
                assert (home / "auth.json").read_bytes() == b"synthetic-excluded-marker"
                print("ENCRYPTED_DB_ROUNDTRIP", case, "restore", result, "PASS", flush=True)
            print("PASS_F24_SQLITE_ENCRYPTED_ROUNDTRIP=4/4", flush=True)
        finally:
            result = subprocess.run([encrypted.GPGCONF, "--homedir", str(gpg_home),
                                     "--kill", "gpg-agent"], capture_output=True,
                                    timeout=5, check=False)
            print("OWN_GPG_AGENT_CLEANUP_EXIT", result.returncode, flush=True)
            assert result.returncode == 0


if __name__ == "__main__":
    main()
