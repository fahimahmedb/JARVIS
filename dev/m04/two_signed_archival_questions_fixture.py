"""Compose two signed textual questions with the limited M04 resolver in one DEV Store."""
from dataclasses import replace
from pathlib import Path
import shutil
import tempfile
import time

from dev.m01.document_ed25519 import make_verifier
from dev.m03 import scoped_signed_question as questions
from dev.m04.git_document_fixture import make_local_git_adapter, make_local_git_exact_loader, make_local_git_size_inspector
from dev.m04.private_test_source_pins import archive_pins_for_admitted_question
from dev.m04.scoped_documentary_advice import AdmittedToolQuestion
from jarvis.authorized_advice_readback import advice_for_current
from jarvis.authorized_advice_wake import AdviceWake, AdviceWakeSchedule, READY
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import AuthorizedDocuments, DocumentSizePolicy, build_request, validate_receipt, validate_row
from jarvis.core import Store, canonical, digest
from jarvis.model import strict_json
from tests import test_m03_authorized_documents as signed
from tests import test_m03_authorized_textual_profile as textual
from tests import test_m03_scoped_signed_question as signed_questions


def configure(root,db,project,variant):
    home=root/project
    home.mkdir(mode=0o700)
    checkpoint=home/"companion"
    checkpoint.mkdir(mode=0o700)
    signer=home/"only-fixture-signers"
    signer.mkdir(mode=0o700)
    owner=signed.setup_key(signer,home/"owner.pub","owner")
    receiver=signed.setup_key(signer,home/"receiver.pub","receiver")
    repo,wanted,_=textual.marker_free(home,mode=variant)
    req=build_request(project=project,owner=wanted["owner"],recipient=wanted["recipient"],
        repository=wanted["repository"],commit=wanted["commit"],files=wanted["files"])
    pin=digest(canonical(req).encode())
    def reader(bound,running):
        assert bound==req
        return make_local_git_adapter(repo,req["repository"],req["commit"],running,max_file_bytes=L06_MAX_FILE)
    def loader(bound):
        assert bound==req
        return make_local_git_exact_loader(repo,req["commit"],max_file_bytes=L06_MAX_FILE)
    wake=AdviceWake(checkpoint_dir=checkpoint,reader_factory=reader,load_exact=loader,
        maximum=L06_MAX_FILE,count_only_if_basis_missing=True,textual_evidence_request_sha256=pin)
    size=make_local_git_size_inspector(repo,req["repository"],req["commit"])
    meta=db.stat()
    controller=AuthorizedDocuments(project=project,request=req,audience=signed.AUDIENCE,
        db_path=db,db_identity=(meta.st_dev,meta.st_ino),service_uid=meta.st_uid,
        trusted_owner_verify=make_verifier(home/"owner.pub"),
        trusted_recipient_verify=make_verifier(home/"receiver.pub"),
        reader_factory=wake.reader_factory,size_policy=DocumentSizePolicy(size,max_file_bytes=L06_MAX_FILE))
    admit=signed.signed(owner,dict(signed.claims("admit",req),project=project))
    read=signed.signed(receiver,dict(signed.claims("read",req),project=project))
    receiver.unlink()
    return dict(req=req,pin=pin,owner=owner,signer=signer,repo=repo,checkpoint=checkpoint,
                wake=wake,controller=controller,admit=admit,read=read)


def ask(scope,native):
    req=scope["req"]
    c=scope["controller"]
    now=int(time.time())
    claims=dict(action=questions.QUESTION_ACTION,owner=req["owner"],recipient=req["recipient"],
        project=c.project,audience=c.audience,task_id=c.task_id,request_sha256=scope["pin"],
        receipt_sha256=native["receipt_sha256"],signed_read_sha256=digest(scope["read"]),
        tool="git.source",issued_at=now,expires_at=now+45)
    return signed_questions.owner_question(scope["owner"],claims,scope["signer"])


def argument_set(scope,native,wire):
    return dict(signed_read=scope["read"],current_readback=native,signed_question=wire,
        checkpoint_dir=scope["checkpoint"],may_release=lambda:True,
        textual_evidence_request_sha256=scope["pin"])


def compare():
    with tempfile.TemporaryDirectory(prefix="m04-signed-peer-facts-") as directory:
        root=Path(directory).resolve()
        db=root/"native.db"
        fixtures=root/"fixtures"
        fixtures.mkdir(mode=0o700)
        with Store(db,fixtures,create=True):
            pass
        alpha=configure(root,db,"fixture-alpha","scoped")
        beta=configure(root,db,"fixture-beta","relabelled")
        both=(alpha,beta)
        group=AdviceWakeSchedule(tuple((a["controller"],a["wake"]) for a in both))
        with Store(db,fixtures) as store:
            for a in both:
                assert a["controller"].admit(store,a["admit"])["status"]=="PENDING"
            finished=[group.cycle(signed.supervisor(store)) for _ in both]
            assert {row["execution"]["task_id"] for row in finished}=={a["controller"].task_id for a in both}
            assert all(row["companion"]==READY for row in finished)
            assert store.db.execute("SELECT COUNT(*) FROM events WHERE kind='LEASED'").fetchone()[0]==2
            assert len(store.status()["receipts"])==2
        for a in both:
            shutil.rmtree(a["repo"])
        before=db.read_bytes()
        with Store(db,fixtures) as view,Store(db,fixtures) as fence,fence.tx():
            natives=[a["controller"].read_result(view,a["read"]) for a in both]
            assert natives[0]["result"]==natives[1]["result"]
            assert natives[0]["receipt_sha256"]!=natives[1]["receipt_sha256"]
            wires=[ask(scope,native) for scope,native in zip(both,natives,strict=True)]
            for a in both:
                a["owner"].unlink()
                a["signer"].rmdir()
            results=[]
            for index,(scope,native,wire) in enumerate(zip(both,natives,wires,strict=True)):
                ctrl=scope["controller"]
                args=argument_set(scope,native,wire)
                admitted_question=questions.view_for_signed_question(ctrl,view,fence,**args)
                assert admitted_question["outil"]=="git.source" and admitted_question["usage_observe"]=="NON_ETABLI"
                assert questions.view_for_signed_question(ctrl,view,fence,
                    **{**args,"signed_question":wires[1-index]}) is None
                admitted=advice_for_current(ctrl,view,fence,signed_read=scope["read"],current_readback=native,
                    checkpoint_dir=scope["checkpoint"],may_release=lambda:True,
                    textual_evidence_request_sha256=scope["pin"])
                row=fence.db.execute("SELECT * FROM tasks WHERE id=?",(ctrl.task_id,)).fetchone()
                req=validate_row(row,fence.provenance(ctrl.task_id))
                rec=strict_json(fence.db.execute("SELECT evidence FROM receipts WHERE task_id=?",
                    (ctrl.task_id,)).fetchone()["evidence"])
                validate_receipt(rec,row,req)
                question=AdmittedToolQuestion(admitted_question["outil"],native["task_id"],native["receipt_sha256"])
                def use(*,minimize):
                    opened=[]
                    def resolve(source,line):
                        opened.append((source,line))
                        return admitted.resolve(source,line)
                    exact=archive_pins_for_admitted_question(replace(admitted,resolve=resolve),native,
                           question=question,verified_request=req,native_receipt=rec,
                           may_release=lambda:True,tests_only=minimize)
                    return len(opened),exact
                n,full=use(minimize=False)
                m,short=use(minimize=True)
                values=sorted(x.outcome for x in short)
                assert short==full and n==m+2
                assert values==(["FAIL","PASS"] if index==0 else ["PASS"])
                assert all(x.receipt_sha256==native["receipt_sha256"] and x.request_sha256==scope["pin"]
                           and x.kind=="ARCHIVED_TEST" for x in short)
                results.append(dict(live_reference_resolutions=[n,m],same_pins=True,archive_outcomes=values,
                                    other_signed_question_refused=True))
        assert before==db.read_bytes()
        return dict(scope="TWO_SIGNED_TEXTUAL_QUESTIONS_SYNTHETIC_DEV",same_counts=True,
            separate_receipts=True, per_subject=results,one_attempt_each=True,
            source_reopened=False,sqlite_unchanged=True,model=False,oracle=False,delivery=False)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    print(canonical(compare()))
