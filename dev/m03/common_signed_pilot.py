"""DEV only: compose the exact packaged 7290 receipt with a signed question.

Reuses the original M01 packaging inputs and unchanged M05 frame. The
discriminating change is the authenticated stock question and M02 control
*before* that same local M05 frame. There is no socket or host deployment.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from unittest.mock import patch

PATH = Path(__file__).resolve()
SOURCE = PATH.parents[2]
PROJECT = "JARVIS"
PILOT_COMMIT = "58410c055e0432d40f6f85b081948800067c124e"
OLD_RUNNER = "75342e1849f0b83e1c2c772ffe9975ebf099e3e4"
QUESTION_DOMAIN = b"jarvis-m03-fixture-scoped-question/v1\n"
QUESTION_ACTION = "focus_documentary_advice"
TOOL = "git.source"
EXPECTED = {"action":"RECONCILE_SOURCE_TEST","tool":TOOL,"usage":"NON_ETABLI",
            "evidence":[{"source":"E04","ligne":1},{"source":"E03","ligne":2}]}


def old(stage):
    p=stage/"packaged_trial_readback.py"
    raw=p.read_bytes()
    assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==OLD_RUNNER
    import importlib.util
    spec=importlib.util.spec_from_file_location("m03_existing_package_recipe",p)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    return module


def produce(stage,app,data,reader):
    pack=old(stage)
    sys.path.insert(0,str(app))
    from dev.m04 import signed_advice_restart_fixture as fixture
    from jarvis.core import canonical,digest
    operator_key=[]
    scopes=[]
    original=fixture.signed.signed
    def authorize_stock(key, claims):
        wire=original(key,claims)
        if claims["action"]=="admit":
            operator_key.append(key)
            scopes.append((claims,wire))
        else:
            assert len(operator_key)==len(scopes)==1
            owner_claims, admission_wire=scopes[0]
            r=owner_claims["request"]
            assert r["task_id"]==claims["task_id"] and r["commit"]==PILOT_COMMIT
            question=dict(action=QUESTION_ACTION,owner=r["owner"],recipient=r["recipient"],
                task_id=r["task_id"],audience=claims["audience"],project=claims["project"],tool=TOOL,
                request_sha256=digest(canonical(r).encode()),receipt_sha256=pack.RECEIPT,
                admission_sha256=digest(admission_wire),signed_read_sha256=digest(wire),
                issued_at=claims["issued_at"],expires_at=claims["expires_at"])
            # Ephemeral test operator, during submission only. The existing
            # fixture removes both private keys before returning to the worker.
            def signed_question(claims,name):
                input_file=reader/"question-to-sign"
                fixture.private_write(input_file,QUESTION_DOMAIN+canonical(claims).encode())
                try:
                    sig=fixture.signed._command([fixture.signed.SSL,"pkeyutl","-sign","-rawin","-inkey",
                        str(operator_key[0]),"-in",str(input_file)])
                finally:
                    input_file.unlink()
                fixture.private_write(reader/name,canonical(dict(claims=claims,signature=sig.hex())).encode())
            signed_question(question,"signed-question")
            # A second valid owner signature over the same work, but not the
            # approval actually submitted. Do not submit or run it.
            unrelated=original(operator_key[0],{**owner_claims,"expires_at":owner_claims["expires_at"]-1})
            assert digest(unrelated)!=digest(admission_wire)
            signed_question({**question,"admission_sha256":digest(unrelated)},"other-admission-question")
        return wire
    with patch.object(fixture.signed,"signed",authorize_stock):
        pack.harness(stage/"harness").configure(app,data,reader,False)
    assert (reader/"signed-question").is_file() and all(not k.exists() for k in operator_key)
    assert not (data/"signed-question").exists()


def consume(stage,root,reader,config_pin,*,explicit_view=False):
    pack=old(stage)
    browser=stage/"browser-source"
    pack.pinned(browser,pack.BROWSER)
    sys.path[:0]=[str(SOURCE),str(browser/"dev/m05/lease-readback"),str(browser)]
    from dev.m01.document_ed25519 import make_verifier
    from dev.m03 import scoped_signed_question as q, scoped_proposal_ipc as ipc
    from jarvis.authorized_advice_readback import AdviceReadback, COUNT_ONLY, advice_for_current
    from jarvis.authorized_documents import AuthorizedDocuments
    from jarvis.core import Store, digest, canonical
    from jarvis.model import strict_json
    import native_release as m05
    cfg=pack.loaded("m03_packaged_config",stage/"harness/lazy-mirror/service_fixture.py").config(root,config_pin)
    req=cfg["request"]
    assert q.QUESTION_DOMAIN==QUESTION_DOMAIN and q.QUESTION_ACTION==QUESTION_ACTION
    assert req["task_id"]==q.PILOT_TASK and digest(canonical(req).encode())==q.PILOT_REQUEST
    assert req["commit"]==PILOT_COMMIT and req["recipient"]=="fixture-recipient"
    assert not any((root/k).exists() for k in ("mirror.git","keys","signed-question","read-wire","recipient.public.pem"))
    db,stock=root/"native.db",root/"fixtures"
    before=db.read_bytes()
    raw_question=(reader/"signed-question").read_bytes()
    wrong_question=(reader/"other-admission-question").read_bytes()
    signed_read=(reader/"read-wire").read_bytes()
    def no_source(*_):
        raise AssertionError("PILOT_REOPENED_SOURCE")
    ctrl=AuthorizedDocuments(project=PROJECT,request=req,audience="jarvis-document-dev:worker-1",
        db_path=db,db_identity=tuple(cfg["db_identity"]),service_uid=os.geteuid(),
        trusted_owner_verify=make_verifier(root/"owner.public.pem"),
        trusted_recipient_verify=make_verifier(reader/"recipient.public.pem"),reader_factory=no_source)
    with Store(db,stock) as view,Store(db,stock) as fence:
        with fence.tx():
            live=ctrl.read_result(view,signed_read)
            assert live["receipt_sha256"]==pack.RECEIPT==q.PILOT_RECEIPT
            assert tuple(live["result"][x] for x in ("documents","queries","total_occurrences"))==(7,19,3)
            context=dict(signed_read=signed_read,current_readback=live,signed_question=raw_question,
                          checkpoint_dir=root,may_release=lambda:True,textual_evidence_request_sha256=None,
                          authority_revision=1)
            assert q.capture_signed_question_basis(ctrl,view,fence,**context) is None
            basis=q.capture_signed_question_basis(ctrl,view,fence,**context,common_marker_pilot=True)
            assert type(basis) is q.SignedQuestionBasis and basis._native._companion==q.PILOT_COMPANION
            origin=view.provenance(ctrl.task_id)
            admission=digest(canonical(origin["envelope"]).encode())
            assert admission==strict_json(raw_question)["claims"]["admission_sha256"]
            bad=strict_json(wrong_question)
            assert bad["claims"]["admission_sha256"]!=admission
            assert ctrl._owner_verify(QUESTION_DOMAIN+canonical(bad["claims"]).encode(),
                                      bytes.fromhex(bad["signature"]))
            assert ipc.prepare_worker_proposal(ctrl,view,fence,
                **{**context,"signed_question":wrong_question},common_marker_pilot=True) is None
            ticket=ipc.prepare_worker_proposal(ctrl,view,fence,**context,common_marker_pilot=True) if explicit_view else None
        assert not fence.db.in_transaction and not view.db.in_transaction
        proposal=canonical(EXPECTED)  # independently known test facts, not a model.
        evaluated_child=False
        if explicit_view:
            from tests.test_m03_scoped_proposal_ipc import run_one
            assert type(ticket) is ipc.ProposalTicket
            request=ticket.take_worker_request()
            assert ticket.take_worker_request() is None
            assert all(x.encode() not in request for x in (admission,ctrl.task_id,live["receipt_sha256"],str(root)))
            with tempfile.TemporaryDirectory(prefix="m03-pilot-proposal-") as cwd:
                def free_writer():
                    assert not fence.db.in_transaction and not view.db.in_transaction
                    with Store(db,stock) as concurrent, concurrent.tx():
                        assert concurrent.db.in_transaction
                _,response=run_one(request,cwd,free_writer)
            with fence.tx():
                checks=ipc.finish_worker_proposal(ticket,ctrl,view,fence,worker_reply=response,
                                                  **context,common_marker_pilot=True)
                assert checks["advice"]==EXPECTED and checks["authority_granted"] is False
                proposal=canonical(checks["advice"])
            evaluated_child=True
        recipient=req["recipient"]
        grant=m05.Grant(recipient,ctrl.task_id,live["receipt_sha256"],1,signed_read)
        @contextmanager
        def authority():
            yield grant
        checked=[]
        release_allowed=[True]
        bridge=None
        if explicit_view:
            from dev.m03.pilot_m05_projection import CheckedPilotDisplay
            bridge=CheckedPilotDisplay(fence)
        def admit_for_view(c,v,f,*,signed_read,current_readback,may_release):
            if bridge is not None:
                bridge.reset()
            args={**context,"signed_read":signed_read,"current_readback":current_readback,
                  "may_release":lambda:release_allowed[0] and may_release()}
            decision=q.check_deferred_scoped_proposal(basis,c,v,f,**args,proposal=proposal,
                                                     common_marker_pilot=True)
            if decision is None:
                return AdviceReadback(current_readback,None,COUNT_ONLY,None,None)
            assert decision["advice"]==EXPECTED and decision["authority_granted"] is False
            admitted=advice_for_current(c,v,f,checkpoint_dir=root,signed_read=signed_read,
                             current_readback=current_readback,may_release=may_release)
            for ref,wanted in zip(EXPECTED["evidence"],("FAIL","PASS"),strict=True):
                item=admitted.resolve(ref["source"],ref["ligne"])
                assert (item["outil"],item["etape"],item["constat"])==(TOOL,"TEST",wanted)
            if bridge is not None and not bridge.bind(decision,admitted):
                return AdviceReadback(current_readback,None,COUNT_ONLY,None,None)
            checked.append(admitted.version)
            return admitted
        renderer=m05.NativeRelease(ctrl,view,fence,locked_authority=authority,
                  advice_for_current=admit_for_view,max_receipt_age=110,max_prepared_age=4,
                  decision_rule=None if bridge is None else bridge.decide)
        def local_frame(prepared,who,change=None):
            frames=[]
            def emit(status,headers,body):
                if change is not None:
                    body=change(body)
                if (bridge is not None and (bridge.confirmed or b"#avis-justification-" in body
                                             or change is not None) and not bridge.verify_frame(body)):
                    body=m05.UNAVAILABLE
                frames.append((status,headers,body))
            renderer.handoff(who,prepared,emit)
            assert len(frames)==1 and frames[0][:2]==(200,m05.HEADERS)
            return frames[0][2]
        shown=local_frame(renderer.prepare(recipient),recipient)
        frame_sha=hashlib.sha256(shown).hexdigest()
        explicit_proof={}
        if bridge is None:
            assert frame_sha==pack.FRAME
        else:
            from dev.m03.pilot_m05_projection import DISPLAY_ACTION,LABEL,OUTCOMES
            assert frame_sha!=pack.FRAME and LABEL.encode() in shown
            assert DISPLAY_ACTION.encode() in shown and all(v.encode() in shown for v in OUTCOMES.values())
            def changed_action(body):
                return body.replace(DISPLAY_ACTION.encode(),b"Verifier l usage effectif de git.source.",1)
            def changed_reference(body):
                return body.replace(OUTCOMES["FAIL"].encode(),OUTCOMES["PASS"].encode(),1)
            assert local_frame(renderer.prepare(recipient),recipient,changed_action)==m05.UNAVAILABLE
            def absent_anchors(body):
                return body.replace(b"#avis-justification-",b"#unrelated-")
            assert local_frame(renderer.prepare(recipient),recipient,changed_reference)==m05.UNAVAILABLE
            assert local_frame(renderer.prepare(recipient),recipient,absent_anchors)==m05.UNAVAILABLE
            explicit_proof=dict(displayed_verified_action=DISPLAY_ACTION,displayed_m02_layer=LABEL,
                displayed_verified_citations=list(OUTCOMES.values()),incompatible_action_or_citation_withheld=True,
                missing_visible_anchors_withheld=True,prior_iphone_frame_unchanged_and_not_used=pack.FRAME)
        assert b"#avis-justification-1" in shown and b"#avis-justification-2" in shown
        assert all(x.encode() not in shown for x in (ctrl.task_id,PILOT_COMMIT,recipient,live["receipt_sha256"]))
        assert local_frame(renderer.prepare("different-fixture-recipient"),"different-fixture-recipient")==m05.UNAVAILABLE
        change=renderer.prepare(recipient)
        release_allowed[0]=False
        dropped=local_frame(change,recipient)
        assert dropped!=shown and b"#avis-justification-" not in dropped
        assert ctrl.read_result(view,signed_read)==live
        assert len(set(checked))==1
        row=view.db.execute("SELECT generation, evidence FROM receipts").fetchone()
        native_receipt = strict_json(row["evidence"])
        assert row["generation"]==1 and native_receipt["receipt_sha256"]==live["receipt_sha256"]
        assert view.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
        assert view.db.execute("SELECT attempts FROM tasks").fetchone()[0]==1
    assert db.read_bytes()==before
    link = dict(admission_sha256=admission,question_sha256=digest(raw_question),
                signed_read_sha256=digest(signed_read),native_lease=native_receipt["lease"],
                receipt_sha256=live["receipt_sha256"],local_m05_frame_sha256=frame_sha)
    activation = digest(canonical(link).encode())
    print(json.dumps(dict(project=PROJECT,fixture_commit=PILOT_COMMIT,request_sha256=ctrl.request_sha256,
        task_id=ctrl.task_id,question_sha256=digest(raw_question),receipt_sha256=live["receipt_sha256"],
        matched_companion_sha256=checked[0],same_recipient=True,generation=1,attempts=1,leases=1,
        admission_sha256=admission,activation_sha256=activation,signed_read_sha256=digest(signed_read),
        valid_signature_for_unsubmitted_admission_refused=True,proposal_process_outside_fence=evaluated_child,
        signed_question_explicit=True,scope_disabled_without_opt_in=True,independent_bad_recipient_refused=True,
        questioned_advice_withheld_on_final_recheck=True,sqlite_unchanged=True,source_removed_before_read=True,
        decision=EXPECTED,local_m05_frame_sha256=frame_sha,**explicit_proof)))


def prove(stage,*,explicit_view=False,after_worker=None):
    pack=old(stage)
    package_source=stage/"package-source"
    hdir=stage/"harness"
    h=pack.harness(hdir)
    expect=json.loads((hdir/"lazy-mirror/service-pins.json").read_bytes())
    assert expect["wake_commit"]==pack.M03
    pack.pinned(package_source,expect["files"])
    with tempfile.TemporaryDirectory(prefix="m03-common-stock-pilot-") as directory:
        root=Path(directory)
        pkg=root/h.NAME
        h.pkg(package_source,{k:v for k,v in expect["files"].items() if k not in h.OVERLAY},
              (hdir/"lazy-mirror/service_fixture.py").read_bytes(),pkg)
        assert hashlib.sha256(pkg.read_bytes()).hexdigest()==pack.ARCHIVE
        expanded=root/"stage"
        import subprocess
        subprocess.run(["/usr/bin/dpkg-deb","-x",pkg,expanded],check=True)
        app=expanded/h.DIR
        h.stage(package_source,{k:v for k,v in expect["files"].items() if k in h.OVERLAY},app)
        data,reader=root/"state",root/"receiver"
        for p in (data,reader):
            p.mkdir(mode=0o700)
        used=set()
        producer=h.separate([PATH,"--produce",stage,app,data,reader],app,used)
        pin=producer["config_sha256"]
        assert producer["no_recipient_wire_at_work"] and (reader/"signed-question").is_file()
        wake=h.separate([app/"service_fixture.py",data,pin],app,used)
        assert wake["verified"]==1 and wake["companions"]==["PRIVATE_COMPANION_CHECKPOINTED"]
        assert not wake["recipient_authority_present"]
        shutil.rmtree(data/"mirror.git")
        if after_worker is not None:
            result=after_worker(stage,data,reader,pin,h,used)
        else:
            mode="--explicit-consume" if explicit_view else "--consume"
            result=h.separate([PATH,mode,stage,data,reader,pin],SOURCE,used)
            assert len(used)==3
    assert not root.exists()
    schema="JARVIS-M03-M05-CHECKED-PROJECTION-DEV/2" if explicit_view else "JARVIS-M03-COMMON-SIGNED-PILOT-DEV/2"
    return dict(schema=schema,scope="SYNTHETIC_ONLY",
                archive_sha256=pack.ARCHIVE,old_runner_git_blob=OLD_RUNNER,m01_packaging=pack.M01,
                packaged_worker=pack.M03,m05_frame_component=pack.M05,
                producer_worker_recipient_distinct=True,private_scratch_removed=True,
                no_model_no_route_no_iphone_no_oracle=True,wake_verified=1,result=result)


if __name__=="__main__":
    os.umask(0o077)
    assert sys.flags.optimize==0 and os.geteuid()>0
    if sys.argv[1:2]==["--produce"]:
        produce(*(Path(p).resolve(strict=True) for p in sys.argv[2:]))
    elif sys.argv[1:2] in (["--consume"],["--explicit-consume"]):
        consume(*(Path(p).resolve(strict=True) for p in sys.argv[2:-1]),sys.argv[-1],
                 explicit_view=sys.argv[1]=="--explicit-consume")
    else:
        explicit=sys.argv[1:2]==["--explicit-projection"]
        assert len(sys.argv)==(3 if explicit else 2)
        print(json.dumps(prove(Path(sys.argv[-1]).resolve(strict=True),explicit_view=explicit),
                         sort_keys=True,indent=2))
