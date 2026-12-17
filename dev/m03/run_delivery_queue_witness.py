"""Exercise the existing DEV queue with a pinned, expurgated M03 test delivery.

Only a synthetic provenance ticket is queued. A DONE_VERIFIED job means its
bytes matched, not that documents were read, a user was authorized, or a
model was called. This command uses only a new temporary Git repo and Store.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

from jarvis.core import Store, Refusal, canonical, digest, observe
from jarvis.m03_dossier_delivery import Delivery, SCHEMA, has_digest, signed_shape
from jarvis.memory import GitMemory
from jarvis.model import strict_json
from jarvis.supervisor import Supervisor

from dev.m04.owner_scenario import _run_git

PROJECT = "M03ReadbackDev"
TICKET = "document-proof-ticket.json"
TEST_ID = "D04-synthetic-readback"
TEST_DELIVERY = "ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7"
MAX = 16 * 1024


def require(ok, code):
    if not ok:
        raise Refusal("M03_QUEUE_WITNESS_" + code)


def build_ticket(raw, expected_delivery):
    require(type(raw) is bytes and 0 < len(raw) <= MAX, "INPUT_SIZE")
    d = strict_json(raw.decode("utf-8"))
    require(expected_delivery==TEST_DELIVERY and has_digest(d, "delivery_sha256") and d.get("delivery_sha256") == expected_delivery
            and d.keys() == {"schema", "status", "request_id", "attempt", "report", "delivery_sha256"}
            and d["request_id"] == TEST_ID and d["schema"] == SCHEMA
            and type(d["attempt"]) is int and d["attempt"] == 1
            and d["status"] == "DELIVERED_OFFLINE_READ", "INVALID_SYNTHETIC_DELIVERY")
    report=d["report"]
    contract={k:report[k] for k in ("commit", "mode", "plan_sha256")}
    Delivery.check_report(report, contract)
    return dict(schema="JARVIS-M03-DEV-QUEUE-PROOF-TICKET/1", kind="SYNTHETIC_REVIEW_CUSTODY",
                custody_id=d["request_id"], attempt=d["attempt"],
                plan_sha256=report["plan_sha256"], report_sha256=report["report_sha256"],
                literal_review_sha256=report["literal_review_sha256"],
                delivery_sha256=d["delivery_sha256"],
                document_execution=False, authority_granted=False, model_used=False)


def daemon_once(db, cache):
    # A new interpreter uses the repository's existing daemon. The state dir
    # is passed by us and is never the user's real Store.
    code=("import json,sys; from pathlib import Path; from jarvis.daemon import serve; "
          "print(json.dumps(serve(Path(sys.argv[1]),Path(sys.argv[2]),0.1,1,1)))")
    p=subprocess.run([sys.executable,"-B","-S","-c",code,str(db),str(cache)],
                     check=True,capture_output=True,timeout=10)
    return strict_json(p.stdout.decode("utf-8"))


def run(raw, expected_delivery, *, require_ambiguous_quarantine=False):
    ticket=build_ticket(raw,expected_delivery)
    wire=canonical(ticket).encode("utf-8")
    sha=digest(wire)
    with TemporaryDirectory(prefix="jarvis-witness-dev-") as home:
        root=Path(home)
        repo=root/"proof"
        repo.mkdir(mode=0o700)
        cache=root/"fixtures"
        cache.mkdir(mode=0o700)
        _run_git(repo,"init","-q","-b","main")
        (repo/TICKET).write_bytes(wire)
        spec=dict(op="sha256",name=TICKET,expected=sha,source_sha=sha,
                  label="Verify a synthetic documentary custody ticket, not a document mission",
                  priority=1,capability="local")
        (repo/"jarvis.json").write_text(canonical(dict(project=PROJECT,tasks=[spec])),encoding="utf-8")
        _run_git(repo,"add","-A")
        _run_git(repo,"commit","-qm","Synthetic M03 queue proof ticket only")
        def admit(store):
            item=Supervisor(store,[GitMemory(root,repo.name,PROJECT)]).admit_next()
            require(item["status"]=="ADMITTED","ADMIT")
            return item["task_id"]

        ambiguous=root/"ambiguous.sqlite"
        with Store(ambiguous,cache,create=True) as store:
            ambiguous_id=admit(store)
            stale=store.claim("first-worker",available=("local",),allowed_projects=(PROJECT,))
            require(stale is not None and stale["id"]==ambiguous_id,"INITIAL_LEASE")
            stale_result=observe(cache,stale["op"],stale["input"])
            store.stop()
        halt=daemon_once(ambiguous,cache)
        require(halt["last_result"]=="STOP" and halt["verified"]==0,"STOP_AFTER_RESTART")
        with Store(ambiguous,cache) as store:
            snap=store.status()
            held=snap["tasks"][0]
            locked=(held["status"]=="BLOCK" and held["reason"]=="STOP_EFFECT_OUTCOME_UNKNOWN")
            legacy=(held["status"]=="PENDING" and held["reason"]=="STOP_REVOKED")
            require(snap["global_stop"] and snap["receipts"]==[] and (locked or legacy),"STOP_EVIDENCE")
            require(not require_ambiguous_quarantine or locked,"AMBIGUOUS_QUARANTINE_REQUIRED")
            # Refuse the stale generation in either case. On a legacy release
            # never reopen this DB: it would automatically re-run this task.
            if locked:
                store.stop(value=False)
            try:
                store.finish(stale,stale_result)
            except Refusal as exc:
                require(str(exc)=="STALE_OR_STOPPED_LEASE","STALE_WRONG_REASON")
            else:
                raise Refusal("M03_QUEUE_WITNESS_STALE_ACCEPTED")
        if locked:
            blocked=daemon_once(ambiguous,cache)
            require(blocked["last_result"]=="IDLE_NO_ADMISSIBLE_WORK" and blocked["verified"]==0,
                    "AMBIGUOUS_TASK_WAS_REPLAYED")

        # New isolated case: a task never leased before STOP is safe to resume.
        db=root/"pending.sqlite"
        with Store(db,cache,create=True) as store:
            tid=admit(store)
            store.stop()
        pending_halt=daemon_once(db,cache)
        require(pending_halt["last_result"]=="STOP" and pending_halt["verified"]==0,"PENDING_STOP")
        with Store(db,cache) as store:
            snap=store.status()
            require(snap["tasks"][0]["attempts"]==0 and snap["receipts"]==[],"PREMATURE_LEASE")
            store.stop(value=False)
        resumed=daemon_once(db,cache)
        require(resumed["last_result"]=="DONE_VERIFIED" and resumed["verified"]==1,"RESUMED_QUEUE")
        replay=daemon_once(db,cache)
        require(replay["last_result"]=="IDLE_NO_ADMISSIBLE_WORK" and replay["verified"]==0,"REPLAYED")
        restored=root/"restored.sqlite"
        with Store(db,cache) as store:
            previous=store.status()
            store.backup(restored)
        with Store(restored,cache) as store:
            checked=store.status()
            require(checked==previous and len(checked["tasks"])==len(checked["receipts"])==1,"RESTORE")
            task,r=checked["tasks"][0],checked["receipts"][0]
            evidence=strict_json(r["evidence"])
            require(task["id"]==r["task_id"]==tid and task["attempts"]==1
                    and task["generation"]==r["generation"] and task["generation"]==1
                    and task["status"]=="DONE_VERIFIED"
                    and evidence["source_sha256"]==evidence["result"]==sha,"TASK_BINDING")
            require(store.provenance(tid)["source_sha"]==sha,"SOURCE_PROVENANCE")
            events=[row["kind"] for row in store.db.execute("SELECT kind FROM events ORDER BY seq")]
        require(events==["SUBMITTED","STOP","RESUME","LEASED","DONE_VERIFIED"],"EVENTS")
        return signed_shape(dict(schema="JARVIS-M03-DEV-QUEUE-WITNESS/1",
                                 status="SYNTHETIC_PROOF_TICKET_VERIFIED_AND_RESTORED",
                                 delivery_sha256=ticket["delivery_sha256"],
                                 source_report_sha256=ticket["report_sha256"], ticket_sha256=sha,
                                 queue_task_id=tid, queue_attempts=task["attempts"],
                                 stopped_worker_verified=halt["verified"],
                                 replay_worker_verified=replay["verified"],
                                 queue_receipts=1, events=events, stale_attempt_refused=True,
                                 ambiguous_attempt="QUARANTINED_AND_NOT_REPLAYED" if locked
                                                   else "LEGACY_PENDING_LEFT_STOPPED_BY_HARNESS",
                                 document_execution=False, model_used=False, authority_granted=False,
                                 production_qualified=False), "witness_sha256")


def read_file(path):
    fd=os.open(path,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        info=os.fstat(f.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_size<=MAX,"INPUT_FILE")
        return f.read(MAX+1)


def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--delivery",required=True)
    a.add_argument("--expected-delivery-sha256",required=True)
    a.add_argument("--require-ambiguous-quarantine", action="store_true")
    args=a.parse_args(argv)
    try:
        witness=run(read_file(args.delivery),args.expected_delivery_sha256,
                    require_ambiguous_quarantine=args.require_ambiguous_quarantine)
    except (Refusal,OSError,ValueError,TypeError,KeyError,RecursionError,subprocess.SubprocessError):
        print('{"status":"NO_WITNESS"}',file=sys.stderr)
        return 2
    print(canonical(witness))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
