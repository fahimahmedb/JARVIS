from __future__ import annotations
import contextlib,json,sys,subprocess
from pathlib import Path
from unittest.mock import patch
import qa_native as q
from qa_native import db,kbc,store,PR,native_connect,insert,row,records,receipt,complete,assert_closed,integrity
P=q.ROOT/"out"/"cases"/"change-on-restart.sqlite"
C=P.with_suffix(".before.json")
def phase_a():
    with contextlib.closing(native_connect(P)) as c:
        collected={}
        for t in ("changed","witness"):
            insert(c,t)
            with patch.object(store,"collect_acceptance",return_value=receipt("qa",head="2"*40)) as f:
                a=store.prepare_acceptance(c,t,None,{"published_pr":PR});f.assert_called_once()
            assert a and records(c,t,"pr_acceptance")==[] and row(c,t)["status"]=="ready"
            collected[t]=a
        C.write_text(json.dumps(collected,indent=2)+"\n")
        integrity(c)
    print("PHASE_A collected two intact snapshots, no success events, connection closed",flush=True)
def phase_b():
    before=json.loads(C.read_text())
    with contextlib.closing(native_connect(P)) as c:
        for t in before:assert row(c,t)["acceptance_revision"]==before[t][0][4]
        assert db.assign_task(c,"changed","reviewer")
        a=before["changed"];w=before["witness"]
        with kbc.write_txn(c):assert not store.record_acceptance(c,"changed",(tuple(a[0]),a[1]))
        assert records(c,"changed","pr_acceptance")==[] and row(c,"changed")["status"]=="ready"
        class ProbeRollback(Exception):pass
        try:
            with kbc.write_txn(c):
                assert store.record_acceptance(c,"witness",(tuple(w[0]),w[1]))
                raise ProbeRollback()
        except ProbeRollback:pass
        assert records(c,"witness","pr_acceptance")==[]
        for t,owner,head in (("changed","reviewer","3"*40),("witness","qa","2"*40)):
            v=row(c,t)["acceptance_revision"]
            with patch.object(store,"collect_acceptance",return_value=receipt(owner,head=head)) as f:
                assert complete(c,t);f.assert_called_once_with(PR,PR,assignee=owner)
            assert_closed(c,t,owner,head,v)
        print("PHASE_B mutation on restart rejected stale; stable witness retained; two unique completions",flush=True)
if __name__=="__main__":
    if len(sys.argv)>1:
        (phase_a if sys.argv[1]=="a" else phase_b)()
    else:
        for phase in ("a","b"):
            p=subprocess.run([sys.executable,"-B",__file__,phase],capture_output=True,text=True,timeout=20)
            print(p.stdout,end="");print(p.stderr,end="")
            assert p.returncode==0,(phase,p.returncode)
        print("PASS_CHANGE_ON_RESTART",flush=True)
