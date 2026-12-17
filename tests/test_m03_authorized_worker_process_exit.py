"""Crash/reopen test of the actual native signed L06-shaped DEV job.

The test launches only its disposable children and kills precisely the child
which has reported a known transaction boundary. No production fault hook,
host restart, model, or change to the lease length is involved.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from dev.m04.l06_representative_fixture import make_request, oracle_counts
from jarvis.authorized_documents import AuthorizedDocuments, build_request
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.daemon import serve
from tests import test_m03_authorized_documents as base

SOURCE = "f05650fceb5bf92142e70a553216ba315360894a"


def read(path):
    return json.loads(path.read_text())


def put(path, data):
    # Atomic signal to the parent; never publish keys, approvals or raw proofs.
    tmp = path.with_suffix(".writing")
    with tmp.open("x") as f:
        f.write(canonical(data))
        f.flush()
        os.fsync(f.fileno())
    tmp.rename(path)


def crash_child(root, phase, state):
    ctrl = base.runtime(root, state["settings"])
    db, fixtures = root/"native.db", root/"fixtures"
    task_id = state["settings"]["request"]["task_id"]
    orig_terminal = Store._terminal
    orig_complete = AuthorizedDocuments._complete

    def suspend(marker):
        put(root/"cut.json", marker)
        while True:
            signal.pause()

    def before_commit(store, row, state_name, reason, evidence=None):
        output = orig_terminal(store, row, state_name, reason, evidence=evidence)
        if row["id"] == task_id and state_name == "DONE_VERIFIED":
            assert store.db.in_transaction
            pending = store.db.execute("SELECT generation FROM receipts WHERE task_id=?", (task_id,)).fetchone()
            acquired = store.db.execute("SELECT at FROM events WHERE task_id=? AND kind='LEASED'", (task_id,)).fetchone()[0]
            assert pending is not None and pending["generation"] == row["generation"]
            suspend(dict(boundary="receipt_sql_written_not_committed", in_transaction=True,
                         attempt_count=row["attempts"], generation=row["generation"],
                         lease_seconds=(row["lease_until"]-acquired)))
        return output

    def after_commit(controller, store, lease):
        output = orig_complete(controller, store, lease)
        if lease["id"] == task_id and output["status"] == "DONE_VERIFIED":
            assert not store.db.in_transaction
            acquired = store.db.execute("SELECT at FROM events WHERE task_id=? AND kind='LEASED'", (task_id,)).fetchone()[0]
            suspend(dict(boundary="receipt_committed_before_worker_return", in_transaction=False,
                attempt_count=lease["attempts"], generation=lease["generation"],
                lease_seconds=lease["lease_until"]-acquired))
        return output

    if phase == "before":
        hook = patch.object(Store, "_terminal", before_commit)
    elif phase == "after":
        hook = patch.object(AuthorizedDocuments, "_complete", after_commit)
    else:
        raise ValueError("invalid cut")
    # Only this child gets the hooks; the replacement runs original code.
    with hook:
        serve(db, fixtures, 0.1, 1, 1, step=lambda store: base.supervisor(store).cycle(authorized_documents=ctrl))
    raise AssertionError("worker reached return without the expected signal boundary")


def restart_child(root, phase, state):
    ctrl = base.runtime(root, state["settings"])
    db, fixtures = root/"native.db", root/"fixtures"
    relevant = {"before": "BLOCK", "after": "DONE_VERIFIED"}[phase]
    seen_active_before_expiry = False
    def step(store):
        nonlocal seen_active_before_expiry
        cycle = base.supervisor(store).cycle(authorized_documents=ctrl)
        status = {t["id"]: t["status"] for t in store.status()["tasks"]}
        if status[ctrl.task_id] == "LEASED":
            seen_active_before_expiry = True
        if status[ctrl.task_id] == relevant and status[state["independent_id"]] == "DONE_VERIFIED":
            # Signal affects only the test's own daemon and causes normal exit.
            signal.raise_signal(signal.SIGTERM)
        return cycle
    final = serve(db, fixtures, 0.20, 2, 205, step=step)
    put(root/"restart.json", {"phase": final["phase"], "reason": final["reason"],
                              "seen_active_before_expiry":seen_active_before_expiry})


class DocumentWorkerProcessExit(unittest.TestCase):
    def child(self, root, kind, phase):
        here = Path(__file__).resolve().parents[1]
        args = [sys.executable, "-B", str(Path(__file__).resolve()), kind, phase, str(root)]
        p = subprocess.Popen(args, cwd=here, env={**os.environ,"PYTHONPATH":str(here)},
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=True)
        def reap():
            if p.poll() is None:
                p.kill()
            p.communicate(timeout=5)
        self.addCleanup(reap)
        return p

    def await_marker(self, root, p):
        until=time.monotonic()+12
        while not (root/"cut.json").exists() and time.monotonic()<until:
            if p.poll() is not None:
                _,err=p.communicate(timeout=3)
                self.fail(f"worker returned before boundary: {p.returncode}\n{err.decode()}")
            time.sleep(0.02)
        self.assertTrue((root/"cut.json").exists(),"transaction boundary was never reached")
        return read(root/"cut.json")

    def scenario(self, phase):
        fixture=base.AuthorizedDocumentTest()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        root=fixture.root
        newroot=root/"m04-stock"
        newroot.mkdir()
        repo, original, values = make_request(newroot,owner=base.OWNER,recipient=base.RECIPIENT,repository=base.REPO)
        req = build_request(project=base.PROJECT, **{k:v for k,v in original.items() if k!="task_id"})
        self.assertEqual(oracle_counts(req,values)["queries"],19)
        self.assertEqual(sum(map(len,values.values())),696062)
        bare=root/"m04-mirror"
        base._command([base.GIT, "-c", "protocol.file.allow=always", "clone", "--bare", "--no-local", str(repo),str(bare)])
        settings={**fixture.state,"request":req,"checkout":bare.name,"bare":True,
                  "scope_sizes":True,"max_file_bytes":661023}
        ctrl=base.runtime(root,settings)
        incoming=base.signed(fixture.owner,base.claims("admit",req))
        old_read=fixture.wire("read")
        new_read=base.signed(fixture.receiver,base.claims("read",req))
        with fixture.store() as store:
            prior=base.supervisor(store).cycle(authorized_documents=fixture.ctrl,owner_approval=fixture.wire())["execution"]
            self.assertEqual(prior["status"],"DONE_VERIFIED")
            previous = fixture.ctrl.read_result(store,old_read)
            independent=store.submit("another-project","line_count","a.txt",1,digest(b"fixture\n"))
            self.assertEqual(ctrl.admit(store,incoming)["status"],"PENDING")
        shutil.rmtree(fixture.signers)
        put(root/"crash-state.json",dict(settings=settings,independent_id=independent["task_id"]))
        doomed=self.child(root,"crash",phase)
        marker=self.await_marker(root,doomed)
        self.assertEqual(marker["attempt_count"],1)
        self.assertEqual(marker["generation"],1)
        self.assertGreater(marker["lease_seconds"],29.9)
        self.assertLessEqual(marker["lease_seconds"],30)
        self.assertEqual(read(root/"native.scheduler.json")["verified"],0)
        doomed.kill()
        out,err=doomed.communicate(timeout=8)
        self.assertEqual(doomed.returncode,-signal.SIGKILL,err.decode())
        self.assertEqual(out,b"")
        self.assertFalse((root/"restart.json").exists())
        with fixture.store() as store:
            # SQLite itself recovers its journal on this first reopen.
            observed={t["id"]:t for t in store.status()["tasks"]}
            self.assertEqual(observed[req["task_id"]]["attempts"],1)
            self.assertEqual(observed[independent["task_id"]]["status"],"PENDING")
            self.assertEqual(fixture.ctrl.read_result(store,old_read),previous)
            if phase=="before":
                self.assertEqual(observed[req["task_id"]]["status"],"LEASED")
                with self.assertRaisesRegex(Refusal,"DOCUMENT_RESULT_NOT_AVAILABLE"):
                    ctrl.read_result(store,new_read)
                value=None
            else:
                self.assertEqual(observed[req["task_id"]]["status"],"DONE_VERIFIED")
                value=ctrl.read_result(store,new_read)
                self.assertEqual(value["result"]["distinct_matched_lines"],2)
                self.assertEqual(value["result"]["total_occurrences"],2)
        restart_start=time.monotonic()
        restarted=self.child(root,"restart",phase)
        out,err=restarted.communicate(timeout=46 if phase=="before" else 10)
        restart_elapsed=time.monotonic()-restart_start
        self.assertEqual(restarted.returncode,0,err.decode())
        self.assertNotEqual(doomed.pid,restarted.pid)
        report=read(root/"restart.json")
        self.assertEqual(report["phase"],"EXITED")
        self.assertEqual(report["reason"],"SIGNAL")
        with fixture.store() as store:
            observed={t["id"]:t for t in store.status()["tasks"]}
            cur=observed[req["task_id"]]
            self.assertEqual(cur["attempts"],1)
            self.assertEqual(fixture.ctrl.read_result(store,old_read),previous)
            self.assertEqual(observed[independent["task_id"]]["status"],"DONE_VERIFIED")
            events=store.db.execute("SELECT seq,kind,task_id,at FROM events WHERE task_id IN (?,?) ORDER BY seq",
                        (req["task_id"],independent["task_id"])).fetchall()
            leased=[e for e in events if e["kind"]=="LEASED" and e["task_id"]==req["task_id"]]
            self.assertEqual(len(leased),1)
            if phase=="before":
                self.assertTrue(report["seen_active_before_expiry"])
                self.assertEqual((cur["status"],cur["reason"],cur["generation"]),
                                 ("BLOCK","DOCUMENT_LEASE_EXPIRED_NO_REPLAY",2))
                blocked=[e for e in events if e["kind"]=="BLOCK" and e["task_id"]==req["task_id"]]
                self.assertEqual(len(blocked),1)
                # Independent work advanced before the old lease expired.
                self.assertLess(next(e["seq"] for e in events if e["task_id"]==independent["task_id"]
                                     and e["kind"]=="DONE_VERIFIED"),blocked[0]["seq"])
                self.assertGreaterEqual(blocked[0]["at"]-leased[0]["at"],29.9)
                self.assertIsNone(store.db.execute("SELECT 1 FROM receipts WHERE task_id=?",(req["task_id"],)).fetchone())
                with self.assertRaisesRegex(Refusal,"DOCUMENT_RESULT_NOT_AVAILABLE"):
                    ctrl.read_result(store,new_read)
            else:
                self.assertFalse(report["seen_active_before_expiry"])
                self.assertEqual((cur["status"],cur["generation"]),("DONE_VERIFIED",1))
                self.assertEqual(value,ctrl.read_result(store,new_read))
            self.assertEqual(ctrl.admit(store,incoming)["status"],"NO_CHANGE_REQUIRED")
            self.synthetic_outcome=dict(scope="SYNTHETIC_L06_ACTUAL_PROCESS_EXIT_DEV",
                source_commit=SOURCE, phase=phase, project=base.PROJECT, task_id=req["task_id"],
                boundary=marker["boundary"], lease_seconds_approx=round(marker["lease_seconds"],3),
                sigkill_exit=doomed.returncode, restarted_exit=restarted.returncode, attempts=cur["attempts"],
                final_status=cur["status"], generation=cur["generation"],
                restart_elapsed_seconds=round(restart_elapsed,3), previous_receipt_retained=True,
                independent_task_verified=True, recipient_readback_sha256=value["receipt_sha256"] if value else None)

    def test_sigkill_after_sql_write_before_commit_does_not_replay_after_real_expiry(self):
        self.scenario("before")

    def test_sigkill_after_commit_before_worker_return_preserves_readback(self):
        self.scenario("after")


if __name__=="__main__":
    if len(sys.argv)==4:
        kind,phase,path=sys.argv[1:]
        root=Path(path)
        state=read(root/"crash-state.json")
        {"crash":crash_child,"restart":restart_child}[kind](root,phase,state)
    else:
        unittest.main()
