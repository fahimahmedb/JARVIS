#!/usr/bin/env python3
"""F24 R4 DEV: actual synthetic effect after encrypted board snapshot.

Reuse the current M03 comparator and native fixture transfer. The independent
target is a tiny disposable file, not a real external service. No dispatcher,
new receipt, retry, STOP mutation, or resume authority.
"""
import contextlib
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess

from test_restore_preflight import RestoreTests
from restore_preflight import inspect
import m06_f24_encrypted_dev as enc


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    fixture = RestoreTests("test_wal_snapshot_clean_and_read_only")
    try:
        fixture.setUp()
        root = Path(fixture.tmp.name)
        prepared = root / "prepared-quarantine"
        prepared.mkdir(mode=0o700)
        fixture.dst = prepared / "restored.db"
        fixture.dst_files = prepared / "restored-files"
        fixture.db.execute("UPDATE tasks SET idempotency_key='fixture-new-v1' WHERE id='new'")
        fixture.transfer()
        expected = {name: sha((prepared / name).read_bytes())
                    for name in ("restored.db", "restored-files/done/proof.txt")}
        ghome = root / "g"
        ghome.mkdir(mode=0o700)
        key = secrets.token_urlsafe(32).encode()
        try:
            archive = enc.seal(prepared, expected, key, ghome)
            archive_digest = sha(archive)
            # SQLite read-only inspection can create empty WAL/SHM sidecars.
            # Seal the closed native snapshot first, then compare it.
            assert fixture.check()["verdict"] == "CLEAR_COMPARISON_ONLY"
            extras = {p.relative_to(prepared).as_posix():p.stat().st_size for p in prepared.rglob("*") if p.is_file() and p.relative_to(prepared).as_posix() not in expected}
            assert set(extras) <= {"restored.db-wal","restored.db-shm"} and extras.get("restored.db-wal",0)==0
            assert all(sha((prepared/n).read_bytes())==v for n,v in expected.items())
            print("POST_COMPARE_AUXILIARIES",extras,flush=True)
            # Execute exactly one synthetic target write AFTER snapshot.
            effect_root = root / "independent-target"
            effect_root.mkdir(mode=0o700)
            target = effect_root / "fixture-new-v1"
            payload = b"fixture effect result v1\n"
            expected_effect = sha(payload)
            with target.open("xb") as f:
                f.write(payload)
            event = json.dumps({"idempotency_key":"fixture-new-v1","target_sha256":expected_effect})
            fixture.db.execute("UPDATE tasks SET status='done',result=? WHERE id='new'",(event,))
            fixture.db.execute("INSERT INTO task_runs(id,task_id,status,outcome,summary) VALUES(2,'new','done','completed',?)",(event,))
            fixture.db.execute("INSERT INTO task_events VALUES(100,'new',2,'completed',?,3)",(event,))
            fixture.db.commit()
            assert target.read_bytes() == payload
            # Restore only our historical prepared target; current source and
            # independent target are never overwritten by the recovery.
            shutil.rmtree(prepared)
            assert enc.open_bundle(archive, expected, key, ghome, prepared)
            assert enc.read_snapshot(prepared,expected)
            with contextlib.closing(sqlite3.connect(fixture.dst)) as db:
                assert db.execute("SELECT status,result FROM tasks WHERE id='new'").fetchone()==("ready",None)
                assert db.execute("SELECT count(*) FROM task_events WHERE id=100").fetchone()==(0,)
            current = fixture.db.execute("SELECT status,result FROM tasks WHERE id='new'").fetchone()
            assert current==("done",event)
            report = inspect(fixture.src,fixture.dst,fixture.src_files,fixture.dst_files)
            assert report["verdict"]=="BLOCK" and report["resume_authorized"] is False
            assert {"TASK_CHANGED:new","TASK_EVENT_HISTORY_CHANGED","RUN_HISTORY_CHANGED"} <= set(report["issues"])
            print("R4_POST_SNAPSHOT historical_restore_refuses_resume",report,flush=True)
            print("R4_POST_SNAPSHOT exact_independent_target",sha(target.read_bytes()),"NO_REPLAY",flush=True)
            assert sha(target.read_bytes())==expected_effect
            # A missing or changed independent effect proof is not evidence
            # that the operation was never performed. Never invoke a worker.
            # Exercise loss and same-size corruption at the SAME target path.
            # These are deliberate fixture faults, not effects or a retry.
            held = effect_root / "held-original"
            target.rename(held)
            try:
                assert not target.exists()
                missing = inspect(fixture.src,fixture.dst,fixture.src_files,fixture.dst_files)
                assert missing["verdict"]=="BLOCK" and missing["resume_authorized"] is False
                print("R4_POST_SNAPSHOT missing_independent_proof UNKNOWN NO_REPLAY",flush=True)
                target.write_bytes(payload[:-2]+b"2\n")
                assert target.stat().st_size==held.stat().st_size and sha(target.read_bytes())!=expected_effect
                changed = inspect(fixture.src,fixture.dst,fixture.src_files,fixture.dst_files)
                assert changed["verdict"]=="BLOCK" and changed["resume_authorized"] is False
                print("R4_POST_SNAPSHOT changed_independent_proof UNKNOWN NO_REPLAY",flush=True)
            finally:
                target.unlink(missing_ok=True)
                held.rename(target)
            assert fixture.db.execute("SELECT count(*) FROM task_events WHERE id=100").fetchone()==(1,)
            assert fixture.db.execute("SELECT count(*) FROM task_runs WHERE id=2").fetchone()==(1,)
            assert all(sha((prepared/n).read_bytes())==v for n,v in expected.items())
            extras = {p.relative_to(prepared).as_posix():p.stat().st_size for p in prepared.rglob("*") if p.is_file() and p.relative_to(prepared).as_posix() not in expected}
            assert set(extras) <= {"restored.db-wal","restored.db-shm"} and extras.get("restored.db-wal",0)==0
            assert sha(archive)==archive_digest and target.read_bytes()==payload
            assert fixture.db.execute("SELECT status,result FROM tasks WHERE id='new'").fetchone()==current
            print("PASS_F24_POST_SNAPSHOT_EFFECT_DEV=4/4",flush=True)
            print("DISPATCHER_INVOKED=FALSE RESUME_AUTHORIZED=FALSE",flush=True)
        finally:
            p=subprocess.run([enc.GPGCONF,"--homedir",str(ghome),"--kill","gpg-agent"],
                             capture_output=True,timeout=5,check=False)
            assert p.returncode==0
            print("OWN_GPG_AGENT_CLEANUP_EXIT",p.returncode,flush=True)
    finally:
        fixture.doCleanups()


if __name__=="__main__":
    main()
