"""DEV reviewer recipe: locate one cited fact under the same signed question.

Not a listener, delivery path or packet format. A preview digest is never
authority. Only the existing native M03 fresh-fence basis is used for access.
"""
from __future__ import annotations

from dataclasses import dataclass,field
from pathlib import Path
import re
from unittest.mock import patch

from dev.m03 import scoped_signed_question as questions
from dev.m04.first_business_result_acceptance_fixture import sources
from dev.m04.first_business_result_preview import preview_from_verified_question
from jarvis.core import Store, canonical, digest
from tests import test_m03_scoped_signed_question as fixture


@dataclass(frozen=True)
class ReviewBasis:
    native_basis: object=field(repr=False)
    preview_digest: str=field(repr=False)


def capture(controller,view,fence,ctx):
    entitled=questions.view_for_signed_question(controller,view,fence,**ctx)
    preview=preview_from_verified_question(entitled)
    if preview is None:
        return None,None
    basis=questions.capture_signed_question_basis(controller,view,fence,**ctx,authority_revision=1)
    if basis is None:
        return None,None
    return preview,ReviewBasis(basis,digest(canonical(preview).encode()))


def lookup(basis,controller,view,fence,ctx,ref):
    if (type(basis) is not ReviewBasis or type(ref) is not str
            or re.fullmatch(r"J[12]",ref) is None):
        return None
    entitled=questions.revalidate_signed_question_basis(basis.native_basis,controller,view,fence,
                                                       **ctx,authority_revision=1)
    preview=preview_from_verified_question(entitled)
    if preview is None or digest(canonical(preview).encode())!=basis.preview_digest:
        return None
    index=int(ref[1])-1
    if index>=len(preview["preuves"]) or preview["preuves"][index]["renvoi"]!=ref:
        return None
    # Return one verified archive fact to this internal reviewer only.
    row=entitled["justifications"][index]
    return dict(tool=entitled["outil"],nature=row["stage"],constat=row["constat"],ref=dict(row["ref"]))


def check_one(*,prior=None):
    holder=fixture.SignedQuestionTest()
    holder.setUp()
    try:
        with patch.object(fixture.textual,"marker_free",sources("conflicting_tests")):
            root,state,wire,pin,signers,db,before,controller,start=holder.prepare_signed_question_fixture()
        with Store(db,root/"fixtures") as view,Store(db,root/"fixtures") as fence:
            with fence.tx():
                live=controller.read_result(view,wire)
                signed_question=fixture.owner_question(signers/"owner",dict(action=questions.QUESTION_ACTION,
                    owner=state["request"]["owner"],recipient=state["request"]["recipient"],
                    project=controller.project,audience=controller.audience,task_id=controller.task_id,
                    request_sha256=pin,receipt_sha256=live["receipt_sha256"],signed_read_sha256=digest(wire),
                    tool="git.source",issued_at=start,expires_at=start+60),signers)
                ctx=dict(signed_read=wire,current_readback=live,signed_question=signed_question,
                    checkpoint_dir=root,may_release=lambda:True,textual_evidence_request_sha256=pin)
                preview,basis=capture(controller,view,fence,ctx)
                assert preview is not None and type(basis) is ReviewBasis
                assert lookup(basis,controller,view,fence,ctx,"J1") is None
            assert lookup(basis,controller,view,fence,ctx,"J1") is None
            with fence.tx():
                one=lookup(basis,controller,view,fence,ctx,"J1")
                two=lookup(basis,controller,view,fence,ctx,"J2")
                assert [(x["tool"],x["nature"],x["constat"],x["ref"]["source"]) for x in (one,two)]==[
                    ("git.source","TEST","FAIL","E04"),("git.source","TEST","PASS","E03")]
                assert lookup(basis,controller,view,fence,ctx,"J3") is None
                assert lookup(basis,controller,view,fence,{**ctx,"may_release":lambda:False},"J1") is None
                assert lookup(basis,controller,view,fence,{**ctx,"signed_question":None},"J2") is None
                if prior is not None:
                    old_basis,old_live,old_question=prior
                    assert live==old_live and signed_question!=old_question
                    assert old_basis.preview_digest==basis.preview_digest
                    assert lookup(old_basis,controller,view,fence,ctx,"J1") is None
                assert fence.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
                assert controller.read_result(view,wire)==live
        assert not Path(state["checkout"]).exists() and db.read_bytes()==before
        return basis,live,signed_question
    finally:
        holder.doCleanups()


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    check_one(prior=check_one())
    print(canonical(dict(scope="SYNTHETIC_L06_FIRST_BUSINESS_PREVIEW_DEV",
        private_reviewed_refs={"J1":"ARCHIVED_FAIL","J2":"ARCHIVED_PASS"},
        equal_preview_and_native_receipt_between_separate_admissions=True,older_basis_refused=True,
        same_or_closed_fence_refused=True,revoked_or_unsigned_refused=True,one_attempt_each=True,
        source_reopened=False,sqlite_changed=False,model=False,oracle=False,delivery=False)))
