#!/usr/bin/env python3
"""M06 integration DEV: M03 prepared synthetic board + M06 encrypted transfer.

Imports the exact existing M03 fixture, native excerpt and comparator.
No real project, resume authority, STOP mutation, or full Hermes import.
"""
import contextlib
import hashlib
from pathlib import Path
import secrets
import shutil
import subprocess

from test_restore_preflight import RestoreTests
from restore_preflight import inspect
import m06_f24_encrypted_dev as encrypted


def main():
    for case in ("clean", "interrupted", "missing_attachment", "post_transfer_tamper"):
        fixture = RestoreTests("test_wal_snapshot_clean_and_read_only")
        try:
            fixture.setUp()
            root = Path(fixture.tmp.name)
            prepared = root / "prepared-quarantine"
            prepared.mkdir()
            fixture.dst = prepared / "restored.db"
            fixture.dst_files = prepared / "restored-files"
            if case == "interrupted":
                fixture.db.execute("UPDATE tasks SET status='running', claim_lock='fixture', current_run_id=2, worker_pid=12 WHERE id='new'")
                fixture.db.execute("INSERT INTO task_runs(id,task_id,status,claim_lock,worker_pid) VALUES(2,'new','running','fixture',12)")
            fixture.transfer()
            before = {name: hashlib.sha256((prepared / name).read_bytes()).hexdigest()
                      for name in ("restored.db", "restored-files/done/proof.txt")}
            gpg_home = root / "gpg"
            gpg_home.mkdir(mode=0o700)
            key = secrets.token_urlsafe(32).encode()
            try:
                if case == "missing_attachment":
                    (fixture.dst_files / "done" / "proof.txt").unlink()
                    try:
                        encrypted.seal(prepared, before, key, gpg_home)
                    except encrypted.Refused:
                        print("M03_M06_HANDOFF", case, "REFUSED_BEFORE_ARCHIVE", flush=True)
                    else:
                        raise AssertionError("incomplete evidence accepted")
                    continue
                ciphertext = encrypted.seal(prepared, before, key, gpg_home)
                assert b"proof-A-0001" not in ciphertext
                # Simulated loss of our own synthetic prepared target; source retained.
                shutil.rmtree(prepared)
                assert not prepared.exists()
                assert encrypted.open_bundle(ciphertext, before, key, gpg_home, prepared)
                assert encrypted.read_snapshot(prepared, before)
                if case == "post_transfer_tamper":
                    (fixture.dst_files / "done" / "proof.txt").write_bytes(b"proof-B-0001")
                report = inspect(fixture.src, fixture.dst, fixture.src_files, fixture.dst_files)
                assert report["resume_authorized"] is False
                if case == "clean":
                    assert report["verdict"] == "CLEAR_COMPARISON_ONLY" and report["tasks"] == 4
                elif case == "interrupted":
                    assert report["verdict"] == "BLOCK" and report["reconcile_task_ids"] == ["new"]
                    assert fixture.db.execute("SELECT status FROM tasks WHERE id='new'").fetchone() == ("running",)
                else:
                    assert report["verdict"] == "BLOCK" and "ATTACHMENT_BYTES_CHANGED:1" in report["issues"]
                assert (fixture.src_files / "done" / "proof.txt").read_bytes() == b"proof-A-0001"
                print("M03_M06_HANDOFF", case, report, flush=True)
            finally:
                stopped = subprocess.run([encrypted.GPGCONF, "--homedir", str(gpg_home),
                                          "--kill", "gpg-agent"], capture_output=True,
                                         timeout=5, check=False)
                assert stopped.returncode == 0
                print("OWN_GPG_AGENT_CLEANUP", case, stopped.returncode, flush=True)
        finally:
            fixture.doCleanups()
    print("PASS_F24_M03_M06_HANDOFF=4/4", flush=True)


if __name__ == "__main__":
    main()
