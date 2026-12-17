"""L06 same-attempt comparison: actual signed M03 Store + M04 proof + native Hermes mock."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
from time import perf_counter, time
from types import SimpleNamespace

from dev.m02.l06_tool_judgment import direct_judgment, native_judgment, RECONCILE, VERIFY
from dev.m04.bound_tool_advice import (MODE, prepare_with_summary, project_for_recipient,
                                      seal_after_readback)
from dev.m04.bound_tool_advice_fixture import make
from dev.m04.git_document_fixture import make_local_git_adapter, make_local_git_exact_loader
from dev.m04.native_acceptance_decision import get_registry, no_network
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import build_request, RECEIPT
from jarvis.core import Refusal, Store, canonical, digest
from jarvis.model import strict_json

BUILD_LIMIT = 7
M03_V = "f05650fceb5bf92142e70a553216ba315360894a"
M03_TEST_BLOB = "5ac857a2ccbcfbf02366c78d25df7bf3ee3970ad"


def need(ok, reason):
    if not ok:
        raise Refusal(reason)


def m03_fixture_module(path, blob):
    b = path.read_bytes()
    need(hashlib.sha1(b"blob %d\0"%len(b)+b).hexdigest()==blob==M03_TEST_BLOB, "M03_FIXTURE_SCRIPT_PIN")
    spec=importlib.util.spec_from_file_location("l06_m03_signed_fixture",path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_case(root, scenario, signing, native, AIAgent, other_readbacks):
    started=perf_counter()
    root.mkdir(mode=0o700)
    repo, provisional, sizes = make(root, mode=scenario)
    exact_req = build_request(project=signing.PROJECT, owner=signing.OWNER, recipient=signing.RECIPIENT,
                              repository=provisional["repository"], commit=provisional["commit"],
                              files=provisional["files"])
    key_dir=root/"keys"
    key_dir.mkdir(mode=0o700)
    owner=signing.setup_key(key_dir,root/"owner.public.pem","owner")
    recipient=signing.setup_key(key_dir,root/"recipient.public.pem","recipient")
    admit=signing.signed(owner,signing.claims("admit",exact_req))
    read_claims=signing.claims("read",exact_req)
    read=signing.signed(recipient,read_claims)
    # Different signed authorizations for the same receipt, issued only by the
    # local disposable test keys. No clock changes or renewed task approval.
    past=int(time())
    expired_read=signing.signed(recipient,dict(read_claims,issued_at=past-121,expires_at=past-1))
    wrong_signer=signing.signed(owner,read_claims)
    owner.unlink()
    recipient.unlink()
    key_dir.rmdir()
    db=root/"native.db"
    cache=root/"fixtures"
    cache.mkdir(mode=0o700)
    with Store(db,cache,create=True):
        pass
    d=db.stat()
    state=dict(request=exact_req,db_identity=[d.st_dev,d.st_ino],scope_sizes=True,
               checkout=str(repo),max_file_bytes=L06_MAX_FILE)
    records=[]
    physical_reads=[]
    def factory(bound_req, guard):
        need(bound_req==exact_req,"L06_REQUEST_CHANGED")
        adapter=make_local_git_adapter(repo,exact_req["repository"],exact_req["commit"],guard,
                                       max_file_bytes=L06_MAX_FILE)
        exact=make_local_git_exact_loader(repo,exact_req["commit"],max_file_bytes=L06_MAX_FILE)
        def read_document(req, lease):
            need(not physical_reads and guard(lease),"L06_READ_ALREADY_STARTED_OR_STOPPED")
            physical_reads.append(True)
            return adapter.read(req,lease)
        def verify_once(req, lease, obs):
            need(len(physical_reads)==1 and not records and guard(lease),"L06_VERIFY_ALREADY_STARTED_OR_STOPPED")
            candidate, counts = prepare_with_summary(req,lease,obs,mode=MODE,load_exact=exact,
                                                     is_running=guard,max_file_bytes=L06_MAX_FILE)
            # Private controller pins before the Store reports success; the native
            # receipt is independently compared later, not read from this candidate.
            candidate_pin=digest(canonical({k:v for k,v in candidate.items() if k!="candidate_sha256"}).encode())
            need(candidate_pin==candidate["candidate_sha256"],"L06_CANDIDATE_PIN")
            records.append(dict(candidate=strict_json(canonical(candidate)),candidate_pin=candidate_pin,
                                lease=strict_json(canonical(lease)),observation_sha=obs["observation_sha256"]))
            return counts
        return SimpleNamespace(read=read_document,verify=verify_once)

    ctrl=signing.runtime(root,state,factory=factory)
    with Store(db,cache) as store:
        requested=ctrl.admit(store,admit)
        need(requested["status"]=="PENDING","L06_ADMIT")
    # Keys are gone; actual M03 cycle reopens its own Store and verifies the
    # already signed authorization rather than using a fixture-only backend.
    with Store(db,cache) as store:
        executed=signing.supervisor(store).cycle(authorized_documents=ctrl)
        need(executed["execution"]["status"]=="DONE_VERIFIED" and len(records)==len(physical_reads)==1,
             "L06_NATIVE_WORKER_DID_NOT_VERIFY")
    worker_wall=perf_counter()-started
    with Store(db,cache) as again:
        rr=again.db.execute("SELECT generation,evidence FROM receipts WHERE task_id=?", (exact_req["task_id"],)).fetchone()
        saved=strict_json(rr["evidence"])
        refusals={}
        for reason,denied in (("DOCUMENT_APPROVAL_EXPIRED_OR_INVALID",expired_read),
                              ("DOCUMENT_APPROVAL_REQUIRED",wrong_signer)):
            try:
                ctrl.read_result(again,denied)
            except Refusal as fault:
                need(str(fault)==reason,"L06_UNEXPECTED_READ_REJECTION")
                refusals[reason]=True
            else:
                raise Refusal("L06_UNTRUSTED_OR_EXPIRED_READ_ACCEPTED")
        readback=ctrl.read_result(again,read)
        rec,=records
        need(saved["schema"]==RECEIPT and saved["lease"]==rec["lease"] and saved["observation_sha256"]==rec["observation_sha"]
             and readback["receipt_sha256"]==saved["receipt_sha256"] and saved["lease"]["attempt_count"]==1
             and saved["lease"]["generation"]==rr["generation"] and len(again.status()["receipts"])==1
             and again.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1,
             "L06_NATIVE_RECEIPT_DOES_NOT_MATCH_PRIVATE_ATTEMPT")
        before=again.status()
        epoch=before["event_count"]
    def read_authenticated():
        with Store(db,cache) as reopened:
            return ctrl.read_result(reopened,read)
    def still_current():
        try:
            with Store(db,cache) as reopened:
                return (reopened.status()["event_count"]==epoch
                        and ctrl.read_result(reopened,read)==readback
                        and reopened.status()["event_count"]==epoch)
        except Refusal:
            return False
    stage=dict(trusted_lease=rec["lease"],trusted_observation_sha256=rec["observation_sha"],
               trusted_receipt_sha256=readback["receipt_sha256"])
    companion=seal_after_readback(rec["candidate"],**stage,trusted_candidate_sha256=rec["candidate_pin"],
                                   verified_readback=readback,may_seal=still_current)
    release=dict(**stage,trusted_companion_sha256=companion["companion_sha256"],may_release=still_current)
    view=project_for_recipient(companion,**release)
    wrong_signed_attempt_refused=False
    if other_readbacks:
        old=other_readbacks[0]
        need(old["result"]==readback["result"] and old["task_id"]!=readback["task_id"],
             "L06_COUNTEREXAMPLE_NEEDS_EQUIVALENT_COUNTS")
        try:
            seal_after_readback(rec["candidate"],**stage,trusted_candidate_sha256=rec["candidate_pin"],
                                verified_readback=old,may_seal=still_current)
        except Refusal:
            wrong_signed_attempt_refused=True
        else:
            raise Refusal("L06_GENUINE_RECEIPT_OF_OTHER_ATTEMPT_ACCEPTED")
    other_readbacks.append(readback)
    direct=direct_judgment(view,still_current,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
    outside=direct_judgment(view,still_current,intent="L06_CUSTOM_OPEN_ANALYSIS")
    need(outside["public_action"] is None and outside["wire_calls"]==0 and
         outside["decision_route"]=="UNSUPPORTED_INTENT","L06_DIRECT_EXTENDED_ITS_SCOPE")
    cases={}
    if scenario=="contradiction":
        adverse=("stale_no_conflict","other_attempt","fabricated_current_use","withheld_counter_citation")
    else:
        adverse=()
    for mutation in (None,*adverse):
        answer=native_judgment(native,AIAgent,str(root/(mutation or "normal")),view,still_current,mutate=mutation)
        if mutation is None:
            need(answer["accepted_exact_proposal"] is True and answer["public_action"]==
                 (RECONCILE if scenario=="contradiction" else VERIFY),"L06_WRONG_BUSINESS_ACTION")
        else:
            need(answer["accepted_exact_proposal"] is False and answer["public_action"] is None,
                 "L06_PROPOSAL_SHOULD_BE_WITHHELD")
        cases[mutation or "normal"]=answer
    need(direct["decision_route"]=="VERIFIED_RULE_NO_MODEL" and direct["wire_calls"]==0 and
         all(direct[k]==cases["normal"][k] for k in ("public_action","synthetic_reviewed_evidence",
                                                    "inferred_live_usage","new_execution_authority")),
         "L06_DIRECT_AND_NATIVE_DISAGREE")
    with Store(db,cache) as store:
        need(store.status()==before,"L06_HERMES_MUTATED_DOCUMENT_STORE")
        want=saved["receipt_sha256"]
    transient_block=False
    archive_still_available_after_resume=False
    fresh_judgment_on_retained_companion=None
    if scenario=="contradiction":
        toggles=[]
        def stop_resume():
            with Store(db,cache) as other:
                other.stop(project=signing.PROJECT)
                other.stop(project=signing.PROJECT,value=False)
            toggles.append(True)
        try:
            native_judgment(native,AIAgent,str(root/"stop-resume-inflight"),view,still_current,
                            after_observed=stop_resume)
        except Refusal as fault:
            need(str(fault) in {"L06_INCOMPLETE_OR_STALE_HERMES_EXCHANGE","L06_ROUTE_OR_STOP"}
                 and len(toggles)==1,"L06_TRANSIENT_TEST_FAILED_PREMATURELY")
            archive_still_available_after_resume=read_authenticated()==readback
            need(archive_still_available_after_resume and not still_current(),
                 "L06_ARCHIVE_AND_FRESH_JUDGMENT_CONFLATED")
            transient_block=True
            with Store(db,cache) as reopened:
                fresh_epoch=reopened.status()["event_count"]
            need(fresh_epoch>epoch and len(physical_reads)==len(records)==1,
                 "L06_FRESH_CONTROL_BOUNDARY_REQUIRED")
            def fresh_current():
                try:
                    with Store(db,cache) as reopened:
                        return (reopened.status()["event_count"]==fresh_epoch
                                and ctrl.read_result(reopened,read)==readback
                                and reopened.status()["event_count"]==fresh_epoch)
                except Refusal:
                    return False
            # Explicit new local judgment after the revoked turn produced no
            # deliverable. Only the already verified in-memory companion is
            # reused. No new document claim and no re-use of the old session.
            rebased_view=project_for_recipient(companion,**dict(release,may_release=fresh_current))
            fresh_judgment_on_retained_companion=native_judgment(
                native,AIAgent,str(root/"fresh-distinct-turn-after-resume"),rebased_view,fresh_current)
            need(fresh_judgment_on_retained_companion["accepted_exact_proposal"] is True
                 and fresh_judgment_on_retained_companion["public_action"]==RECONCILE and
                 fresh_judgment_on_retained_companion["authenticated_facts_payload_sha256"]!=
                    cases["normal"]["authenticated_facts_payload_sha256"],"L06_FRESH_JUDGMENT_NOT_DISTINCT")
            with Store(db,cache) as reopened:
                need(reopened.status()["event_count"]==fresh_epoch
                     and reopened.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]==1
                     and len(records)==len(physical_reads)==1,"L06_REFRESH_REPLAYED_DOCUMENT_READ")
        else:
            raise Refusal("L06_STOP_RESUME_PUBLISHED_OLD_MODEL_TURN")
    with Store(db,cache) as store:
        store.stop(project=signing.PROJECT)
    try:
        project_for_recipient(companion,**release)
    except Refusal:
        stop_withheld=True
    else:
        raise Refusal("L06_STOP_EXPOSED_M04_ADVICE")
    with Store(db,cache) as store:
        need(store.db.execute("SELECT count(*) FROM receipts").fetchone()[0]==1 and
             strict_json(store.db.execute("SELECT evidence FROM receipts").fetchone()[0])["receipt_sha256"]==want,
             "L06_STOP_REWROTE_RECEIPT")
    return dict(case=scenario,counts=saved["result"],evidence_sha256=want,
                companion_pin=companion["companion_sha256"],fresh_authentic_readback=True,
                document_generation=rr["generation"],native_read_passes=len(physical_reads),
                native_verification_passes=len(records),documents=len(sizes),bytes_total=sum(sizes),
                document_wall_s=worker_wall,document_lease_seconds=30,
                native_model_outside_document_lease=True,stop_withheld=stop_withheld,
                wrong_signed_attempt_refused=wrong_signed_attempt_refused,
                refusal_expected=refusals,
                valid_recipient_read_window_s=read_claims["expires_at"]-read_claims["issued_at"],
                refreshed_task_owner_approval=False,
                transient_stop_resume_withheld_old_turn=transient_block,
                read_only_archive_still_authenticated_after_resume=archive_still_available_after_resume,
                fresh_distinct_judgment_on_retained_private_companion=fresh_judgment_on_retained_companion,
                companion_survives_process_death_demonstrated=False,
                direct=direct,direct_open_question_declined=True,
                tests=cases,activated_real_tool=False,oracle_or_real_document_contact=False)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--m03-fixture",required=True,type=Path)
    p.add_argument("--m03-fixture-blob",required=True)
    p.add_argument("--hermes-src",required=True,type=Path)
    p.add_argument("--private-work-dir",required=True,type=Path)
    opt=p.parse_args()
    up=opt.hermes_src.resolve(strict=True)
    pwd=opt.private_work_dir.resolve(strict=True)
    sign=opt.m03_fixture.resolve(strict=True)
    need(pwd.is_dir() and pwd.stat().st_uid==os.getuid() and pwd.stat().st_mode&0o077==0,
         "L06_PRIVATE_DEV_DIR")
    before=Path.cwd()
    with tempfile.TemporaryDirectory(prefix="m02-signed-l06-",dir=pwd) as root:
        home=Path(root)
        os.umask(0o077)
        os.chdir(home)
        try:
            os.environ.clear()
            os.environ.update(dict(HOME=root,HERMES_HOME=str(home/".hermes"),TMPDIR=root,
                PATH="/usr/bin:/bin", LANG="C.UTF-8",HF_HUB_OFFLINE="1",DO_NOT_TRACK="1",
                GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null",GIT_TERMINAL_PROMPT="0"))
            (home/".hermes").mkdir(mode=0o700)
            (home/".hermes"/"config.yaml").write_text('model:\n  streaming: false\ntools:\n  tool_search:\n    enabled: "off"\nagent:\n  api_max_retries: 1\n  auto_recovery_cycles: 0\n')
            sys.dont_write_bytecode=True
            sys.addaudithook(no_network)
            signing=m03_fixture_module(sign,opt.m03_fixture_blob)
            with redirect_stdout(sys.stderr):
                native=get_registry(up)
                from run_agent import AIAgent
                previous=[]
                rows=[run_case(home/x,x,signing,native,AIAgent,previous)
                      for x in ("nominal","copy","contradiction")]
            need(all(x["counts"]==rows[0]["counts"] for x in rows),"L06_MATCHING_LITERAL_RESULT_REQUIRED")
        finally:
            os.chdir(before)
    print(canonical(dict(scope="ACTUAL_SIGNED_FIXTURE_M03_AND_HERMES_SIMULATED_PROVIDER",
                         controller_code_commit=M03_V,cases=rows,no_real_model_calls=True)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
