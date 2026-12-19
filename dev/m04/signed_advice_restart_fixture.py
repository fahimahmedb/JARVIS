"""Private companion restart probe with the true signed M03 fixture Store, no runtime/model."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from dev.m04.bound_advice_checkpoint import checkpoint_bytes,recover_view
from dev.m04.bound_tool_advice import MODE,prepare_with_summary,project_for_recipient,seal_after_readback
from dev.m04.bound_tool_advice_fixture import make
from dev.m04.git_document_fixture import make_local_git_adapter,make_local_git_exact_loader
from jarvis.authorized_document_reader import L06_MAX_FILE
from jarvis.authorized_documents import build_request,RECEIPT
from jarvis.core import Store,Refusal,canonical,digest
from jarvis.model import strict_json
from tests import test_m03_authorized_documents as signed


def need(test):
    if not test:
        raise Refusal("M04_FIXTURE_RESTART_CONTRACT")


def private_write(path,raw):
    fd=os.open(path,os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"wb") as out:
        out.write(raw)
        out.flush()
        os.fsync(out.fileno())


def initial(root, *, mode="contradiction"):
    git,req,sizes=make(root,mode=mode)
    need(len(sizes)==7 and sum(sizes)==696062)
    request=build_request(project=signed.PROJECT,owner=signed.OWNER,recipient=signed.RECIPIENT,
                         repository=req["repository"],commit=req["commit"],files=req["files"])
    keys=root/"keys"
    keys.mkdir(mode=0o700)
    owner=signed.setup_key(keys,root/"owner.public.pem","owner")
    recipient=signed.setup_key(keys,root/"recipient.public.pem","recipient")
    admit=signed.signed(owner,signed.claims("admit",request))
    read=signed.signed(recipient,signed.claims("read",request))
    owner.unlink()
    recipient.unlink()
    keys.rmdir()
    db=root/"native.db"
    cache=root/"fixtures"
    cache.mkdir(mode=0o700)
    with Store(db,cache,create=True):
        pass
    d=db.stat()
    state=dict(request=request,db_identity=[d.st_dev,d.st_ino],scope_sizes=True,checkout=str(git),
               max_file_bytes=L06_MAX_FILE)
    ctrl=signed.runtime(root,state)
    with Store(db,cache) as store:
        need(ctrl.admit(store,admit)["status"]=="PENDING")
    # Keep only the recipient read wire and the public producer/recipient keys.
    private_write(root/"read-wire",read)
    private_write(root/"state",canonical(state).encode())
    return db,cache,state


def current_read(root,state,db,cache,*,no_io=False):
    copied=dict(state,scope_sizes=False) if no_io else state
    def forbidden(*args):
        raise Refusal("M04_RECOVERY_ATTEMPTED_TO_READ_DOCS")
    ctrl=signed.runtime(root,copied,factory=forbidden if no_io else None)
    wire=(root/"read-wire").read_bytes()
    with Store(db,cache) as store:
        return ctrl.read_result(store,wire)


def worker(root, branch):
    db,cache=root/"native.db",root/"fixtures"
    state=strict_json((root/"state").read_bytes())
    git=Path(state["checkout"])
    rq=state["request"]
    got=[]
    def factory(bound,guard):
        need(bound==rq)
        reader=make_local_git_adapter(git,rq["repository"],rq["commit"],guard,max_file_bytes=L06_MAX_FILE)
        raw=make_local_git_exact_loader(git,rq["commit"],max_file_bytes=L06_MAX_FILE)
        def verify(req,lease,observation):
            proposal,result=prepare_with_summary(req,lease,observation,mode=MODE,load_exact=raw,
                     is_running=guard,max_file_bytes=L06_MAX_FILE,
                     count_only_if_basis_missing=branch=="missing-basis")
            got.append((proposal,lease,observation["observation_sha256"]))
            if branch=="before":
                # Prepared candidate is NOT a committed companion. Kill only
                # this disposable fixture worker before Store._terminal.
                private_write(root/"uncommitted-candidate",canonical(proposal).encode())
                os.kill(os.getpid(),signal.SIGKILL)
            return result
        return SimpleNamespace(read=reader.read,verify=verify)
    ctrl=signed.runtime(root,state,factory=factory)
    with Store(db,cache) as store:
        report=signed.supervisor(store).cycle(authorized_documents=ctrl)
        need(report["execution"]["status"]=="DONE_VERIFIED" and len(got)==1)
    proposed,lease,observed=got[0]
    with Store(db,cache) as store:
        saved=strict_json(store.db.execute("SELECT evidence FROM receipts WHERE task_id=?", (rq["task_id"],)).fetchone()["evidence"])
    readback=current_read(root,state,db,cache)
    need(saved["schema"]==RECEIPT and saved["lease"]==lease and saved["observation_sha256"]==observed
         and saved["receipt_sha256"]==readback["receipt_sha256"])
    if branch=="missing-basis":
        need(proposed is None and not (root/"sealed-checkpoint").exists() and not (root/"controller-pins").exists())
        return
    if branch=="between":
        # The signed counter is already visible but no companion checkpoint
        # ever existed. Do not infer the decision from that counter.
        os.kill(os.getpid(),signal.SIGKILL)
    def current():
        try:
            return current_read(root,state,db,cache)==readback
        except Refusal:
            return False
    pins=dict(trusted_lease=saved["lease"],trusted_observation_sha256=saved["observation_sha256"],
              trusted_receipt_sha256=saved["receipt_sha256"])
    sealed=seal_after_readback(proposed,**pins,trusted_candidate_sha256=proposed["candidate_sha256"],
                             verified_readback=readback,may_seal=current)
    pins["trusted_companion_sha256"]=sealed["companion_sha256"]
    private_write(root/"sealed-checkpoint",checkpoint_bytes(sealed,**pins,may_release=current,may_checkpoint=current))
    private_write(root/"controller-pins",canonical(pins).encode())
    first=project_for_recipient(sealed,**pins,may_release=current)
    private_write(root/"expected-public-shape",digest(canonical(first).encode()).encode())
    os.kill(os.getpid(),signal.SIGKILL)


def checkpoint_access(root):
    """Private fixture adapter; never derive authority from a public view."""
    root=Path(root)
    db,cache=root/"native.db",root/"fixtures"
    state=strict_json((root/"state").read_bytes())
    pins=strict_json((root/"controller-pins").read_bytes())
    checkpoint=(root/"sealed-checkpoint").read_bytes()
    need(not Path(state["checkout"]).exists())
    def current_result():
        return current_read(root,state,db,cache,no_io=True)
    def authorized():
        try:
            return current_result()["receipt_sha256"]==pins["trusted_receipt_sha256"]
        except Refusal:
            return False
    return checkpoint,dict(**pins,read_current_result=current_result,may_release=authorized),authorized


def recover_authorized(root):
    """Return the verified public view and a callback that revalidates the same receipt."""
    root=Path(root)
    checkpoint,access,authorized=checkpoint_access(root)
    visible=recover_view(checkpoint,**access)
    need(visible["decision"]=="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
         and digest(canonical(visible).encode()).encode()==(root/"expected-public-shape").read_bytes())
    return visible,authorized


def recover(root):
    visible,authorized=recover_authorized(root)
    need(authorized() is True)
    print(canonical(dict(decision=visible["decision"],source_removed=True,authenticated_readback=True,
                         exact_pre_crash_public_view=True,public_view=visible)))


def fork(action,root):
    return subprocess.run([sys.executable,"-B","-m","dev.m04.signed_advice_restart_fixture",action,str(root)],
                          capture_output=True,timeout=22,check=False)


def test(root,when):
    db,cache,state=initial(root)
    gone=fork(when,root)
    need(gone.returncode==-signal.SIGKILL)
    with Store(db,cache) as store:
        status=store.status()
        lease_count=store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        need(lease_count==1 and len(status["receipts"])==(0 if when=="before" else 1))
    shutil.rmtree(state["checkout"])  # only this disposable synthetic Git fixture
    if when=="before":
        need((root/"uncommitted-candidate").is_file() and not (root/"sealed-checkpoint").exists())
        try:
            current_read(root,state,db,cache,no_io=True)
        except Refusal:
            return dict(killed=True,leases=1,receipts=0,advice_released=False,candidate_only=True)
        raise Refusal("M04_UNCOMMITTED_RECEIPT_EXPOSED")
    resumed=fork("recover",root)
    if when=="between":
        need(resumed.returncode==2 and not resumed.stdout and not (root/"sealed-checkpoint").exists())
        literal=current_read(root,state,db,cache,no_io=True)
        need(literal.get("status")=="VERIFIED_DOCUMENT_RESULT_AVAILABLE")
        with Store(db,cache) as store:
            need(store.status()==status)
        return dict(killed=True,leases=1,receipts=1,authenticated_counter_only=True,advice_released=False)
    need(resumed.returncode==0)
    visible=strict_json(resumed.stdout)
    extra_view,authorized=recover_authorized(root)
    need(extra_view==visible["public_view"] and authorized() is True)
    with Store(db,cache) as store:
        need(store.status()==status)
        store.stop(project=signed.PROJECT)
    need(authorized() is False)
    stopped=fork("recover",root)
    need(stopped.returncode==2 and not stopped.stdout)
    return dict(killed=True,leases=1,receipts=1,advice_released=True,stop_withheld=True,
                retained_closure_refuses_after_stop=True,**visible)


def main():
    if len(sys.argv)==3:
        action,root=sys.argv[1],Path(sys.argv[2])
        try:
            if action=="recover":
                recover(root)
            else:
                need(action in ("before","between","after","missing-basis"))
                worker(root,action)
        except (Refusal,OSError,ValueError,TypeError):
            return 2
        return 0
    need(len(sys.argv)==1)
    with tempfile.TemporaryDirectory(prefix="m04-signed-advice-restart-") as root:
        base=Path(root)
        before=base/"before";before.mkdir(mode=0o700)
        between=base/"between";between.mkdir(mode=0o700)
        after=base/"after";after.mkdir(mode=0o700)
        result=dict(before_store_commit=test(before,"before"),
                    after_commit_before_companion=test(between,"between"),
                    after_companion_checkpoint=test(after,"after"),
                    m03_signed_receipt=True,oracle_used=False,model_used=False,original_files_used=False,
                    scope="FILE_BACKED_SYNTHETIC_GIT_WITH_FRESH_SIGNED_M03_READBACK")
    print(canonical(result))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
