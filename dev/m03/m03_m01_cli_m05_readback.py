"""DEV only: exact M01 one-shot worker -> M03 signed Store -> M05 local frame."""
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

M01="69c563b24d2f38fb39428df4cdb7d8fe842b4a8f"
M03="7354bf88426ca349b01f10253039593ff5230131"
M05="0b41f41ca79d740bf32ba8cd4c7739b84816dafa"
D1=Path("dev/m01/document-worker-closure")
D5=Path("dev/m05/lease-readback")
P1={
  str(D1/"probe_document_worker.py"):"fda682b29194d3d92615ad0c236d04d1df4eeb5e",
  str(D1/"fixture_worker.py"):"cdf0ff0ee57c4a0d47a63664874a6830a89ab336",
  str(D1/"pins-after.json"):"aa668c9b459259034e3a37542df24fbb060f7cb8",
}
P5={
  str(D5/"native_release.py"):"cc66fa5029b8973f88211dc3fa2dd65f94645be1",
  str(D5/"render_lease_document_check.py"):"0df0ba972d327a0a3b94cc31602529face4da2aa",
  "dev/m05/mobile_readback_response.py":"fc3a808858284451b6722cd4bb9427c0da970799",
}

def must(ok, text):
    if not ok:
        raise AssertionError(text)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def exact(root, rel, pin):
    p=root/rel
    must(p.is_file() and p.resolve()==p,"source must be an exact non-link regular file")
    raw=p.read_bytes()
    oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    must(oid==pin, "source pin mismatch "+str(rel))
    return raw

def module(name,p):
    spec=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m
    spec.loader.exec_module(m)
    return m

def release(image,overlay,state,pin):
    must(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
        and not any(os.isatty(fd) for fd in (0,1,2)),"separate noninteractive release process required")
    sys.path.insert(0,str(image))
    from jarvis.core import Store, canonical
    fw=module("m01_worker",image/"fixture_worker.py")
    m5=module("m05_release",overlay/D5/"native_release.py")
    cfg=fw.read_config(state/"worker.json",pin)
    ctrl=fw.controller(state,cfg)
    request=cfg["request"]
    task, recipient=request["task_id"],request["recipient"]
    db=state/"native.db"
    before=db.read_bytes()
    signed_read=(state/"recipient.approval").read_bytes()
    frames=[]
    with Store(db,state/"fixtures") as view,Store(db,state/"fixtures") as fence:
        item=view.db.execute("SELECT generation,evidence FROM receipts WHERE task_id=?", (task,)).fetchone()
        must(item is not None, "no native receipt")
        row=json.loads(item["evidence"])
        subject=m5.Grant(recipient,task,row["receipt_sha256"],1,signed_read)
        current=[subject]

        @contextmanager
        def authority():
            # The outer server identity is simulated, never user-supplied.
            # The receipt authority inside M03 is actual Ed25519 verification.
            yield current[0]

        route=m5.NativeRelease(ctrl,view,fence,locked_authority=authority,
                              max_receipt_age=90,max_prepared_age=10)

        def sink(status,headers,html):
            must(status==200 and type(html) is bytes and 0<len(html)<30000,"local frame contract")
            must(any(k.lower()=="cache-control" and "no-store" in v for k,v in headers),"no-store required")
            private=(task,subject.receipt_sha256,recipient,request["owner"],request["repository"],request["commit"])
            must(all(v.encode() not in html for v in private),"private fields escaped")
            frames.append(html)
            return sha(html)

        expected=dict(documents=7,queries=19,matched_terms=7,distinct_matched_lines=7,total_occurrences=14)
        wire=ctrl.read_result(view,signed_read)
        must(wire["task_id"]==task and wire["receipt_sha256"]==subject.receipt_sha256
            and all(wire["result"][k]==v for k,v in expected.items()),"same signed result and fixture counts required")
        p=route.prepare(recipient)
        seen={"accepted":route.handoff(recipient,p,sink)}
        must(frames[-1]!=m5.UNAVAILABLE and frames[-1]==m5.RENDER(wire,expected_task_id=task,
            expected_receipt=subject.receipt_sha256,authorized=True,decision_first=True),"wrong frame for this receipt")
        try:
            route.handoff(recipient,p,sink)
        except m5.AlreadyHandedOff:
            must(len(frames)==1,"one prepared frame emitted twice")
        else:
            raise AssertionError("repeated handoff was accepted")
        must(before==db.read_bytes(),"nominal readback changed stored queue bytes")
        wrong="different-fixture-subject"
        seen["wrong_recipient"]=route.handoff(wrong,route.prepare(wrong),sink)
        must(frames[-1]==m5.UNAVAILABLE,"wrong recipient saw a result")
        p=route.prepare(recipient)
        current[0]=None
        seen["revoked"]=route.handoff(recipient,p,sink)
        must(frames[-1]==m5.UNAVAILABLE and before==db.read_bytes(),"revoked readback leaked or wrote")
        current[0]=subject
        p=route.prepare(recipient)
        with Store(db,state/"fixtures") as control:
            control.stop(ctrl.project)
            control.stop(ctrl.project,value=False)
        seen["stop_then_resume"]=route.handoff(recipient,p,sink)
        must(frames[-1]==m5.UNAVAILABLE,"prepared view escaped through STOP-RESUME")
        final=view.db.execute("SELECT generation,evidence FROM receipts WHERE task_id=?", (task,)).fetchone()
        t=view.db.execute("SELECT attempts,status FROM tasks WHERE id=?", (task,)).fetchone()
        count=view.db.execute("SELECT count(*) FROM events WHERE task_id=? AND kind='LEASED'", (task,)).fetchone()[0]
        must(dict(final)==dict(item) and item["generation"]==1 and t["attempts"]==count==1
             and t["status"]=="DONE_VERIFIED","readback or STOP replayed or replaced native receipt")
        print(canonical(dict(scope="M01_FIXED_SYNTHETIC_L06_SHAPE",project=ctrl.project,task_id=task,
            generation=1,attempts=1,receipt_sha256=subject.receipt_sha256,observed=expected,
            local_frame_sha256=seen,repeated_handoff_refused=True,receipt_after_stop_resume_unchanged=True,
            same_store_inode=True,recorded_leases=count,m05_read_only_nominal=True,sink="LOCAL_MEMORY_ONLY")))

def run(refs):
    os.umask(0o077)
    ref03,ref01,ref05=[Path(a).resolve(strict=True) for a in refs]
    for root, pins in ((ref01,P1),(ref05,P5)):
        for path,oid in pins.items():
            exact(root,path,oid)
    hm=str(D1/"probe_document_worker.py")
    wn=str(D1/"fixture_worker.py")
    pm=str(D1/"pins-after.json")
    h=module("m01_probe",ref01/hm)
    pins=json.loads(exact(ref01,pm,P1[pm]))
    must(pins["candidate"]==M03,"M03 closure wrong")
    with tempfile.TemporaryDirectory(prefix="m03-cli-m05-join-") as directory:
        work=Path(directory).resolve()
        image,overlay,state=[work/a for a in ("app","m05","dev-state")]
        h.stage(ref03,pins,image)
        entry=image/"fixture_worker.py"
        entry.write_bytes(exact(ref01,wn,P1[wn]))
        for path,oid in P5.items():
            dest=overlay/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(exact(ref05,path,oid))
        sys.path.insert(0,str(image))
        f=h.document_tool_open(image/h.TEST)
        state.mkdir(mode=0o700)
        req,shape=h.prepare(f,state/"synthetic",h.SIZES)
        f._command([f.GIT,"-c","protocol.file.allow=always","clone","--bare","--no-local",
                    str(state/"synthetic"),str(state/"git-bare")])
        shutil.rmtree(state/"synthetic")
        (state/"fixtures").mkdir(mode=0o700)
        db=state/"native.db"
        with f.Store(db,state/"fixtures",create=True):
            pass
        s=db.stat()
        (state/"state.json").write_text(f.canonical(dict(db_identity=[s.st_dev,s.st_ino],request=req,
                                        bare=True,scope_sizes=True,max_file_bytes=661023)))
        with tempfile.TemporaryDirectory(prefix="keys-",dir=work) as secret:
            owner=f.setup_key(Path(secret),state/"owner.public.pem","owner")
            recv=f.setup_key(Path(secret),state/"recipient.public.pem","recipient")
            (state/"owner.approval").write_bytes(f.signed(owner,f.claims("admit",req)))
            (state/"recipient.approval").write_bytes(f.signed(recv,f.claims("read",req)))
        conf=dict(schema="JARVIS-M01-DOC-WORKER-DEV/1",uid=os.geteuid(),
            database_device_inode=[s.st_dev,s.st_ino],owner_key_sha256=f.make_verifier(state/"owner.public.pem").public_key_sha256,
            recipient_key_sha256=f.make_verifier(state/"recipient.public.pem").public_key_sha256,
            audience=f.AUDIENCE,request=req,max_file_bytes=661023)
        raw=(json.dumps(conf,sort_keys=True)+"\n").encode()
        (state/"worker.json").write_bytes(raw)
        pin=sha(raw)
        result,p=h.invoke([ref01/hm,"--child","submit",image,state],work)
        producer=json.loads(result)
        must(producer["process_group_is_own"] and producer["refused"] is None
            and all(pins["files"].get(k)==v for k,v in producer["loaded"].items())
            and json.loads((state/"submitted.json").read_text())["status"]=="PENDING","signed producer did not finish")
        (state/"owner.approval").unlink()
        result,w=h.invoke([entry,"wake","--dev-state",state,"--configuration-sha256",pin],work)
        worker=json.loads(result)
        must(worker["last_result"]=="DONE_VERIFIED" and worker["verified"]==1
             and worker["wake"]==1 and worker["phase"]=="EXITED","actual M01 CLI did not finish")
        result,v=h.invoke([Path(__file__).resolve(),"--readback",image,overlay,state,pin],work)
        proof=json.loads(result)
        must(len({x["pid"] for x in (p,w,v)})==3 and all(x["process_group_clean"] for x in (p,w,v)),
             "three isolated and clean process groups required")
        proof.update(input_total_bytes=sum(shape),producer_finished_before_wake=True,
            signed_worker_closed_before_m05=True,distinct_process_groups=True, oracle=False,
            private_transport=False,synthetic_server_authority=True,m01_source=M01,m03_source=M03,m05_source=M05,
            m01_cli=f"EXIT_{w['exit']}",m05_protocol="memory-frame only")
    must(not work.exists(),"private staging cleanup failed")
    proof["private_scratch_removed"]=True
    print(json.dumps(proof,sort_keys=True,indent=2))

if __name__=="__main__":
    if len(sys.argv)==6 and sys.argv[1]=="--readback":
        release(Path(sys.argv[2]),Path(sys.argv[3]),Path(sys.argv[4]),sys.argv[5])
    elif len(sys.argv)==4:
        run(sys.argv[1:])
    else:
        raise SystemExit("usage: m03_m01_cli_m05_readback.py <M03 source> <M01 source> <M05 source>")
