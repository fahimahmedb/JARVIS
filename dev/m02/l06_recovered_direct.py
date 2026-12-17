"""DEV only: choose a direct L06 judgment in a new process after a private checkpoint."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile

from dev.m02.l06_tool_judgment import direct_judgment, RECONCILE
from dev.m04 import signed_advice_restart_fixture as fixture
from jarvis.core import Store, Refusal, canonical
from jarvis.model import strict_json


def need(ok, reason):
    if not ok:
        raise Refusal(reason)


def drive_fresh_process(root):
    """No paths/proof pins/tasks are returned in the decision; no raw document read."""
    state=strict_json((root/"state").read_bytes())
    db,cache=root/"native.db",root/"fixtures"
    if not (root/"sealed-checkpoint").is_file():
        try:
            counters=fixture.current_read(root,state,db,cache,no_io=True)
        except Refusal:
            return dict(status="NO_AUTHENTICATED_RESULT",action=None,model_calls=0)
        need(counters["status"]=="VERIFIED_DOCUMENT_RESULT_AVAILABLE","L06_COUNTER_SCOPE")
        return dict(status="COUNTERS_ONLY_NO_OPINION",action=None,model_calls=0)
    view,authorized=fixture.recover_authorized(root)
    result=direct_judgment(view,authorized,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
    need(result.get("decision_route")=="VERIFIED_RULE_NO_MODEL" and result["public_action"]==RECONCILE
         and result["wire_calls"]==0 and result["new_execution_authority"] is False
         and len(result["synthetic_reviewed_evidence"])==2 and authorized(),
         "L06_RECOVERED_OPINION_NOT_VERIFIED")
    return dict(status="VERIFIED_RECOVERED_OPINION",result=result,model_calls=0)


def new_process(root):
    return subprocess.run([sys.executable,"-B","-m","dev.m02.l06_recovered_direct","decide",str(root)],
                          stdin=subprocess.DEVNULL,capture_output=True,timeout=22,check=False)


def test(root,when):
    db,cache,state=fixture.initial(root)
    gone=fixture.fork(when,root)
    need(gone.returncode==-signal.SIGKILL,"L06_EXPECTED_ACTUAL_WORKER_EXIT")
    with Store(db,cache) as store:
        snap=store.status()
        leases=store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        need(leases==1 and len(snap["receipts"])==(0 if when=="before" else 1),
             "L06_WRONG_NUMBER_OF_LEASES_OR_RECEIPTS")
    path=Path(state["checkout"]).resolve(strict=True)
    need(path!=root.resolve(strict=True) and path.is_relative_to(root.resolve(strict=True)),"L06_NOT_DISPOSABLE_GIT")
    shutil.rmtree(path)
    fresh=new_process(root)
    need(fresh.returncode==0,"L06_FRESH_CHILD_DID_NOT_PRODUCE_A_VERIFIED_RESULT")
    got=strict_json(fresh.stdout)
    want={"before":"NO_AUTHENTICATED_RESULT", "between":"COUNTERS_ONLY_NO_OPINION",
          "after":"VERIFIED_RECOVERED_OPINION"}[when]
    need(got["status"]==want and got["model_calls"]==0,"L06_WRONG_RECOVERY_DECISION")
    if when!="after":
        need(got["action"] is None,"L06_INVENTED_OPINION_AFTER_RESTART")
    with Store(db,cache) as store:
        need(store.status()==snap,"L06_NEW_PROCESS_CHANGED_QUEUE_OR_RECEIPT")
        if when=="after":
            store.stop(project=fixture.signed.PROJECT)
    stopped=False
    if when=="after":
        refused=new_process(root)
        need(refused.returncode==2 and not refused.stdout,"L06_STOP_EXPOSED_RECOVERED_OPINION")
        stopped=True
    return dict(when=when, worker_was_killed=True, new_process_consumer=True, source_fixture_removed=True,
                document_leases=leases, document_receipts=len(snap["receipts"]),
                stop_withheld=stopped, judgment=got)


def main():
    if len(sys.argv)==3 and sys.argv[1]=="decide":
        try:
            result=drive_fresh_process(Path(sys.argv[2]))
        except (Refusal,OSError,ValueError,TypeError):
            return 2
        print(canonical(result))
        return 0
    need(len(sys.argv)==1,"L06_USAGE")
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="m02-l06-direct-recovered-") as work:
        root=Path(work)
        rows=[]
        for when in ("before","between","after"):
            p=root/when
            p.mkdir(mode=0o700)
            rows.append(test(p,when))
    print(canonical(dict(scope="DEV_SYNTHETIC_GIT_SQLITE_M03_M04_M02",cases=rows,
                         model_calls=0,oracle_contact=False,public_delivery_proven=False)))
    return 0

if __name__=="__main__":
    raise SystemExit(main())
