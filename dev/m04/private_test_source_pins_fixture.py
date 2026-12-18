"""Run the private source-pin check after a real synthetic signed readback."""
from copy import deepcopy
from dataclasses import replace
import sys
from unittest.mock import patch

from dev.m03 import scoped_signed_question as q
from dev.m04.bound_tool_advice import CHALLENGE, LOG
from dev.m04.private_test_source_pins import archive_pins_for_admitted_question
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion
from jarvis.authorized_advice_readback import advice_for_current
from jarvis.authorized_documents import validate_receipt, validate_row
from jarvis.core import Store, canonical, digest
from jarvis.model import strict_json
from tests import test_m03_scoped_signed_question as signed


def trial(*, omit_sha256, advance_revision=False, prior_question=None, measure=False, no_archived_test=False):
    test = signed.SignedQuestionTest()
    test.setUp()
    stock = signed.textual.marker_free

    def exact_stock(root, *, mode):
        repo, request, sizes = stock(root, mode=mode)
        if no_archived_test:
            for path,outcome in ((LOG,"PASSED"),(CHALLENGE,"FAILED")):
                p=repo/path
                raw=p.read_bytes()
                line=("tests/test_l06_doc.py::test_git_source "+outcome+"\n").encode()
                assert raw.count(line)==1
                revised=raw.replace(line,b"",1)+b" "*len(line)
                assert len(raw)==len(revised)
                p.write_bytes(revised)
                revised_file=next(item for item in request["files"] if item["path"]==path)
                revised_file["sha256"]=digest(revised)
            signed.signed._command(["git","add","--",LOG,CHALLENGE],cwd=repo)
            signed.signed._command(["git","-c","user.name=M04 Fixture","-c","user.email=fixture@local.invalid",
                                    "commit","-qm","same limits, no test of target"],cwd=repo)
            request["commit"]=signed.signed._command(["git","rev-parse","HEAD"],cwd=repo).decode().strip()
            for item in request["files"]:
                if item["path"] in (LOG,CHALLENGE):
                    item["blob_oid"]=signed.signed._command(
                        ["git","rev-parse","HEAD:"+item["path"]],cwd=repo).decode().strip()
        row = next(item for item in request["files"] if item["path"] == CHALLENGE)
        if omit_sha256:
            row.pop("sha256")
        if advance_revision:
            base = request["commit"]
            signed.signed._command(["git","-c","user.name=M04 Fixture","-c","user.email=fixture@local.invalid",
                                    "commit","--allow-empty","-qm","same content, new revision"], cwd=repo)
            request["commit"] = signed.signed._command(["git","rev-parse","HEAD"], cwd=repo).decode().strip()
            assert request["commit"] != base
        return repo, request, sizes

    try:
        with patch.object(signed.textual, "marker_free", exact_stock):
            root, state, wire, pin, signers, db, before, controller, start = test.prepare_signed_question_fixture()
        with Store(db, root/"fixtures") as view, Store(db, root/"fixtures") as fence:
            with fence.tx():
                live = controller.read_result(view, wire)
                claims = dict(action=q.QUESTION_ACTION,owner=state["request"]["owner"],
                    recipient=state["request"]["recipient"],task_id=controller.task_id,
                    audience=controller.audience,project=controller.project,request_sha256=pin,
                    receipt_sha256=live["receipt_sha256"],signed_read_sha256=digest(wire),
                    tool="git.source",issued_at=start,expires_at=start+60)
                question_wire = signed.owner_question(signers/"owner", claims, signers)
                public = q.view_for_signed_question(controller,view,fence,signed_read=wire,current_readback=live,
                    signed_question=question_wire,checkpoint_dir=root,may_release=lambda:True,
                    textual_evidence_request_sha256=pin)
                if prior_question is not None:
                    assert q.view_for_signed_question(controller,view,fence,signed_read=wire,current_readback=live,
                        signed_question=prior_question,checkpoint_dir=root,may_release=lambda:True,
                        textual_evidence_request_sha256=pin) is None
                assert public["outil"]=="git.source" and public["usage_observe"]=="NON_ETABLI"
                if no_archived_test:
                    assert [(r["stage"],r["constat"]) for r in public["justifications"]]==[("PLAN","SPECIFIE")]
                    assert public["etat_du_test"]=="NON_ETABLI"
                else:
                    assert {r["constat"] for r in public["justifications"]}=={"PASS","FAIL"}

                # Obtain the manifest from the genuine signed native row, not
                # from values exported by the model callback or the display.
                row = fence.db.execute("SELECT * FROM tasks WHERE id=?", (controller.task_id,)).fetchone()
                origin = fence.provenance(controller.task_id)
                req = validate_row(row, origin)
                admission = digest(canonical(origin["envelope"]).encode())
                rec = strict_json(fence.db.execute("SELECT evidence FROM receipts WHERE task_id=?",
                    (controller.task_id,)).fetchone()["evidence"])
                validate_receipt(rec, row, req)
                admitted = advice_for_current(controller,view,fence,signed_read=wire,current_readback=live,
                    checkpoint_dir=root,may_release=lambda:True,textual_evidence_request_sha256=pin)
                question = AdmittedToolQuestion(public["outil"], live["task_id"], live["receipt_sha256"])
                args = dict(question=question,verified_request=req,native_receipt=rec,
                            may_release=lambda:True)
                attached = archive_pins_for_admitted_question(admitted,live,**args)
                measurements = None
                if measure:
                    def collect(*, minimal, revoke_after_two=False):
                        refs=[]
                        active=[True]
                        def resolve(source,line):
                            value=admitted.resolve(source,line)
                            refs.append((source,line))
                            if revoke_after_two and len(refs)==(1 if no_archived_test else 2):
                                active[0]=False
                            return value
                        result=archive_pins_for_admitted_question(replace(admitted,resolve=resolve),live,**{
                            **args,"tests_only":minimal,"may_release":lambda:active[0]})
                        return result,refs
                    reference,whole=collect(minimal=False)
                    candidate,limited=collect(minimal=True)
                    assert candidate==reference==attached
                    if no_archived_test:
                        assert len(whole)==2 and len(limited)==1 and whole[0:1]==limited
                        assert limited[0][0]=="E01" and candidate==()
                    else:
                        assert len(whole)==4 and len(limited)==2 and whole[-2:]==limited
                        assert {alias for alias,_ in limited}=={"E03","E04"}
                    refused, seen=collect(minimal=True,revoke_after_two=True)
                    assert refused is None and len(seen)==(1 if no_archived_test else 2)
                    measurements=dict(reference_resolutions=len(whole),tests_only_resolutions=len(limited),
                                      same_private_pins_and_archive_claims=True,
                                      revoked_before_return_withheld_all=True)

                files = {r["path"]:r for r in req["files"]}
                if omit_sha256:
                    assert attached==() and "sha256" not in files[CHALLENGE]
                elif no_archived_test:
                    assert attached==() and "sha256" in files[CHALLENGE]
                else:
                    assert len(attached)==2
                    for item in attached:
                        fact = next(f for f in public["justifications"]
                                    if (f["ref"]["source"],f["ref"]["ligne"])==item.ref)
                        origin = files[CHALLENGE if item.ref[0]=="E04" else LOG]
                        assert item.outcome==fact["constat"] and item.source_blob_oid==origin["blob_oid"]
                        assert item.source_sha256==origin["sha256"] and item.commit==req["commit"]
                        assert item.receipt_sha256==live["receipt_sha256"] and item.request_sha256==pin
                        assert item.kind=="ARCHIVED_TEST"
                        for private in (item.receipt_sha256,item.request_sha256,item.source_blob_oid,
                                        item.source_sha256,item.commit):
                            assert private not in canonical(public) and private not in repr(item)
                changed = deepcopy(req)
                rebound = next(f for f in changed["files"] if f["path"]==LOG)
                rebound["sha256"] = "0"*64
                assert archive_pins_for_admitted_question(admitted,live,**{**args,
                    "verified_request":changed}) is None
                assert archive_pins_for_admitted_question(admitted,live,**{**args,
                    "may_release":lambda:False}) is None
                assert controller.read_result(view,wire)==live
                assert fence.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
                assert fence.db.execute("SELECT attempts FROM tasks").fetchone()[0]==1
            assert archive_pins_for_admitted_question(admitted,live,**args) is None
            assert archive_pins_for_admitted_question(admitted,live,**args,tests_only=True) is None
        assert db.read_bytes()==before
        return dict(explicit_source_pin_present=not omit_sha256, private_test_source_pins=len(attached),
                    public_archival_refs=sum(r["stage"]=="TEST" for r in public["justifications"]),
                    public_citation_count=len(public["justifications"]), changed_manifest_refused=True,
                    revoked_or_closed_fence_refused=True, same_signed_readback=True, zero_source_reopen=True,
                    one_document_attempt=True, sqlite_unchanged=True, measured=measurements), attached, admission, question_wire
    finally:
        test.doCleanups()


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    if sys.argv[1:] == ["--cross-revision"]:
        first, a, first_admission, _ = trial(omit_sha256=False)
        second, b, second_admission, _ = trial(omit_sha256=False, advance_revision=True)
        assert first_admission != second_admission
        assert len(a)==len(b)==2
        for old,new in zip(a,b,strict=True):
            assert (old.ref,old.outcome,old.source_blob_oid,old.source_sha256)==(
                new.ref,new.outcome,new.source_blob_oid,new.source_sha256)
            assert all(x != y for x,y in ((old.commit,new.commit),
                (old.request_sha256,new.request_sha256),(old.receipt_sha256,new.receipt_sha256)))
        print(canonical(dict(scope="SYNTHETIC_L06_TEXTUAL_DEV_ONLY", first=first,second=second,
             same_public_archived_facts_and_source_bytes=True,different_commit_request_and_receipt=True,
             model_used=False, service_used=False, source_execution_inferred=False, delivery_changed=False)))
    elif sys.argv[1:] == ["--resolution-cost"]:
        first=trial(omit_sha256=False,measure=True)[0]
        second=trial(omit_sha256=True,measure=True)[0]
        print(canonical(dict(scope="SYNTHETIC_L06_TEXTUAL_DEV_ONLY",both_pins=first,
             missing_pin=second,zero_additional_source_bodies=True,latency_and_model_cost_not_measured=True,
             same_public_view=True,no_promotion_or_delivery=True)))
    elif sys.argv[1:] == ["--resolution-cost-no-tests"]:
        absent=trial(omit_sha256=False,measure=True,no_archived_test=True)[0]
        print(canonical(dict(scope="SYNTHETIC_L06_TEXTUAL_DEV_ONLY",no_test=absent,
             plan_not_claimed_as_test=True,same_public_view=True,no_promotion_or_delivery=True)))
    elif sys.argv[1:] == ["--different-admissions"]:
        first, a, first_admission, previous = trial(omit_sha256=False)
        second, b, second_admission, current = trial(omit_sha256=False, prior_question=previous)
        assert len(a)==len(b)==2 and a==b
        assert first_admission != second_admission and previous != current
        print(canonical(dict(scope="SYNTHETIC_L06_TEXTUAL_DEV_ONLY",first=first,second=second,
             identical_private_source_records=True, different_signed_admissions=True,
             prior_signed_question_refused=True, source_record_not_an_activation_or_grant=True,
             model_used=False, service_used=False, source_execution_inferred=False, delivery_changed=False)))
    else:
        assert not sys.argv[1:]
        print(canonical(dict(scope="SYNTHETIC_L06_TEXTUAL_DEV_ONLY",
             both_pins=trial(omit_sha256=False)[0], missing_optional_pin=trial(omit_sha256=True)[0],
             model_used=False, service_used=False, source_execution_inferred=False, delivery_changed=False)))
