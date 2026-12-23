"""Only DEV: two authored documentary opinions over one real signed Store."""
import tempfile
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import shutil

from dev.m01.document_ed25519 import make_verifier
from dev.m04.bound_tool_advice_fixture import make
from dev.m04.git_document_fixture import make_local_git_adapter, make_local_git_exact_loader, make_local_git_size_inspector
from jarvis.authorized_advice_readback import BOUND, COUNT_ONLY, advice_for_current
from jarvis import authorized_advice_wake as companion_runtime
from jarvis.authorized_advice_wake import AdviceWake, AdviceWakeSchedule, READY
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import (
    LEASE_OWNER, _ALTERNATIVE_EVENT, AuthorizedDocuments, DocumentSizePolicy, admit_document_alternative,
    build_request, capture_document_alternative_basis,
)
from jarvis.core import Store, Refusal, canonical
from tests import test_m03_authorized_documents as signed


def setup_scope(root, db, project, mode):
    home = root/project
    home.mkdir(mode=0o700)
    checkpoint = home/"private-companion"
    checkpoint.mkdir(mode=0o700)
    repo, draft, _ = make(home,mode=mode)
    req = build_request(project=project, owner=signed.OWNER, recipient=signed.RECIPIENT,
                         repository=f"fixture/{project}", commit=draft["commit"], files=draft["files"])
    keys = home/"fixture-keys"
    keys.mkdir(mode=0o700)
    owner = signed.setup_key(keys,home/"owner.pub","owner")
    recipient = signed.setup_key(keys,home/"recipient.pub","recipient")
    admit_wire = signed.signed(owner,dict(signed.claims("admit",req),project=project))
    read = signed.signed(recipient,dict(signed.claims("read",req),project=project))
    owner.unlink()
    recipient.unlink()
    keys.rmdir()

    def reader(bound,running):
        assert bound==req
        return make_local_git_adapter(repo,req["repository"],req["commit"],running,max_file_bytes=L06_MAX_FILE)

    def load_exact(bound):
        assert bound==req
        return make_local_git_exact_loader(repo,req["commit"],max_file_bytes=L06_MAX_FILE)

    wake = AdviceWake(checkpoint_dir=checkpoint,reader_factory=reader,load_exact=load_exact,
                      maximum=L06_MAX_FILE,count_only_if_basis_missing=True)
    inspector = make_local_git_size_inspector(repo,req["repository"],req["commit"])
    metadata = db.stat()
    controller = AuthorizedDocuments(project=project, request=req, audience=signed.AUDIENCE,
        db_path=db, db_identity=(metadata.st_dev,metadata.st_ino),service_uid=metadata.st_uid,
        trusted_owner_verify=make_verifier(home/"owner.pub"),
        trusted_recipient_verify=make_verifier(home/"recipient.pub"),
        reader_factory=wake.reader_factory,
        size_policy=DocumentSizePolicy(inspector,max_file_bytes=L06_MAX_FILE))
    return dict(project=project,repo=repo,checkpoint=checkpoint,controller=controller,wake=wake,
                admit_wire=admit_wire,read=read,home=home)


def test_group():
    with tempfile.TemporaryDirectory(prefix="m04-advice-prj-") as directory:
        root=Path(directory).resolve()
        db=root/"native.db"
        fixtures=root/"fixtures"
        fixtures.mkdir(mode=0o700)
        with Store(db,fixtures,create=True):
            pass
        alpha=setup_scope(root,db,"fixture-alpha","contradiction")
        beta=setup_scope(root,db,"fixture-beta","copy")

        group=AdviceWakeSchedule(tuple((a["controller"],a["wake"]) for a in (alpha,beta)))
        with Store(db,fixtures) as store:
            for scope in (alpha,beta):
                assert scope["controller"].admit(store,scope["admit_wire"])["status"]=="PENDING"
            # Misconfigured common checkpoint and crossed factory must not claim anything.
            with unittest.TestCase().assertRaisesRegex(Refusal,"INVALID_DOCUMENT_COMPANION_SCHEDULE"):
                AdviceWakeSchedule(((alpha["controller"],beta["wake"]),))
            beta["wake"]._directory=alpha["checkpoint"]
            try:
                with unittest.TestCase().assertRaisesRegex(Refusal,"INVALID_DOCUMENT_COMPANION_SCHEDULE"):
                    group.cycle(signed.supervisor(store))
            finally:
                beta["wake"]._directory=beta["checkpoint"]
            assert store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==0
            assert all(not any(scope["checkpoint"].iterdir()) for scope in (alpha,beta))
            completed_scope_task_ids=set()
            for _ in range(2):
                out=group.cycle(signed.supervisor(store))
                t=out["execution"]["task_id"]
                assert out["execution"]["status"]=="DONE_VERIFIED" and out["companion"]==READY
                assert t in {alpha["controller"].task_id,beta["controller"].task_id} and t not in completed_scope_task_ids
                completed_scope_task_ids.add(t)
                for scope in (alpha,beta):
                    chosen=scope["controller"].task_id in completed_scope_task_ids
                    assert (scope["checkpoint"]/"controller-pins").exists()==chosen
                    assert (scope["checkpoint"]/"sealed-checkpoint").exists()==chosen
            assert store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            assert len(store.status()["receipts"])==2
        for scope in (alpha,beta):
            shutil.rmtree(scope["repo"])  # only this disposable synthetic mirror

        def advice(scope, native, view, fence, *, checkpoint=None):
            return advice_for_current(scope["controller"],view,fence,signed_read=scope["read"],
                current_readback=native,checkpoint_dir=scope["checkpoint"] if checkpoint is None else checkpoint,
                may_release=lambda:True)

        before=db.read_bytes()
        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            with fence.tx():
                a=alpha["controller"].read_result(view,alpha["read"])
                b=beta["controller"].read_result(view,beta["read"])
                assert a["result"]==b["result"] and a["receipt_sha256"]!=b["receipt_sha256"]
                assert a["result"]["documents"]==7 and a["result"]["queries"]==19
                cases=((alpha,a,beta,"ABSTENTION_SUR_PREUVES_CONTRADICTOIRES",{"PASS","FAIL"}),
                       (beta,b,alpha,"USAGE_REEL_NON_ETABLI",{"PASS"}))
                for scope,native,other,decision,facts in cases:
                    observed=advice(scope,native,view,fence)
                    assert observed.status==BOUND and observed.advice["decision"]==decision, observed
                    one=next(row for row in observed.advice["outils"] if row["outil"]=="git.source")
                    resolved=[observed.resolve(r["source"],r["ligne"]) for r in one["test"]["sources"]]
                    assert {r["constat"] for r in resolved}==facts
                    assert all(r["outil"]=="git.source" and r["etape"]=="TEST" for r in resolved)
                    assert advice(scope,native,view,fence,checkpoint=other["checkpoint"]).status==COUNT_ONLY
                    with unittest.TestCase().assertRaises(Refusal):
                        scope["controller"].read_result(view,other["read"])
                    if scope is alpha:
                        old_selector=observed.resolve
                        old_ref=one["test"]["sources"][0]
            with unittest.TestCase().assertRaises(Refusal):
                old_selector(old_ref["source"],old_ref["ligne"])
        assert db.read_bytes()==before

        with Store(db,fixtures) as view,Store(db,fixtures) as fence:
            with Store(db,fixtures) as brake:
                brake.stop(alpha["project"])
            with fence.tx():
                with unittest.TestCase().assertRaises(Refusal):
                    alpha["controller"].read_result(view,alpha["read"])
                assert advice(beta,b,view,fence).status==BOUND
        return dict(scope="TWO_SYNTHETIC_L06_SUBJECTS_SAME_DEV_STORE",same_literal_counts=True,
            separate_receipts=True, alpha_justifications=["FAIL","PASS"],beta_justifications=["PASS"],
            refused_shared_directory_before_claim=True,refused_crossed_reader=True,
            crossed_companions_return_counts_only=True,crossed_recipient_reads_refused=True,
            stale_reference_refused=True,peer_advice_survives_other_project_stop=True,
            per_subject_attempts=[1,1],native_receipts=2,
            sources_removed_before_advice_readback=True,model=False,oracle=False,delivery=False)


def after_prepared_candidate_then_stop():
    with tempfile.TemporaryDirectory(prefix="m04-advice-prj-stop-") as directory:
        root=Path(directory).resolve()
        db=root/"native.db"
        fixtures=root/"fixtures"
        fixtures.mkdir(mode=0o700)
        with Store(db,fixtures,create=True):
            pass
        alpha=setup_scope(root,db,"fixture-alpha","contradiction")
        beta=setup_scope(root,db,"fixture-beta","copy")
        both=sorted((alpha,beta),key=lambda p:p["controller"].task_id)
        interrupted,peer=both
        cut_id=interrupted["controller"].task_id
        peer_id=peer["controller"].task_id
        group=AdviceWakeSchedule(tuple((a["controller"],a["wake"]) for a in both))
        original=companion_runtime.prepare_with_summary
        prepared_cut=0

        def stop_after_verified(request,*args,**kwargs):
            nonlocal prepared_cut
            result=original(request,*args,**kwargs)
            if request["task_id"]==cut_id:
                assert result[0] is not None
                prepared_cut+=1
                with Store(db,fixtures) as brake:
                    brake.stop(interrupted["project"])
                    brake.stop(interrupted["project"],False)
            return result

        with Store(db,fixtures) as store:
            for scope in both:
                assert scope["controller"].admit(store,scope["admit_wire"])["status"]=="PENDING"
            with patch.object(companion_runtime,"prepare_with_summary",stop_after_verified):
                torn=group.cycle(signed.supervisor(store))
            assert prepared_cut==1
            assert torn["execution"]==dict(status="BLOCK",task_id=cut_id,reason="STOP_EFFECT_OUTCOME_UNKNOWN")
            assert torn["companion"]==companion_runtime.NONE and not any(interrupted["checkpoint"].iterdir())
            assert interrupted["wake"]._prepared is None and not interrupted["wake"]._active
            safe=group.cycle(signed.supervisor(store))
            assert safe["execution"]["task_id"]==peer_id and safe["companion"]==READY
            assert {r["task_id"] for r in store.status()["receipts"]}=={peer_id}
            assert store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            assert not any(interrupted["checkpoint"].iterdir())
            assert group.cycle(signed.supervisor(store))["companion"]==companion_runtime.NONE
        for scope in both:
            shutil.rmtree(scope["repo"])
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            live=peer["controller"].read_result(view,peer["read"])
            matched=advice_for_current(peer["controller"],view,fence,signed_read=peer["read"],
                current_readback=live,checkpoint_dir=peer["checkpoint"],may_release=lambda:True)
            assert matched.status==BOUND
            outcome=next(r for r in matched.advice["outils"] if r["outil"]=="git.source")
            own={"FAIL","PASS"} if peer is alpha else {"PASS"}
            assert {matched.resolve(r["source"],r["ligne"])["constat"] for r in outcome["test"]["sources"]}==own
            with unittest.TestCase().assertRaises(Refusal):
                interrupted["controller"].read_result(view,interrupted["read"])
        return dict(scope="TWO_SYNTHETIC_L06_SUBJECTS_SAME_DEV_STORE", candidate_prepared_before_stop=True,
            stopped_advice_or_receipt_present=False, prepared_slot_cleared=True, peer_own_advice_read_back=True,
            one_lease_per_subject=True, source_reopened=False, replay=False, model=False, oracle=False, delivery=False)


def separately_signed_continuation():
    with tempfile.TemporaryDirectory(prefix="m04-advice-prj-independent-") as directory:
        root=Path(directory).resolve()
        db=root/"native.db"
        fixtures=root/"fixtures"
        fixtures.mkdir(mode=0o700)
        with Store(db,fixtures,create=True):
            pass
        alpha=setup_scope(root,db,"fixture-alpha","contradiction")
        beta=setup_scope(root,db,"fixture-beta","copy")
        a,b=alpha["controller"],beta["controller"]
        group=AdviceWakeSchedule(((a,alpha["wake"]),(b,beta["wake"])))
        with Store(db,fixtures) as store:
            assert a.admit(store,alpha["admit_wire"])["status"]=="PENDING"
            leased=store.claim(LEASE_OWNER,allowed_projects=(a.project,),_authorized_documents=a)
            assert leased["id"]==a.task_id
            store.stop(a.project)
            basis=capture_document_alternative_basis(store,a)
            old_status=store.db.execute("SELECT status,attempts,generation,reason FROM tasks WHERE id=?",
                                        (a.task_id,)).fetchone()
            assert old_status["status"]=="BLOCK" and old_status["reason"]=="STOP_EFFECT_OUTCOME_UNKNOWN"
            assert admit_document_alternative(store,b,beta["admit_wire"],basis)["status"]=="PENDING"
            store.stop(a.project,False)
            out=group.cycle(signed.supervisor(store))
            assert out["execution"]["task_id"]==b.task_id and out["companion"]==READY
            assert group.cycle(signed.supervisor(store))["companion"]==companion_runtime.NONE
            assert not any(alpha["checkpoint"].iterdir())
            assert {r["task_id"] for r in store.status()["receipts"]}=={b.task_id}
            assert store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            assert store.db.execute("SELECT status,attempts,generation,reason FROM tasks WHERE id=?",
                                    (a.task_id,)).fetchone()==old_status
            link=store.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                                  (b.task_id,_ALTERNATIVE_EVENT)).fetchone()
            from jarvis.model import strict_json
            context=strict_json(link["detail"])
            assert context["blocked_task_id"]==a.task_id and context["blocked_effect"]=="UNKNOWN_NOT_REPLAYED"
        shutil.rmtree(alpha["repo"])
        shutil.rmtree(beta["repo"])
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            live=b.read_result(view,beta["read"])
            matched=advice_for_current(b,view,fence,signed_read=beta["read"],current_readback=live,
                checkpoint_dir=beta["checkpoint"],may_release=lambda:True)
            assert matched.status==BOUND and matched.advice["decision"]=="USAGE_REEL_NON_ETABLI"
            item=next(row for row in matched.advice["outils"] if row["outil"]=="git.source")
            [one]=item["test"]["sources"]
            assert matched.resolve(one["source"],one["ligne"])["constat"]=="PASS"
            with unittest.TestCase().assertRaises(Refusal):
                advice_for_current(a,view,fence,signed_read=alpha["read"],current_readback=live,
                    checkpoint_dir=beta["checkpoint"],may_release=lambda:True)
        return dict(scope="TWO_SYNTHETIC_L06_SUBJECTS_SAME_DEV_STORE", independent_signed_successor_only=True,
            predecessor_effect_unknown=True, predecessor_result_not_replayed_or_inferred=True,
            substitute_scope_advice_refused=True,successor_archival_fact="PASS",
            successor_use_not_established=True, one_lease_per_subject=True, native_receipts=1,
            source_reopened=False, model=False, oracle=False, delivery=False)


def optional_companion_not_replaced():
    with tempfile.TemporaryDirectory(prefix="m04-advice-prj-checkpoint-") as directory:
        root=Path(directory).resolve()
        db=root/"native.db"
        fixtures=root/"fixtures"
        fixtures.mkdir(mode=0o700)
        with Store(db,fixtures,create=True):
            pass
        alpha=setup_scope(root,db,"fixture-alpha","contradiction")
        beta=setup_scope(root,db,"fixture-beta","copy")
        a,b=alpha["controller"],beta["controller"]
        group=AdviceWakeSchedule(((a,alpha["wake"]),(b,beta["wake"])))
        # A local half-checkpoint, as after an uncertain earlier private write.
        # It is in synthetic scratch, not a different authority or an input
        # taken from a request. Native result for this distinct trial is separate.
        part=alpha["checkpoint"]/"sealed-checkpoint"
        preserved=b"synthetic unopened previous checkpoint"
        part.write_bytes(preserved)
        part.chmod(0o600)
        with Store(db,fixtures) as store:
            assert a.admit(store,alpha["admit_wire"])["status"]=="PENDING"
            assert b.admit(store,beta["admit_wire"])["status"]=="PENDING"
            observed={}
            for _ in range(2):
                out=group.cycle(signed.supervisor(store))
                assert out["execution"]["status"]=="DONE_VERIFIED"
                observed[out["execution"]["task_id"]]=out["companion"]
            assert observed=={a.task_id:companion_runtime.FACTS,b.task_id:READY}
            assert part.read_bytes()==preserved
            assert not (alpha["checkpoint"]/"controller-pins").exists()
            assert group.cycle(signed.supervisor(store))["companion"]==companion_runtime.NONE
            assert store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            assert len(store.status()["receipts"])==2
        shutil.rmtree(alpha["repo"])
        shutil.rmtree(beta["repo"])
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            states={}
            for scope in (alpha,beta):
                ctrl=scope["controller"]
                live=ctrl.read_result(view,scope["read"])
                answer=advice_for_current(ctrl,view,fence,signed_read=scope["read"],current_readback=live,
                    checkpoint_dir=scope["checkpoint"],may_release=lambda:True)
                states[ctrl.task_id]=answer.status
            assert states=={a.task_id:COUNT_ONLY,b.task_id:BOUND}
        return dict(scope="TWO_SYNTHETIC_L06_SUBJECTS_SAME_DEV_STORE",old_optional_artifact_unchanged=True,
            same_native_receipt_available_without_advice=True,peer_keeps_own_advice=True,
            one_lease_per_subject=True,native_receipts=2,replay=False,source_reopened=False,
            model=False,oracle=False,delivery=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    modes={():test_group,("--stop-before-seal",):after_prepared_candidate_then_stop,
           ("--signed-independent-continuation",):separately_signed_continuation,
           ("--occupied-optional-checkpoint",):optional_companion_not_replaced}
    print(canonical(modes[tuple(sys.argv[1:])]()))
