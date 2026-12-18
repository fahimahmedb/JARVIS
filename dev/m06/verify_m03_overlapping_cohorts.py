"""Independent M06 DEV-only signed Store test: two overlapping controller cohorts."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

PINS={
    "tests/test_m03_authorized_schedule.py": "fb3b10102e7d040e00905f8492ae5744825d9a84",
    "jarvis/authorized_documents.py": "e3ec8eadfb2eec036ee227eda3dd30a8d5117494",
    "dev/m04/git_document_fixture.py": "58ad1792aeaa8ad4ee4e6cf48fe416d250857e3c",
    "dev/m01/document_ed25519.py": "14b59390cbb9337436b46db5562d6b6deb974505",
    "jarvis/supervisor.py": "d7e3db73c760844b0507a94a6c3f17f9e8f3b6ed",
    "tests/test_m03_authorized_documents.py": "535249382ab614edf4b49a1552da1b0fc52a3e79",
    "jarvis/core.py": "b61ec5e8df9a3189d8d0209a041268cc4aa8511e",
    "jarvis/daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169"
}

def oid(blob):
    return hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()

def from_source(root):
    root=root.resolve(strict=True)
    for path,sha in PINS.items():
        p=(root/path).resolve(strict=True)
        assert p.is_relative_to(root) and oid(p.read_bytes())==sha,path
    sys.path.insert(0,str(root))
    from jarvis.core import Store,Refusal,canonical
    from tests.test_m03_authorized_schedule import AuthorizedDocumentScheduleTest,A,B,controller,lease_ids,row,supervisor
    from jarvis.authorized_documents import AuthorizedDocumentSchedule
    return Store,Refusal,canonical,AuthorizedDocumentScheduleTest,A,B,controller,lease_ids,row,supervisor,AuthorizedDocumentSchedule

def worker(src,root,role):
    Store,_,_,_,_,_,controller,_,_,supervisor,Schedule=from_source(src)
    assert not (root/"private").exists() and not any(stream.isatty() for stream in (sys.stdin,sys.stdout,sys.stderr))
    roster=json.loads((root/(role+".json")).read_bytes())
    common=(root/"common").read_text()
    encountered=[]
    barrier_used=False
    def gate(path,blob,n):
        nonlocal barrier_used
        encountered.append("shared")
        if not barrier_used:
            barrier_used=True
            (root/(role+".entered")).write_text("size-only",encoding="ascii")
            peer="east" if role=="west" else "west"
            deadline=time.monotonic()+7
            while not (root/(peer+".entered")).exists():
                if time.monotonic()>deadline: raise RuntimeError("Independent cohort did not enter shared size check")
                time.sleep(.015)
        return n
    ctrls=[]
    for entry in roster:
        req=entry["request"]
        is_common=req["task_id"]==common and role in ("west","east")
        ctrls.append(controller(root,entry["project"],req,size_filter=gate if is_common else None))
    with Store(root/"native.db",root/"fixtures") as store:
        execution=supervisor(store).cycle(authorized_documents=Schedule(tuple(ctrls)))["execution"]
    print(json.dumps({"role":role,"pid":os.getpid(),"selected":execution["task_id"],"status":execution["status"],
                      "shared_preflight_entered":barrier_used,"shared_size_checks":len(encountered)},sort_keys=True))

def run(src):
    Store,Refusal,canonical,Fixture,A,B,controller,lease_ids,row,_,_=from_source(src)
    f=Fixture()
    f.setUp()
    try:
        # Distinguish a real shared contender, local follow-on and an out-of-cohort request.
        a=sorted((f.request(A,f"m06-west-{i}") for i in range(24)),key=lambda x:x["task_id"])
        b=sorted((f.request(B,f"m06-east-{i}") for i in range(24)),key=lambda x:x["task_id"])
        c=min((a[0],b[0]),key=lambda x:x["task_id"])
        outsider=c
        shared=a[1] if a[0]==outsider else a[0]
        exclusive={"west":a[-1],"east":b[-1]}
        assert outsider["task_id"]<shared["task_id"]<min(x["task_id"] for x in exclusive.values())
        admitted=(outsider,shared,*exclusive.values())
        assert len({x["task_id"] for x in admitted})==4
        project_for=lambda r: A if r in a else B
        ctl={r["task_id"]:controller(f.root,project_for(r),r) for r in admitted}
        wires={r["task_id"]:f.wire("read",project_for(r),r) for r in admitted}
        with Store(f.path,f.fixtures) as st:
            for r in admitted:
                assert ctl[r["task_id"]].admit(st,f.wire("admit",project_for(r),r))["status"]=="PENDING"
            assert not lease_ids(st)
        shutil.rmtree(f.private)
        assert not f.private.exists()
        (f.root/"common").write_text(shared["task_id"],encoding="ascii")
        for role,own in exclusive.items():
            (f.root/(role+".json")).write_text(canonical([{"project":project_for(r),"request":r} for r in (shared,own)]),encoding="utf-8")
        argv=[sys.executable,"-IBS",str(Path(__file__).resolve()),str(src),"--worker",str(f.root)]
        workers={role:subprocess.Popen([*argv,role],cwd=src,start_new_session=True,
                 stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
                 for role in exclusive}
        try:
            traces=[]
            for role,proc in workers.items():
                out,err=proc.communicate(timeout=28)
                assert proc.returncode==0,(role,err)
                t=json.loads(out)
                assert t["role"]==role and t["pid"]==proc.pid and t["shared_preflight_entered"]
                assert t["status"]=="DONE_VERIFIED"
                assert t["selected"] in (shared["task_id"],exclusive[role]["task_id"])
                traces.append(t)
        finally:
            for p in workers.values():
                if p.poll() is None: p.kill()
                p.wait(timeout=5)
        winner,=[t for t in traces if t["selected"]==shared["task_id"]]
        other,=[t for t in traces if t["selected"]!=shared["task_id"]]
        assert other["role"]!=winner["role"]
        assert other["selected"]==exclusive[other["role"]]["task_id"]
        remaining=exclusive[winner["role"]]
        k=shared["task_id"]
        with Store(f.path,f.fixtures) as st:
            assert lease_ids(st)==[k,other["selected"]]
            assert row(st,outsider["task_id"])["status"]==row(st,remaining["task_id"])["status"]=="PENDING"
            assert row(st,outsider["task_id"])["attempts"]==row(st,remaining["task_id"])["attempts"]==0
            initial=ctl[k].read_result(st,wires[k])
        (f.root/"fresh.json").write_text(canonical([{"project":project_for(remaining),"request":remaining}]),encoding="utf-8")
        run=subprocess.run([*argv,"fresh"],cwd=src,start_new_session=True,
                           stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                           text=True,timeout=25,check=False)
        assert run.returncode==0,run.stderr
        fresh=json.loads(run.stdout)
        assert fresh["status"]=="DONE_VERIFIED" and fresh["selected"]==remaining["task_id"]
        assert len({traces[0]["pid"],traces[1]["pid"],fresh["pid"]})==3
        with Store(f.path,f.fixtures) as st:
            assert lease_ids(st)==[k,other["selected"],remaining["task_id"]]
            assert len(st.status()["receipts"])==3
            assert row(st,outsider["task_id"])==dict(status="PENDING",attempts=0,generation=0,reason=None)
            attest=[]
            for r in (shared,exclusive["west"],exclusive["east"]):
                task=r["task_id"]
                assert row(st,task)==dict(status="DONE_VERIFIED",attempts=1,generation=1,reason="AUTHORIZED_DOCUMENT_LITERAL_REVIEW")
                result=ctl[task].read_result(st,wires[task])
                if task==k: assert result==initial
                if task==k:
                    # Same project/recipient name and its trusted key, different request.
                    try: ctl[task].read_result(st,wires[exclusive["west"]["task_id"]])
                    except Refusal as exc: assert str(exc)=="DOCUMENT_APPROVAL_SCOPE_MISMATCH"
                    else: raise AssertionError("Another request's read wire was accepted")
                attest.append((project_for(r),result["receipt_sha256"]))
        assert len({x[1] for x in attest})==3
        print(json.dumps({"schema":"JARVIS-M06-OVERLAPPING-COHORT-REVIEW/1",
            "source_pins_validated":len(PINS),"same_store":True,"separately_configured_cohorts":2,
            "both_entered_same_size_preflight":all(it["shared_preflight_entered"] for it in traces),
            "shared_readback_revalidated_without_change":True,"wrong_request_same_recipient_refused":True,
            "shared_lease_count":1,"loser_ran_only_its_next_request":True,"outsider_attempts":0,
            "fresh_worker_finished_remaining":True,"processes_exited":3,"distinct_receipts":3,
            "winner_cohort":winner["role"],"losing_cohort":other["role"],
            "no_route_model_or_oracle":True},sort_keys=True))
    finally:
        f.doCleanups()

if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0 and sys.flags.optimize==0
    source=Path(sys.argv[1]).resolve(strict=True)
    if sys.argv[2:3]==["--worker"]:
        worker(source,Path(sys.argv[3]).resolve(strict=True),sys.argv[4])
    else:
        assert len(sys.argv)==2
        run(source)
