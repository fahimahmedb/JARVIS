"""Run the frozen M04 business criteria against actual signed native readback."""
from copy import deepcopy
from pathlib import Path
import sys
import time
from unittest.mock import patch

from dev.m03 import scoped_signed_question as questions
from dev.m04.bound_tool_advice import CHALLENGE, LOG
from dev.m04.first_business_result_preview import preview_from_verified_question
from jarvis.core import Store, canonical, digest
from jarvis.model import strict_json
from tests import test_m03_scoped_signed_question as fixture

PLAN=Path(__file__).with_name("evidence")/"first-business-result-acceptance.freeze.json"
KINDS={
    "only_plan":("scoped",(LOG,CHALLENGE)),
    "one_pass":("relabelled",(CHALLENGE,)),
    "copied_pass":("relabelled",()),
    "one_fail":("scoped",(LOG,)),
    "conflicting_tests":("scoped",()),
    "conflicting_identity":("scoped",()),
}


def sources(case):
    stock=fixture.textual.marker_free
    selected,drop=KINDS[case]
    def make(root,*,mode):
        repo,req,sizes=stock(root,mode=selected)
        for path in drop:
            p=repo/path
            raw=p.read_bytes()
            lines=[line for line in raw.splitlines(keepends=True)
                   if not line.startswith(b"tests/test_l06_doc.py::test_")]
            kept=b"".join(lines)
            complete=kept+b" "*(len(raw)-len(kept))
            assert len(complete)==len(raw) and kept!=raw
            p.write_bytes(complete)
        changed=drop
        if case=="conflicting_identity":
            p=repo/CHALLENGE
            raw=p.read_bytes()
            assert raw.count(b"Run: independent_bad\n")==1 and raw.endswith(b" ")
            complete=raw.replace(b"Run: independent_bad\n",b"Run: independent_good\n",1)[:-1]
            assert len(complete)==len(raw)
            p.write_bytes(complete)
            changed=(CHALLENGE,)
        if changed:
            git=fixture.signed._command
            git(["git","add","--",*changed],cwd=repo)
            git(["git","-c","user.name=M04 Fixture","-c","user.email=fixture@local.invalid",
                 "commit","-qm","fixture: change archived result, not dossier size"],cwd=repo)
            req["commit"]=git(["git","rev-parse","HEAD"],cwd=repo).decode().strip()
            for item in req["files"]:
                if item["path"] in changed:
                    p=item["path"]
                    item["blob_oid"]=git(["git","rev-parse","HEAD:"+p],cwd=repo).decode().strip()
                    item["sha256"]=digest((repo/p).read_bytes())
        return repo,req,sizes
    return make


def exercise(case,wanted):
    holder=fixture.SignedQuestionTest()
    holder.setUp()
    try:
        with patch.object(fixture.textual,"marker_free",sources(case)):
            root, state, wire, pin, signers, db, before, controller, start=holder.prepare_signed_question_fixture()
        with Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
            with fence.tx():
                live=controller.read_result(view,wire)
                claims=dict(action=questions.QUESTION_ACTION,owner=state["request"]["owner"],
                    recipient=state["request"]["recipient"],project=controller.project,audience=controller.audience,
                    task_id=controller.task_id,request_sha256=pin,receipt_sha256=live["receipt_sha256"],
                    signed_read_sha256=digest(wire),tool="git.source",issued_at=start,expires_at=start+60)
                authorized=fixture.owner_question(signers/"owner",claims,signers)
                foreign=fixture.owner_question(signers/"owner",{**claims,"receipt_sha256":"0"*64},signers)
                ctx=dict(signed_read=wire,current_readback=live,signed_question=authorized,
                         checkpoint_dir=root,may_release=lambda:True,textual_evidence_request_sha256=pin)
                def project(**updates):
                    native=questions.view_for_signed_question(controller,view,fence,**{**ctx,**updates})
                    return native,preview_from_verified_question(native)
                native,preview=project()
                assert native is not None and native['etat_du_test']==wanted['expected_state'], case
                assert preview is not None, case
                assert preview["etat"]==wanted["expected_state"] and preview["prochaine_action"]["code"]==wanted["action"]
                facts={(r["nature"],r["constat"]) for r in preview["preuves"]}
                assert facts=={tuple(r) for r in wanted["same_subject_evidence"]}
                assert len(facts)==len(preview["preuves"])
                assert [r["renvoi"] for r in preview["preuves"]]==[f"J{i+1}" for i in range(len(facts))]
                assert preview["autorise_execution"] is False
                assert preview["limite"]=="Ce dossier est fictif. Il n’établit ni l’usage réel de git.source, ni sa disponibilité actuelle."
                assert 25<=len(canonical(preview).split())<=125
                assert all(x not in canonical(preview) for x in (controller.task_id, live["receipt_sha256"],pin))
                assert project(signed_question=foreign)==(None,None)
                assert project(may_release=lambda:False)==(None,None)
                assert project(signed_question=None)==(None,None)
                invalid=deepcopy(native)
                invalid["usage_observe"]="ETABLI"
                assert preview_from_verified_question(invalid) is None
                if case=="conflicting_tests":
                    incomplete=deepcopy(native)
                    incomplete["justifications"].pop()
                    assert preview_from_verified_question(incomplete) is None
                assert fence.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
                assert fence.db.execute("SELECT attempts FROM tasks").fetchone()[0]==1
                assert controller.read_result(view,wire)==live
            assert project()==(None,None)
        assert not Path(state["checkout"]).exists() and db.read_bytes()==before
        return dict(preview=preview,metrics=live["result"],
            foreign_receipt_and_revoked_read_withheld=True,missing_question_and_closed_fence_withheld=True,
            same_verified_receipt=True,one_attempt=True,source_reopened=False,sqlite_unchanged=True)
    finally:
        holder.doCleanups()


def accept():
    expected=strict_json(PLAN.read_bytes())
    assert expected["scope"]=="ONE_TOOL_PER_SIGNED_QUESTION_SYNTHETIC_L06_DEV"
    rows={name:exercise(name,wanted) for name,wanted in expected["cases"].items()}
    assert set(rows)==set(KINDS)-{"conflicting_identity"}
    assert rows["one_pass"]["preview"]==rows["copied_pass"]["preview"]
    assert len({canonical(result["metrics"]) for result in rows.values()})==1
    assert len({r["preview"]["prochaine_action"]["code"] for r in rows.values()})==4
    return dict(cases=rows,identical_literal_counts=True,copied_log_no_extra_credit=True,
                distinct_business_recommendations=4,independent_review=False,
                real_acceptance=False,model=False,oracle=False,delivery=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    if sys.argv[1:]==["--identity"]:
        ref=Path(__file__).with_name("evidence")/"first-business-identity-acceptance.freeze.json"
        oracle=strict_json(ref.read_bytes())
        identity=exercise("conflicting_identity",oracle["case"])
        assert identity["preview"]["prochaine_action"]["code"]!="RECONCILIER_LES_RESULTATS_CONSIGNES"
        print(canonical(dict(scope="SYNTHETIC_L06_DEV",identity=identity,
                distinct_runs_not_claimed=True,independent_review=False,real_acceptance=False,
                model=False,oracle=False,delivery=False)))
    else:
        assert not sys.argv[1:]
        print(canonical(accept()))
