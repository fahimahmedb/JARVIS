"""Exercises actual M03 daemon wake + optional M04 private checkpoint.

Synthetic checked content only. Both workers start from a signed pending
request, without the recipient's read wire, and have already exited before
the actual authorized M03 readback in a third process.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from dev.m04 import signed_advice_restart_fixture as fixture
from dev.m04.git_document_fixture import make_local_git_adapter, make_local_git_exact_loader
from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis import authorized_advice_wake as native_wake
from jarvis.authorized_advice_wake import AdviceWake, FACTS, NONE, READY
from jarvis.core import Store, canonical, digest
from jarvis.daemon import serve
from jarvis.model import strict_json

HERE=Path(__file__).resolve().parents[1]


def need(value):
    if not value:
        raise AssertionError("M03 signed companion daemon wake")


def result(root):
    return strict_json((root/"state").read_bytes())


def producer_expiry(root):
    with Store(root/"native.db",root/"fixtures") as store:
        origin=store.provenance(result(root)["request"]["task_id"])
        return origin["envelope"]["claims"]["expires_at"]


def child_wake(root, *, intervene_after_commit=False, cut=None, expire_after=None,
               textual_evidence_request_sha256=None):
    state=result(root)
    req=state["request"]
    git=Path(state["checkout"])
    maximum=state["max_file_bytes"]
    need(not (root/"read-wire").exists() and not (root/"keys").exists())
    need(not any(os.isatty(fd) for fd in (0,1,2)))
    def reader(bound,running):
        need(bound==req)
        return make_local_git_adapter(git,req["repository"],req["commit"],running,max_file_bytes=maximum)
    read_paths=[]
    def exact(bound):
        need(bound==req)
        raw=make_local_git_exact_loader(git,req["commit"],max_file_bytes=maximum)
        def counted(path,oid):
            read_paths.append(path)
            return raw(path,oid)
        return counted
    wake=AdviceWake(checkpoint_dir=root,reader_factory=reader,load_exact=exact,
                    maximum=maximum,count_only_if_basis_missing=True,
                    textual_evidence_request_sha256=textual_evidence_request_sha256)
    ctrl=fixture.signed.runtime(root,state,factory=wake.reader_factory)
    if intervene_after_commit:
        original=wake._seal
        def stop_after_commit(store,controller,slot):
            need(not store.db.in_transaction)
            with Store(root/"native.db",root/"fixtures") as brake:
                brake.stop(ctrl.project)
                brake.stop(ctrl.project,value=False)
            return original(store,controller,slot)
        wake._seal=stop_after_commit
    if cut=="torn":
        write=native_wake._write_once
        def kill_after_first(fd,name,raw):
            write(fd,name,raw)
            if name=="sealed-checkpoint":
                need(not (root/"controller-pins").exists())
                os.kill(os.getpid(),signal.SIGKILL)
        native_wake._write_once=kill_after_first
    elif cut=="pair":
        commit=native_wake._commit_private_pair
        def kill_after_pair(*args):
            commit(*args)
            need((root/"sealed-checkpoint").is_file() and (root/"controller-pins").is_file())
            os.kill(os.getpid(),signal.SIGKILL)
        native_wake._commit_private_pair=kill_after_pair
    elif cut=="linked":
        link=native_wake.os.link
        def kill_after_link(*args,**kwargs):
            link(*args,**kwargs)
            if args[1]=="controller-pins":
                need((root/"controller-pins").stat().st_nlink==2)
                os.kill(os.getpid(),signal.SIGKILL)
        native_wake.os.link=kill_after_link
    if expire_after is not None:
        write=native_wake._write_once
        expires=producer_expiry(root)
        need(time.time()<expires)
        def advance_after_fsync(fd,name,raw):
            write(fd,name,raw)
            if name==expire_after:
                time.time=lambda: float(expires)
        native_wake._write_once=advance_after_fsync
    reports=[]
    def step(store):
        r=wake.cycle(fixture.signed.supervisor(store),ctrl)
        reports.append(r["companion"])
        return r
    state_report=serve(root/"native.db",root/"fixtures",0.1,1,1,step=step)
    need(read_paths == ([f["path"] for f in req["files"]] if state_report["verified"] else []))
    print(canonical(dict(wakes=state_report["wake"],verified=state_report["verified"],
        last_result=state_report["last_result"],phase=state_report["phase"],companion=reports,
        read_wire_absent=True,verified_source_reads=len(read_paths))))


def child_read(root, *, at_producer_expiry=False):
    state=result(root)
    if at_producer_expiry:
        expires=producer_expiry(root)
        time.time=lambda: float(expires)
    need(not Path(state["checkout"]).exists())
    def forbidden(*_):
        raise AssertionError("recipient reopened a source")
    ctrl=fixture.signed.runtime(root,{**state,"scope_sizes":False},factory=forbidden)
    wire=(root/"read-wire").read_bytes()
    db=root/"native.db"
    before=db.read_bytes()
    with Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
        with fence.tx():
            live=ctrl.read_result(view,wire)
            got=advice_for_current(ctrl,view,fence,signed_read=wire,current_readback=live,
                           checkpoint_dir=root,may_release=lambda:True)
            need(got.readback==live)
            proof={"status":got.status,"documents":live["result"]["documents"],
                   "queries":live["result"]["queries"],"occurrences":live["result"]["total_occurrences"],
                   "task_id":live["task_id"],"receipt_sha256":live["receipt_sha256"],
                   "decision":got.advice["decision"] if got.advice else None}
            if got.status==BOUND:
                cited=got.resolve("E04",1)
                need(cited["repere"]=={"source":"E04","ligne":1} and cited["constat"]=="FAIL")
                proof["decisive_reference"]="E04:1 TEST/FAIL"
            else:
                need(got.status==COUNT_ONLY and got.resolve is None and got.version is None)
    need(db.read_bytes()==before)
    print(canonical(proof))


def run(action,root,*,expected_exit=0):
    p=subprocess.Popen([sys.executable,"-B",str(Path(__file__).resolve()),action,str(root)],
        cwd=HERE,env={**os.environ,"PYTHONPATH":str(HERE)},stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True)
    try:
        out,err=p.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        raise
    if p.returncode!=expected_exit:
        raise AssertionError(err.decode(errors="replace")[-2000:] or f"child exit {p.returncode}")
    if expected_exit!=0:
        need(not out)
        return None,p.pid
    return strict_json(out),p.pid


class AdviceWakeDevTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="m03-daemon-advice-",dir=None)
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def prepare(self,mode,*,shorter_owner_grant=False):
        if shorter_owner_grant:
            claims=fixture.signed.claims
            def lifetimes(action,subject):
                c=claims(action,subject)
                if action=="admit":
                    c["expires_at"]=c["issued_at"]+45
                return c
            with patch.object(fixture.signed,"claims",side_effect=lifetimes):
                db,_,request=fixture.initial(self.root,mode=mode)
        else:
            db,_,request=fixture.initial(self.root,mode=mode)
        signed_read=(self.root/"read-wire").read_bytes()
        (self.root/"read-wire").unlink()
        return db,request,signed_read

    def snapshot(self):
        with Store(self.root/"native.db",self.root/"fixtures") as store:
            snap=store.status()
            leases=store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]
            current=tuple((r["task_id"],r["generation"],r["evidence"]) for r in snap["receipts"])
            return snap,leases,current

    def test_detached_nominal_wake_then_separate_auth_reads_the_same_decisive_fact(self):
        db,state,wire=self.prepare("contradiction")
        wake,pid=run("wake",self.root)
        self.assertEqual(wake,{"wakes":1,"verified":1,"last_result":"DONE_VERIFIED","phase":"EXITED",
                                 "companion":[READY],"read_wire_absent":True,"verified_source_reads":7})
        snap,leases,receipt=self.snapshot()
        self.assertEqual((leases,len(receipt),snap["tasks"][0]["attempts"]),(1,1,1))
        self.assertEqual(receipt[0][1],1)
        backup={name:(self.root/name).read_bytes() for name in ("sealed-checkpoint","controller-pins")}
        # A fresh worker pass neither reopens the finished work nor overwrites
        # producer pins, even though no recipient has read the result.
        next_wake,pid2=run("wake",self.root)
        self.assertNotEqual(pid,pid2)
        self.assertEqual(next_wake["companion"],[NONE])
        self.assertEqual(next_wake["verified"],0)
        self.assertEqual(self.snapshot()[1:],(leases,receipt))
        self.assertEqual({name:(self.root/name).read_bytes() for name in backup},backup)
        shutil.rmtree(state["checkout"])
        fixture.private_write(self.root/"read-wire",wire)
        before=db.read_bytes()
        read,pid3=run("read",self.root)
        self.assertNotIn(pid3,(pid,pid2))
        self.assertEqual(read["status"],BOUND)
        self.assertEqual((read["documents"],read["queries"],read["occurrences"]),(7,19,3))
        self.assertEqual(read["decisive_reference"],"E04:1 TEST/FAIL")
        self.assertEqual(read["receipt_sha256"],strict_json(receipt[0][2])["receipt_sha256"])
        self.assertEqual(db.read_bytes(),before)
        self.synthetic_report=dict(scope="SYNTHETIC_L06_NATIVE_M03_WAKE_AND_PRIVATE_CHECKPOINT",
            wake=wake, separate_wake_and_receiver=True, no_recipient_wire_at_work=True,
            same_receipt=read, native_generation=1, attempts=1, leases=1,
            checkpoint_preserved_no_replay=True, writer_reopen_of_store_proven=True,
            source_removed_before_read=True,oracle=False, model_calls=0)

    def test_missing_structured_basis_keeps_receipt_without_creating_any_advice_files(self):
        _,state,wire=self.prepare("missing")
        wake,_=run("wake",self.root)
        self.assertEqual((wake["verified"],wake["companion"]),(1,[FACTS]))
        self.assertFalse((self.root/"sealed-checkpoint").exists())
        self.assertFalse((self.root/"controller-pins").exists())
        shutil.rmtree(state["checkout"])
        fixture.private_write(self.root/"read-wire",wire)
        read,_=run("read",self.root)
        self.assertEqual((read["status"],read["decision"]),(COUNT_ONLY,None))
        self.assertEqual(self.snapshot()[1],1)

    def checkpoint_exit(self,label):
        db,state,wire=self.prepare("contradiction")
        _,pid=run("wake_"+label,self.root,expected_exit=-signal.SIGKILL)
        snap,leases,receipt=self.snapshot()
        self.assertEqual((leases,len(receipt),snap["tasks"][0]["attempts"]),(1,1,1))
        self.assertEqual(receipt[0][1],1)
        files={}
        for name in ("sealed-checkpoint","controller-pins"):
            f=self.root/name
            if f.exists():
                files[name]=f.read_bytes()
        self.assertEqual(set(files),{"sealed-checkpoint","controller-pins"} if label in {"pair","linked"}
                         else {"sealed-checkpoint"})
        if label=="linked":
            self.assertEqual((self.root/"controller-pins").stat().st_nlink,2)
            self.assertEqual((self.root/"controller-pins.pending").read_bytes(),files["controller-pins"])
        examined=strict_json(files["sealed-checkpoint"])
        self.assertEqual(examined["receipt_sha256"],strict_json(receipt[0][2])["receipt_sha256"])
        new,newpid=run("wake",self.root)
        self.assertNotEqual(pid,newpid)
        self.assertEqual((new["companion"],new["verified"]),([NONE],0))
        self.assertEqual(self.snapshot()[1:],(leases,receipt))
        for name in ("sealed-checkpoint","controller-pins"):
            p=self.root/name
            self.assertEqual(p.read_bytes() if p.exists() else None,files.get(name))
        shutil.rmtree(state["checkout"])
        fixture.private_write(self.root/"read-wire",wire)
        before=db.read_bytes()
        got,receiver=run("read",self.root)
        self.assertNotIn(receiver,(pid,newpid))
        self.assertEqual(got["status"],BOUND if label=="pair" else COUNT_ONLY)
        self.assertEqual(got["receipt_sha256"],examined["receipt_sha256"])
        self.assertEqual(db.read_bytes(),before)
        copied_link_withheld=False
        if label=="linked":
            # A copy operation might preserve bytes but flatten hardlinks.
            # The pending marker alone must still prevent publication.
            visible=self.root/"controller-pins"
            visible.unlink()
            fixture.private_write(visible,files["controller-pins"])
            self.assertEqual(visible.stat().st_nlink,1)
            copied,_=run("read",self.root)
            self.assertEqual(copied,got)
            self.assertEqual(db.read_bytes(),before)
            copied_link_withheld=True
        self.cut_report=dict(scope="SYNTHETIC_L06_ACTUAL_OPTIONAL_WRITER_SIGKILL",cut=label,
                             worker_exit=-signal.SIGKILL,receipt_generation=1, attempts=1, leases=1,
                             checkpoint_files_preserved=len(files),task_replayed=False,
                             recipient_wire_absent_at_wake=True,readback=got,source_removed_before_read=True,
                             copied_link_withheld=copied_link_withheld,host_reboot=False,oracle=False)

    def test_actual_death_after_first_fsync_preserves_count_and_never_completes_the_pair(self):
        self.checkpoint_exit("torn")

    def test_actual_death_after_pair_fsync_keeps_the_same_signed_advice(self):
        self.checkpoint_exit("pair")

    def test_actual_death_with_private_sidecar_still_linked_exposes_no_advice(self):
        self.checkpoint_exit("linked")

    def permission_boundary(self,action,expect_staging):
        db,state,wire=self.prepare("contradiction",shorter_owner_grant=True)
        deadline=producer_expiry(self.root)
        self.assertLess(deadline,strict_json(wire)["claims"]["expires_at"])
        wake,_=run(action,self.root)
        self.assertEqual((wake["verified"],wake["companion"]),(1,[FACTS]))
        sealed=self.root/"sealed-checkpoint"
        self.assertTrue(sealed.is_file())
        self.assertFalse((self.root/"controller-pins").exists())
        pending=self.root/"controller-pins.pending"
        self.assertEqual(pending.is_file(),expect_staging)
        pinned=self.snapshot()
        self.assertEqual((pinned[1],len(pinned[2]),pinned[0]["tasks"][0]["attempts"]),(1,1,1))
        files={p.name:p.read_bytes() for p in (sealed,pending) if p.is_file()}
        backup,_=run("wake",self.root)
        self.assertEqual((backup["verified"],backup["companion"]),(0,[NONE]))
        self.assertEqual(self.snapshot()[1:],pinned[1:])
        self.assertFalse((self.root/"controller-pins").exists())
        self.assertEqual({p.name:p.read_bytes() for p in (sealed,pending) if p.is_file()},files)
        shutil.rmtree(state["checkout"])
        fixture.private_write(self.root/"read-wire",wire)
        before=db.read_bytes()
        got,_=run("read_owner_expired",self.root)
        self.assertEqual((got["status"],got["decision"]),(COUNT_ONLY,None))
        self.assertEqual(got["receipt_sha256"],strict_json(pinned[2][0][2])["receipt_sha256"])
        self.assertEqual(db.read_bytes(),before)
        self.expiry_report=dict(scope="SYNTHETIC_L06_PRODUCER_EXPIRY_AT_CONTROLLED_CLOCK",
                                transition=action,owner_expired_recipient_valid=True,
                                before_completion_historical_receipt=True,unpublished_staging_retained=expect_staging,
                                same_recipient_readback=got,attempts=1,generation=1,leases=1,replayed=False,
                                source_removed_before_read=True,oracle=False,service_active=False)

    def test_owner_expiry_after_companion_fsync_preserves_only_the_signed_count(self):
        self.permission_boundary("wake_expire_body",False)

    def test_owner_expiry_after_pin_fsync_does_not_make_advice_visible(self):
        self.permission_boundary("wake_expire_pins",True)

    def test_existing_partial_private_checkpoint_is_not_replaced_or_healed(self):
        _,state,wire=self.prepare("contradiction")
        old=b"previous incomplete private checkpoint"
        fixture.private_write(self.root/"sealed-checkpoint",old)
        wake,_=run("wake",self.root)
        self.assertEqual((wake["verified"],wake["companion"]),(1,[FACTS]))
        self.assertFalse((self.root/"controller-pins").exists())
        self.assertEqual((self.root/"sealed-checkpoint").read_bytes(),old)
        shutil.rmtree(state["checkout"])
        fixture.private_write(self.root/"read-wire",wire)
        read,_=run("read",self.root)
        self.assertEqual((read["status"],read["decision"]),(COUNT_ONLY,None))
        self.assertEqual(self.snapshot()[1],1)

    def test_stop_resume_between_receipt_commit_and_private_seal_withholds_advice(self):
        _,state,wire=self.prepare("contradiction")
        wake,_=run("wake_revoke",self.root)
        self.assertEqual((wake["verified"],wake["companion"]),(1,[FACTS]))
        self.assertFalse((self.root/"sealed-checkpoint").exists())
        self.assertFalse((self.root/"controller-pins").exists())
        self.assertEqual(self.snapshot()[1],1)
        shutil.rmtree(state["checkout"])
        fixture.private_write(self.root/"read-wire",wire)
        read,_=run("read",self.root)
        self.assertEqual((read["status"],read["decision"]),(COUNT_ONLY,None))

    def test_stop_before_wake_neither_claims_nor_writes_advice(self):
        self.prepare("contradiction")
        with Store(self.root/"native.db",self.root/"fixtures") as store:
            store.stop(project=fixture.signed.PROJECT)
        wake,_=run("wake",self.root)
        snap,leases,receipts=self.snapshot()
        self.assertEqual((wake["verified"],wake["companion"],leases,len(receipts)),(0,[NONE],0,0))
        self.assertEqual(snap["tasks"][0]["attempts"],0)
        self.assertFalse((self.root/"sealed-checkpoint").exists())
        self.assertFalse((self.root/"controller-pins").exists())


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1] in ("wake","wake_revoke","wake_torn","wake_pair","wake_linked",
                                           "wake_expire_body","wake_expire_pins","read","read_owner_expired"):
        root=Path(sys.argv[2]).resolve(strict=True)
        action=sys.argv[1]
        if action in ("read","read_owner_expired"):
            child_read(root,at_producer_expiry=action=="read_owner_expired")
        else:
            child_wake(root,intervene_after_commit=action=="wake_revoke",
                       cut={"wake_torn":"torn","wake_pair":"pair","wake_linked":"linked"}.get(action),
                       expire_after={"wake_expire_body":"sealed-checkpoint",
                                     "wake_expire_pins":"controller-pins.pending"}.get(action))
    else:
        unittest.main()
