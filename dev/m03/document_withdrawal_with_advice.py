"""One exact M04 consumer rehearsal: withdrawn advice vs new task in the same project."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

from jarvis.authorized_documents import ORIGIN
from jarvis.core import Store, Refusal, canonical, digest
from tests.test_m03_document_withdrawal import signed_withdrawal

M04_COMMIT="07ca3e2f8f03381d481637343cba423905c8ade3"
WAKE_BLOB="dca6907e75d44fb6187552510922e047c520ae0e"
FIXTURE_BLOB="9b59c7e12d3f94f20d36ebaa4c40e6419ffe853d"


def load_exact(root,module,relative,oid):
    path=root/relative
    raw=path.read_bytes()
    blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    if blob!=oid:
        raise ValueError(f"M04 pinned source mismatch: {relative}")
    spec=importlib.util.spec_from_file_location(module,path)
    mod=importlib.util.module_from_spec(spec)
    sys.modules[module]=mod
    spec.loader.exec_module(mod)
    pkg,_,leaf=module.rpartition(".")
    setattr(sys.modules[pkg],leaf,mod)
    return mod


def exact_m04(root):
    import dev.m04
    m04=load_exact(root,"jarvis.authorized_advice_wake","jarvis/authorized_advice_wake.py",WAKE_BLOB)
    helpers=load_exact(root,"dev.m04.two_project_advice_schedule_fixture",
                       "dev/m04/two_project_advice_schedule_fixture.py",FIXTURE_BLOB)
    return m04,helpers


def fixture_scopes(temp,helpers):
    signed=helpers.signed
    source_a=temp/"old"
    source_b=temp/"new"
    fixtures=temp/"fixtures"
    for path in (source_a,source_b,fixtures):
        path.mkdir(mode=0o700)
    db=temp/"native.db"
    with Store(db,fixtures,create=True):
        pass
    captured=[]
    original_sign=signed.signed
    def signing(key,claims):
        raw=original_sign(key,claims)
        if claims["action"]=="admit":
            req=claims["request"]
            origin=dict(kind=ORIGIN,envelope=json.loads(raw),request_sha256=digest(canonical(req).encode()))
            w={k:claims[k] for k in ("project","audience","principal","issued_at","expires_at")}
            w.update(action="withdraw",task_id=req["task_id"],origin_sha256=digest(canonical(origin).encode()))
            captured.append(signed_withdrawal(key,w))
        return raw
    project="fixture-release-project"
    with patch.object(signed,"signed",side_effect=signing):
        obsolete=helpers.setup_scope(source_a,db,project,"contradiction")
    replacement=helpers.setup_scope(source_b,db,project,"copy")
    assert len(captured)==1 and not any(p.name=="fixture-keys" for p in temp.rglob("*"))
    return db,fixtures,obsolete,replacement,captured[0]


def run(root):
    m04,helpers=exact_m04(root)
    from jarvis.authorized_advice_readback import BOUND, advice_for_current
    signed=helpers.signed
    with tempfile.TemporaryDirectory(prefix="m03-m04-advice-withdraw-") as directory:
        db,fixtures,obsolete,replacement,withdraw_wire=fixture_scopes(Path(directory).resolve(),helpers)
        old=obsolete["controller"]
        new=replacement["controller"]
        assert old.task_id!=new.task_id and old.project==new.project
        group=m04.AdviceWakeSchedule(((old,obsolete["wake"]),(new,replacement["wake"])))
        prepare=m04.prepare_with_summary
        did_withdraw=[]
        with Store(db,fixtures) as store:
            assert old.admit(store,obsolete["admit_wire"])["status"]=="PENDING"
            def switch_after_real_preparation(request,*args,**kwargs):
                outcome=prepare(request,*args,**kwargs)
                if request["task_id"]==old.task_id:
                    assert outcome[0] is not None
                    with Store(db,fixtures) as edit:
                        withdrawal=old.withdraw(edit,withdraw_wire)
                        assert withdrawal["status"]=="WITHDRAWN_EFFECT_UNKNOWN"
                        status=new.admit(edit,replacement["admit_wire"])
                        assert status["status"]=="PENDING"
                        cur=edit.status()
                        assert not cur["global_stop"] and not any(p["stopped"] for p in cur["projects"])
                    did_withdraw.append(withdrawal)
                return outcome
            with patch.object(m04,"prepare_with_summary",side_effect=switch_after_real_preparation):
                first=group.cycle(signed.supervisor(store))
            assert len(did_withdraw)==1
            assert first["execution"]==dict(status="BLOCK",task_id=old.task_id,
                                            reason="DOCUMENT_OWNER_WITHDRAWN_EFFECT_UNKNOWN")
            assert first["companion"]==m04.NONE and not any(obsolete["checkpoint"].iterdir())
            assert obsolete["wake"]._prepared is None and not obsolete["wake"]._active
        with Store(db,fixtures) as store:
            second=group.cycle(signed.supervisor(store))
            assert second["execution"]["task_id"]==new.task_id and second["companion"]==m04.READY
            assert group.cycle(signed.supervisor(store))["companion"]==m04.NONE
            assert [r["task_id"] for r in store.status()["receipts"]]==[new.task_id]
            assert [r[0] for r in store.db.execute("SELECT task_id FROM events WHERE kind='LEASED' ORDER BY seq")
                    ]==[old.task_id,new.task_id]
            assert not any(obsolete["checkpoint"].iterdir())
        for s in (obsolete,replacement):
            shutil.rmtree(s["repo"])
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            try:
                old.read_result(view,obsolete["read"])
            except Refusal as exc:
                assert str(exc)=="DOCUMENT_RESULT_NOT_AVAILABLE"
            else:
                raise AssertionError("obsolete result remained visible")
            readback=new.read_result(view,replacement["read"])
            result=advice_for_current(new,view,fence,signed_read=replacement["read"],
                current_readback=readback,checkpoint_dir=replacement["checkpoint"],may_release=lambda:True)
            status=result.status
            assert status==BOUND and result.advice["decision"]=="USAGE_REEL_NON_ETABLI"
            git_source=next(x for x in result.advice["outils"] if x["outil"]=="git.source")
            cited=[result.resolve(r["source"],r["ligne"]) for r in git_source["test"]["sources"]]
            assert {x["constat"] for x in cited}=={"PASS"}
            return dict(schema="JARVIS-M03-M04-OBJECTIVE-WITHDRAW-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                exact_m04_commit=M04_COMMIT,same_project=True,store_count=1,native_leases=2,turned_off_project=False,
                real_candidate_prepared_then_discarded=True,old_receipt=False,old_companion=False,
                old_effect="UNKNOWN_NOT_REPLAYED",new_approval_separate=True,new_receipt_sha256=readback["receipt_sha256"],
                new_decision=result.advice["decision"],new_git_source_references=len(cited),
                sources_removed_before_readback=True,ios=False,oracle=False,delivery=False)


def retire_completed(root):
    m04,helpers=exact_m04(root)
    from jarvis.authorized_advice_readback import (
        BOUND, COUNT_ONLY, advice_for_current, capture_advice_basis, revalidate_advice_basis,
    )
    from jarvis.authorized_documents import _WITHDRAW_EVENT
    signed=helpers.signed
    with tempfile.TemporaryDirectory(prefix="m03-m04-advice-retire-") as directory:
        db,fixtures,obsolete,replacement,withdraw_wire=fixture_scopes(Path(directory).resolve(),helpers)
        old,new=(scope["controller"] for scope in (obsolete,replacement))
        group=m04.AdviceWakeSchedule(((old,obsolete["wake"]),(new,replacement["wake"])))
        with Store(db,fixtures) as store:
            for scope in (obsolete,replacement):
                assert scope["controller"].admit(store,scope["admit_wire"])["status"]=="PENDING"
            finished=[]
            for _ in range(2):
                out=group.cycle(signed.supervisor(store))
                assert out["execution"]["status"]=="DONE_VERIFIED" and out["companion"]==m04.READY
                finished.append(out["execution"]["task_id"])
            assert set(finished)=={old.task_id,new.task_id}
        for scope in (obsolete,replacement):
            shutil.rmtree(scope["repo"])
        def context(scope,readback):
            return dict(signed_read=scope["read"],current_readback=readback,
                        checkpoint_dir=scope["checkpoint"],may_release=lambda:True)
        files=tuple(sorted(obsolete["checkpoint"].iterdir()))
        precompanion=[f.read_bytes() for f in files]
        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            with fence.tx():
                historical=old.read_result(view,obsolete["read"])
                other=new.read_result(view,replacement["read"])
                old_ctx=context(obsolete,historical)
                new_ctx=context(replacement,other)
                old_before=advice_for_current(old,view,fence,**old_ctx)
                assert old_before.status==BOUND and old_before.advice["decision"]=="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
                new_before=advice_for_current(new,view,fence,**new_ctx)
                assert new_before.status==BOUND and new_before.advice["decision"]=="USAGE_REEL_NON_ETABLI"
                old_basis=capture_advice_basis(old,view,fence,authority_revision=1,**old_ctx)
                assert old_basis is not None
        # A calculation could be in flight, with no writer held, at this point.
        with Store(db,fixtures) as owner_update:
            assert old.withdraw(owner_update,withdraw_wire)["status"]=="RETIRED_HISTORY_PRESERVED"
            assert old.withdraw(owner_update,withdraw_wire)["status"]=="NO_CHANGE_REQUIRED"
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            assert old.read_result(view,obsolete["read"])==historical
            assert view.db.execute("SELECT COUNT(*) FROM events WHERE task_id=? AND kind=?",
                                   (old.task_id,_WITHDRAW_EVENT)).fetchone()[0]==1
            old_now=advice_for_current(old,view,fence,**old_ctx)
            deferred=revalidate_advice_basis(old_basis,old,view,fence,authority_revision=1,**old_ctx)
            assert old_now.status==deferred.status==COUNT_ONLY
            assert old_now.advice is old_now.resolve is deferred.advice is deferred.resolve is None
            assert old_now.readback==deferred.readback==historical
            new_now=advice_for_current(new,view,fence,**new_ctx)
            assert new_now.status==BOUND and canonical(new_now.advice)==canonical(new_before.advice)
            proof=next(x for x in new_now.advice["outils"] if x["outil"]=="git.source")
            refs=[new_now.resolve(r["source"],r["ligne"]) for r in proof["test"]["sources"]]
            assert {x["constat"] for x in refs}=={"PASS"}
            assert [f.read_bytes() for f in files]==precompanion
            assert not view.status()["global_stop"] and not any(p["stopped"] for p in view.status()["projects"])
            assert view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            return dict(schema="JARVIS-M03-M04-ADVICE-RETIREMENT-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                exact_m04_commit=M04_COMMIT,same_project=True,store_count=1,native_leases=2,turned_off_project=False,
                old_receipt_preserved_sha256=historical["receipt_sha256"],old_companion_bytes_unchanged=True,
                old_advice_now="COUNT_ONLY",old_basis_in_new_fence="COUNT_ONLY",new_receipt_sha256=other["receipt_sha256"],
                new_decision=new_now.advice["decision"],new_git_source_references=len(refs),
                sources_removed_before_retirement=True,ios=False,oracle=False,delivery=False)


def retire_at_seal(root):
    m04,helpers=exact_m04(root)
    from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
    signed=helpers.signed
    with tempfile.TemporaryDirectory(prefix="m03-m04-advice-retire-at-seal-") as directory:
        db,fixtures,obsolete,replacement,withdraw_wire=fixture_scopes(Path(directory).resolve(),helpers)
        old,new=(scope["controller"] for scope in (obsolete,replacement))
        group=m04.AdviceWakeSchedule(((old,obsolete["wake"]),(new,replacement["wake"])))
        seal=m04.AdviceWake._seal
        cut=[]
        with Store(db,fixtures) as store:
            assert old.admit(store,obsolete["admit_wire"])["status"]=="PENDING"
            def retire_after_commit(wake,store,control,slot):
                if control is old:
                    assert not store.db.in_transaction
                    with Store(db,fixtures) as reread:
                        historical=old.read_result(reread,obsolete["read"])
                        assert old.withdraw(reread,withdraw_wire)["status"]=="RETIRED_HISTORY_PRESERVED"
                        assert new.admit(reread,replacement["admit_wire"])["status"]=="PENDING"
                    cut.append(historical)
                return seal(wake,store,control,slot)
            with patch.object(m04.AdviceWake,"_seal",retire_after_commit):
                first=group.cycle(signed.supervisor(store))
            assert first["execution"]["task_id"]==old.task_id and first["execution"]["status"]=="DONE_VERIFIED"
            assert first["companion"]==m04.FACTS and not any(obsolete["checkpoint"].iterdir())
            assert len(cut)==1
            next=group.cycle(signed.supervisor(store))
            assert next["execution"]["task_id"]==new.task_id and next["companion"]==m04.READY
        for scope in (obsolete,replacement):
            shutil.rmtree(scope["repo"])
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            states={}
            for scope in (obsolete,replacement):
                ctl=scope["controller"]
                returned=ctl.read_result(view,scope["read"])
                states[ctl.task_id]=advice_for_current(ctl,view,fence,signed_read=scope["read"],
                    current_readback=returned,checkpoint_dir=scope["checkpoint"],may_release=lambda:True)
            assert states[old.task_id].status==COUNT_ONLY and states[old.task_id].readback==cut[0]
            assert states[new.task_id].status==BOUND
            assert view.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            assert not any(obsolete["checkpoint"].iterdir())
            return dict(schema="JARVIS-M03-M04-ADVICE-RETIREMENT-AT-SEAL-DEV/1",scope="SYNTHETIC_GIT_ONLY",
                exact_m04_commit=M04_COMMIT,same_project=True,store_count=1,native_leases=2,
                retirement_after_actual_document_commit=True,old_companion_published=False,
                old_receipt_preserved_sha256=cut[0]["receipt_sha256"],
                new_receipt_sha256=states[new.task_id].readback["receipt_sha256"],
                new_decision=states[new.task_id].advice["decision"],ios=False,oracle=False,delivery=False)


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("exact_m04_source",type=Path)
    actions=args.add_mutually_exclusive_group()
    actions.add_argument("--retire-completed",action="store_true")
    actions.add_argument("--retire-at-seal",action="store_true")
    conf=args.parse_args()
    action=retire_completed if conf.retire_completed else retire_at_seal if conf.retire_at_seal else run
    print(canonical(action(conf.exact_m04_source)))
