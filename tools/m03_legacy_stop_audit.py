"""Audit one closed legacy Store copy without reopening it as a worker.

Reports counts only. A second lease after an applicable STOP is evidence
of another acquisition, not proof of an external effect or authority.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import sys

MAX_BYTES=32*1024*1024
MAX_TASKS=5_000
MAX_EVENTS=50_000
HEX64=re.compile(r"[a-f0-9]{64}")
PROJECT=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}")
END={"LEASE_EXPIRED","BLOCK","DONE_VERIFIED","PARK","UNKNOWN"}
KIND=END|{"LEASED","STOP","RESUME"}
STATES={"PENDING","LEASED","DONE_VERIFIED","BLOCK","PARK","UNKNOWN"}


class Refused(ValueError):
    pass


def require(ok, code):
    if not ok:
        raise Refused(code)


def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)


def read_closed(snapshot):
    p=Path(snapshot)
    def clean():
        return not any(os.path.lexists(str(p)+ext) for ext in ("-wal","-shm","-journal"))
    require(clean(),"SIDECAR_PRESENT")
    fd=os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        before=os.fstat(f.fileno())
        require(stat.S_ISREG(before.st_mode) and 0<before.st_size<=MAX_BYTES,"INPUT_NOT_BOUNDED")
        raw=f.read(MAX_BYTES+1)
        after=os.fstat(f.fileno())
    latest=p.lstat()
    def proof(v):
        return v.st_dev,v.st_ino,v.st_size,v.st_mtime_ns,v.st_ctime_ns
    require(len(raw)==before.st_size and proof(before)==proof(after)==proof(latest) and clean(),
            "INPUT_CHANGED")
    return raw


def unique_pairs(items):
    result={}
    for key,value in items:
        require(key not in result,"DUPLICATE_EVENT_KEY")
        result[key]=value
    return result


def analyze(raw):
    require(type(raw) is bytes and 0<len(raw)<=MAX_BYTES and raw.startswith(b"SQLite format 3\x00"),
            "SQLITE_INPUT")
    with closing(sqlite3.connect(":memory:")) as db:
        require(hasattr(db,"deserialize"),"SQLITE_DESERIALIZE_UNAVAILABLE")
        db.deserialize(raw)
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        ticks=0
        def budget():
            nonlocal ticks
            ticks+=1
            return int(ticks>20_000)
        db.set_progress_handler(budget,1000)
        structures=dict(db.execute("SELECT name,type FROM sqlite_master WHERE name IN ('tasks','events','control')"))
        require(structures=={"tasks":"table","events":"table","control":"table"},"UNKNOWN_STORE_SCHEMA")
        require(db.execute("PRAGMA quick_check(1)").fetchone()==("ok",),"SQLITE_INTEGRITY")
        stop=db.execute("SELECT stopped FROM control WHERE id=1").fetchone()
        require(stop is not None and type(stop[0]) is int and stop[0] in (0,1),"STOP_STATE_INVALID")
        tasks={}
        rows=db.execute("SELECT id,project,status,reason FROM tasks LIMIT ?",(MAX_TASKS+1,)).fetchall()
        require(len(rows)<=MAX_TASKS,"TASK_LIMIT")
        for task,project,state,reason in rows:
            require(type(task) is str and HEX64.fullmatch(task) and type(project) is str
                    and PROJECT.fullmatch(project) and state in STATES,"TASK_SHAPE")
            tasks[task]=(project,state,reason)
        glob=0; projects={}; live={}; crossed=set(); reissued=set(); attempts={}
        total=0
        def past_stop(task, sequence):
            return max(glob,projects.get(tasks[task][0],0))>sequence
        selected=tuple(sorted(KIND))
        for seq,kind,task,detail in db.execute(
                "SELECT seq,kind,task_id,detail FROM events WHERE kind IN ("
                +",".join("?" for _ in selected)+") ORDER BY seq LIMIT ?",selected+(MAX_EVENTS+1,)):
            total+=1
            require(total<=MAX_EVENTS and type(seq) is int and seq>0,"EVENT_LIMIT")
            require(type(detail) is str and len(detail)<=4096,"EVENT_SIZE")
            e=json.loads(detail,object_pairs_hook=unique_pairs)
            require(type(e) is dict,"EVENT_SHAPE")
            if kind in {"STOP","RESUME"}:
                scope=e.get("project")
                require(task is None and set(e)=={"project"} and (scope is None or
                        (type(scope) is str and PROJECT.fullmatch(scope))),"CONTROL_SCOPE")
                if kind=="STOP":
                    if scope is None: glob=seq
                    else: projects[scope]=seq
                continue
            require(task in tasks,"EVENT_UNKNOWN_TASK")
            if task in live and past_stop(task,live[task]):
                crossed.add(task)
            if kind=="LEASED":
                generation=e.get("generation")
                require(type(generation) is int and generation>attempts.get(task,0),"LEASE_GENERATION")
                if task in crossed:
                    reissued.add(task)
                attempts[task]=generation
                live[task]=seq
            else:
                live.pop(task,None)
        for task,seq in live.items():
            if past_stop(task,seq):
                crossed.add(task)
        counts=dict(retained_legacy_markers=0,ambiguous_without_marker=0,reacquired_after_stop=len(reissued),
                    reacquired_now_done=0,quarantined_after_stop=0)
        for task,(_,state,reason) in tasks.items():
            if state=="PENDING" and reason=="STOP_REVOKED":
                counts["retained_legacy_markers"]+=1
            elif task in crossed and state in {"PENDING","LEASED","PARK"}:
                counts["ambiguous_without_marker"]+=1
            if task in reissued and state=="DONE_VERIFIED":
                counts["reacquired_now_done"]+=1
            if task in crossed and state=="BLOCK" and reason=="STOP_EFFECT_OUTCOME_UNKNOWN":
                counts["quarantined_after_stop"]+=1
        status=("MANUAL_REVIEW_REQUIRED" if any(counts[k] for k in
                ("retained_legacy_markers","ambiguous_without_marker","reacquired_after_stop"))
                else "NO_RETAINED_REPLAY_SIGNAL")
        out=dict(schema="JARVIS-M03-LEGACY-STOP-SNAPSHOT-AUDIT/1",status=status,
                 snapshot_sha256=hashlib.sha256(raw).hexdigest(),
                 tasks_scanned=len(tasks),relevant_events_scanned=total,snapshot_stopped=bool(stop[0]),
                 counts=counts,external_effect_replayed="NOT_ESTABLISHED",
                 history_complete="NOT_ATTESTED",automatic_readmission=False,authority_granted=False)
        return dict(out,audit_sha256=hashlib.sha256(canonical(out).encode()).hexdigest())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--closed-copy",required=True)
    opt=parser.parse_args()
    try:
        report=analyze(read_closed(opt.closed_copy))
    except (Refused,ValueError,OSError,TypeError,sqlite3.Error,RecursionError):
        print('{"status":"UNVERIFIED","automatic_readmission":false}',file=sys.stderr)
        return 2
    print(canonical(report))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
