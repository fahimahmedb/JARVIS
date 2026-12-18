"""Existing exact M05 NativeRelease, a retired M03 topic, local frames only."""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
from pathlib import Path
import shutil
import tempfile

M03="d2885b05b0d8f3e41f1bba62650bc515c5cdc232"
M05="91151350b37b713eacd14fbbbcde68ae4c848123"
OLD_READBACK="75e6f0f9e0bb5b9aa3ba2a2a9d4965a4ab84f737"
PAIR={
    "jarvis/authorized_documents.py":"7fd8c767984d8dfdd38916ef3cd46e203c80ebce",
    "jarvis/authorized_advice_readback.py":"f95bea5edc7ade85bb3c559712a95e62374f1d83",
}
FRAME_MODULES={
    "dev/m05/lease-readback/native_release.py":"7391cf7524bcc5673ae7c872ad5de986731ed77b",
    "dev/m05/lease-readback/render_lease_document_check.py":"8ff935533b812126f385af8a8791a05dd5d41959",
    "dev/m05/lease-readback/documentary_advice_view.py":"454c55f46cdcdd671939d660b6cd8227a31d79b4",
    "dev/m05/mobile_readback_response.py":"fc3a808858284451b6722cd4bb9427c0da970799",
}


def check_blob(path,expected):
    raw=path.read_bytes()
    oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    if oid!=expected:
        raise ValueError(f"T5_PIN_MISMATCH:{path.name}")
    return raw


def check_pair(candidate):
    for relative,oid in PAIR.items():
        check_blob(candidate/relative,oid)


def test_wrong_pair(candidate,previous):
    old=check_blob(previous,OLD_READBACK)
    with tempfile.TemporaryDirectory(prefix="m03-m05-mixed-source-") as directory:
        root=Path(directory)
        (root/"jarvis").mkdir()
        path_a,path_b=tuple(PAIR)
        (root/path_a).write_bytes((candidate/path_a).read_bytes())
        (root/path_b).write_bytes(old)
        try:
            check_pair(root)
        except ValueError as exc:
            assert str(exc)=="T5_PIN_MISMATCH:authorized_advice_readback.py"
        else:
            raise AssertionError("mixed compatibility pins accepted")
    # Old code is never loaded/executed in this scenario.


def scenario(candidate,m04_src,m05_src,previous):
    check_pair(candidate)
    if previous is not None:
        test_wrong_pair(candidate,previous)
    for relative,oid in FRAME_MODULES.items():
        check_blob(m05_src/relative,oid)

    from dev.m03.document_withdrawal_with_advice import exact_m04,fixture_scopes,load_exact
    from jarvis.authorized_advice_readback import advice_for_current
    from jarvis.core import Store, digest
    from tests.test_m03_authorized_schedule import lease_ids

    m04,helper=exact_m04(m04_src)
    rel=next(iter(FRAME_MODULES))
    m05=load_exact(m05_src,"dev.m03._pinned_fixture_native_release",rel,FRAME_MODULES[rel])
    with tempfile.TemporaryDirectory(prefix="m03-t5-native-frame-") as directory:
        db,fixtures,old_scope,new_scope,withdraw_wire=fixture_scopes(Path(directory).resolve(),helper)
        first,successor=(scope["controller"] for scope in (old_scope,new_scope))
        group=m04.AdviceWakeSchedule(((first,old_scope["wake"]),(successor,new_scope["wake"])))
        assert first.project==successor.project
        with Store(db,fixtures) as store:
            for scope in (old_scope,new_scope):
                assert scope["controller"].admit(store,scope["admit_wire"])["status"]=="PENDING"
            for _ in range(2):
                finished=group.cycle(helper.signed.supervisor(store))
                assert finished["execution"]["status"]=="DONE_VERIFIED" and finished["companion"]==m04.READY
        for scope in (old_scope,new_scope):
            shutil.rmtree(scope["repo"])
        reader=helper.signed.RECIPIENT

        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            def scope_bound_release(scope):
                ctl=scope["controller"]
                current=ctl.read_result(view,scope["read"])
                grant=m05.Grant(reader,ctl.task_id,current["receipt_sha256"],1,scope["read"])
                @contextmanager
                def trusted_dev_auth():
                    yield grant
                def reader_for_scope(c,v,f,**context):
                    return advice_for_current(c,v,f,checkpoint_dir=scope["checkpoint"],**context)
                return current,m05.NativeRelease(ctl,view,fence,locked_authority=trusted_dev_auth,
                    max_receipt_age=120,max_prepared_age=45,advice_for_current=reader_for_scope)
            old_rec,old_release=scope_bound_release(old_scope)
            new_rec,new_release=scope_bound_release(new_scope)
            old_baseline=old_release.prepare(reader)
            pending=old_release.prepare(reader)
            new_before_frame=new_release.prepare(reader)
            new_before_bytes=new_before_frame._html
            before_frames=[]
            def emit_once(status,headers,html):
                assert status==200 and ("Content-Type","text/html; charset=utf-8") in headers
                before_frames.append(html)
            old_release.handoff(reader,old_baseline,emit_once)
            assert len(before_frames)==1 and b"avis-justification-" in before_frames[0]
            assert b"avis-justification-" in pending._html
            assert b"avis-justification-" in new_before_bytes
            with Store(db,fixtures) as commands:
                assert first.withdraw(commands,withdraw_wire)["status"]=="RETIRED_HISTORY_PRESERVED"
            frames=[]
            def emit_after(status,headers,html):
                assert status==200 and ("Cache-Control","private, no-store, max-age=0") in headers
                frames.append(html)
            old_release.handoff(reader,pending,emit_after)
            expected_facts=m05.RENDER(old_rec,expected_task_id=first.task_id,
                  expected_receipt=old_rec["receipt_sha256"],authorized=True,decision_first=True,
                  advice_lead=old_release.advice_impl["render_lead"](None))
            assert len(frames)==1 and frames[0]==expected_facts
            assert frames[0]!=before_frames[0] and frames[0]!=m05.UNAVAILABLE
            assert b"avis-justification-" not in frames[0] and b"git.source" not in frames[0]
            try:
                old_release.handoff(reader,pending,emit_after)
            except m05.AlreadyHandedOff:
                pass
            else:
                raise AssertionError("retired frame could emit twice")
            assert len(frames)==1
            old_release.handoff(reader,old_release.prepare(reader),emit_after)
            assert len(frames)==2 and frames[1]==frames[0]
            new_release.handoff(reader,new_before_frame,emit_after)
            assert len(frames)==3 and frames[2]==new_before_bytes
            assert old_rec==first.read_result(view,old_scope["read"])
            assert new_rec==successor.read_result(view,new_scope["read"])
            assert len(lease_ids(view))==2 and len(view.status()["receipts"])==2
            assert not view.status()["global_stop"] and not any(p["stopped"] for p in view.status()["projects"])
            assert old_rec["receipt_sha256"].encode() not in frames[0] and first.task_id.encode() not in frames[0]
            return dict(schema="JARVIS-M03-M05-WITHDRAW-LOCAL-FRAME-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                exact_m03_commit=M03,exact_m05_commit=M05,new_pair_verified=True,
                mixed_pair_rejected_before_use=previous is not None,retired_history_sha256=old_rec["receipt_sha256"],
                new_receipt_sha256=new_rec["receipt_sha256"],stale_prepared_advice_not_emitted=True,
                retirement_replaces_old_with_facts_only=True,new_frame_unchanged=True,
                retired_before_frame_sha256=digest(before_frames[0]),retired_after_frame_sha256=digest(frames[0]),
                other_subject_frame_sha256=digest(frames[2]),actual_local_handoff_calls=4,native_leases=2,
                repeat_emission_refused=True,phone=False,network=False,oracle=False)


if __name__=="__main__":
    import json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exact_m04_source",type=Path)
    parser.add_argument("exact_m05_source",type=Path)
    parser.add_argument("--prior-advice-readback",type=Path)
    opt=parser.parse_args()
    root=Path(__file__).resolve().parents[2]
    print(json.dumps(scenario(root,opt.exact_m04_source,opt.exact_m05_source,opt.prior_advice_readback),
                     sort_keys=True,ensure_ascii=False,separators=(",",":")))
