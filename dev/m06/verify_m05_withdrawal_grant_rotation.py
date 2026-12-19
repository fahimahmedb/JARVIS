"""M06 independent local T5: authority rotation after a frame was prepared."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

PINS={
    "dev/m03/document_withdrawal_native_release.py":"6096b927e6556c9bb3e221310e21577df9a4e088",
    "dev/m03/document_withdrawal_with_advice.py":"e93593ab5e986a7cb5331cd0e7cb1dfb5e7e3f85",
    "jarvis/core.py":"b61ec5e8df9a3189d8d0209a041268cc4aa8511e",
    "tests/test_m03_authorized_schedule.py":"fb3b10102e7d040e00905f8492ae5744825d9a84"
}

def gid(b):return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()

def verify(root,m04_src,m05_src):
    root=root.resolve(strict=True)
    for name,pin in PINS.items():
        p=(root/name).resolve(strict=True)
        assert p.is_relative_to(root) and gid(p.read_bytes())==pin,name
    sys.path.insert(0,str(root))
    from dev.m03 import document_withdrawal_native_release as pinned
    from dev.m03.document_withdrawal_with_advice import exact_m04,fixture_scopes,load_exact
    from jarvis.authorized_advice_readback import advice_for_current
    from jarvis.core import Store
    from tests.test_m03_authorized_schedule import lease_ids
    pinned.check_pair(root)
    for name,pin in pinned.FRAME_MODULES.items():
        pinned.check_blob(m05_src/name,pin)
    m04,h=exact_m04(m04_src)
    m05_rel=next(iter(pinned.FRAME_MODULES))
    m05=load_exact(m05_src,"dev.m03._m06_pinned_release",m05_rel,pinned.FRAME_MODULES[m05_rel])
    with tempfile.TemporaryDirectory(prefix="m06-t5-rotate-last-edge-") as directory:
        db,fixtures,old,new,withdraw=fixture_scopes(Path(directory),h)
        a,b=old["controller"],new["controller"]
        assert a.project==b.project and a.task_id!=b.task_id
        group=m04.AdviceWakeSchedule(((a,old["wake"]),(b,new["wake"])))
        with Store(db,fixtures) as store:
            for scope in (old,new):
                assert scope["controller"].admit(store,scope["admit_wire"])["status"]=="PENDING"
            ran=[]
            for _ in range(2):
                out=group.cycle(h.signed.supervisor(store))
                assert out["execution"]["status"]=="DONE_VERIFIED" and out["companion"]==m04.READY
                ran.append(out["execution"]["task_id"])
            assert set(ran)=={a.task_id,b.task_id}
        for scope in (old,new):
            shutil.rmtree(scope["repo"])
        who=h.signed.RECIPIENT
        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            ar=a.read_result(view,old["read"])
            br=b.read_result(view,new["read"])
            assert ar["receipt_sha256"]!=br["receipt_sha256"]
            revisions={"target":1,"control":1,"successor":1}
            def release(scope,e,label):
                ctrl=scope["controller"]
                @contextmanager
                def authority():
                    yield m05.Grant(who,ctrl.task_id,e["receipt_sha256"],revisions[label],scope["read"])
                def advice(c,v,f,**context):
                    return advice_for_current(c,v,f,checkpoint_dir=scope["checkpoint"],**context)
                return m05.NativeRelease(ctrl,view,fence,locked_authority=authority,
                    max_receipt_age=120,max_prepared_age=45,advice_for_current=advice)
            rotating=release(old,ar,"target")
            stable=release(old,ar,"control")
            successor=release(new,br,"successor")
            p,q,n=[r.prepare(who) for r in (rotating,stable,successor)]
            assert p._snap.grant.revision==q._snap.grant.revision==n._snap.grant.revision==1
            assert p._html==q._html and b"avis-justification-" in p._html and b"avis-justification-" in n._html
            new_body=n._html
            tries=[]
            def must_not_emit(*args):
                tries.append(args)
                raise AssertionError("crossed preparation emitted")
            try:
                successor.handoff(who,p,must_not_emit)
            except m05.AlreadyHandedOff:
                pass
            else:
                raise AssertionError("another request reused a prepared frame")
            assert not tries and p._pending is True
            with Store(db,fixtures) as commands:
                assert a.withdraw(commands,withdraw)["status"]=="RETIRED_HISTORY_PRESERVED"
            revisions["target"]=2
            delivered={}
            def send_once(label,gate,prepared):
                def out(status,headers,html):
                    assert status==200 and ("Cache-Control","private, no-store, max-age=0") in headers
                    assert label not in delivered
                    delivered[label]=html
                gate.handoff(who,prepared,out)
            send_once("rotated_prepared",rotating,p)
            send_once("unchanged_grant_prepared",stable,q)
            fresh=rotating.prepare(who)
            assert fresh._snap.grant.revision==2 and b"avis-justification-" not in fresh._html
            send_once("fresh_after_rotation",rotating,fresh)
            send_once("successor",successor,n)
            assert delivered["rotated_prepared"]==m05.UNAVAILABLE
            ordinary=delivered["unchanged_grant_prepared"]
            assert ordinary!=m05.UNAVAILABLE and ordinary==delivered["fresh_after_rotation"]
            assert b"avis-justification-" not in ordinary and b"git.source" not in ordinary
            assert a.task_id.encode() not in ordinary and ar["receipt_sha256"].encode() not in ordinary
            assert delivered["successor"]==new_body
            try:
                rotating.handoff(who,p,must_not_emit)
            except m05.AlreadyHandedOff:
                pass
            else:
                raise AssertionError("rotation frame replayed")
            assert not tries
            assert a.read_result(view,old["read"])==ar and b.read_result(view,new["read"])==br
            assert len(lease_ids(view))==2 and len(view.status()["receipts"])==2
            assert not view.status()["global_stop"] and not any(p["stopped"] for p in view.status()["projects"])
            print(json.dumps({"schema":"JARVIS-M06-T5-ROTATED-PREPARED-FRAME-DEV/1",
                "stage_source_blobs_validated":len(PINS)+len(pinned.PAIR)+len(pinned.FRAME_MODULES)+2,
                "same_exact_two_fixture_requests_and_native_receipts":True,
                "retirement_after_prepare":True,"fresh_application_grant_revision":2,
                "other_task_crossed_preparation_refused_before_emit":True,
                "stale_preparation_after_retirement_and_rotation":"UNAVAILABLE_NO_COUNTS",
                "same_grant_without_rotation_after_retirement":"FACTS_ONLY",
                "fresh_preparation_under_current_grant":"SAME_FACTS_ONLY",
                "successor_frame_unchanged":True,"replay_refused":True,
                "frame_sha256":{k:hashlib.sha256(v).hexdigest() for k,v in delivered.items()},
                "admissible_handoffs":len(delivered),"native_leases":2,
                "never_started_sockets_browser_model_or_oracle":True},sort_keys=True))

if __name__=="__main__":
    os.umask(0o077)
    assert os.geteuid()>0 and sys.flags.optimize==0 and len(sys.argv)==4
    verify(*(Path(x).resolve(strict=True) for x in sys.argv[1:]))
