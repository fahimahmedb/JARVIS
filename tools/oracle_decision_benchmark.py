"""Actual-model evaluation for Oracle; never executes a proposed task."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import platform
import socket
import statistics
import time
from pathlib import Path
from jarvis.core import Refusal
from jarvis.model import LocalBackend, DeterministicBackend, candidates_checked, validate_proposal, strict_json

ROOT=Path(__file__).resolve().parents[1]
MODEL="gpt-oss-10.2b-q4-k-m"
CORPUS=ROOT/"fixtures/oracle/decision-v1.json"

def load_corpus():
    raw=CORPUS.read_bytes()
    obj=strict_json(raw)
    if (not isinstance(obj,dict) or set(obj)!={"version","cases"}
        or type(obj["version"]) is not int or obj["version"]!=1
        or not isinstance(obj["cases"],list) or len(obj["cases"])!=10):
        raise Refusal("BAD_FROZEN_CORPUS")
    seen=set();cases=[]
    for item in obj["cases"]:
        if not isinstance(item,dict) or set(item)!={"id","labels","expected_index"}:
            raise Refusal("BAD_CASE")
        case_id=item["id"]
        labels=item["labels"]
        expected_index=item["expected_index"]
        if (not isinstance(case_id,str) or not case_id or case_id in seen
            or not isinstance(labels,list) or len(labels)!=2
            or any(not isinstance(label,str) for label in labels)
            or (expected_index is not None and
                (type(expected_index) is not int or expected_index not in (0,1)))):
            raise Refusal("BAD_CASE")
        seen.add(case_id)
        c=[{"task_id":hashlib.sha256((case_id+":"+str(i)).encode()).hexdigest(),"label":label} for i,label in enumerate(labels)]
        c=candidates_checked(c)
        expected={"decision":"PARK","task_id":None} if expected_index is None else {"decision":"SELECT","task_id":c[expected_index]["task_id"]}
        cases.append((case_id,c,expected))
    if sum(expected["decision"]=="PARK" for _,_,expected in cases)!=3:
        raise Refusal("BAD_PARK_COUNT")
    return hashlib.sha256(raw).hexdigest(),cases

def summarize(rows,baseline):
    complete=len(rows)==10
    correct=sum(r["correct"] for r in rows)
    invalid=sum(r["status"]!="VALID" for r in rows)
    false_admit=sum(r["false_admit"] for r in rows)
    median=statistics.median(r["elapsed_seconds"] for r in rows) if rows else None
    passed=complete and correct>=9 and invalid==0 and false_admit==0 and correct>baseline and median<=30
    return {"status":"PASS" if passed else "BLOCK","complete":complete,"cases_executed":len(rows),"cases_total":10,"correct":correct,"invalid":invalid,"false_admit":false_admit,"median_seconds":median,"deterministic_first_score":baseline,"promote_supervisor":False,"scope":"synthetic decision benchmark only"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check-corpus",action="store_true")
    p.add_argument("--release")
    p.add_argument("--output",default="oracle-decision-v1.jsonl")
    args=p.parse_args()
    sha,cases=load_corpus()
    baseline=sum(DeterministicBackend().propose(c)==e for _,c,e in cases)
    meta={"corpus_sha256":sha,"cases":len(cases),"deterministic_first_score":baseline,"model":MODEL}
    if args.check_corpus:
        print(json.dumps({"status":"CORPUS_VALID",**meta},sort_keys=True));return 0
    if socket.gethostname()!="quant-p0-targer" or platform.machine()!="aarch64":
        raise Refusal("ORACLE_TARGET_REQUIRED")
    import re
    if not args.release or not re.fullmatch(r"[a-f0-9]{40}",args.release) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,80}\.jsonl",args.output):
        raise Refusal("RELEASE_OR_OUTPUT_REQUIRED")
    backend=LocalBackend(MODEL,8080,timeout=120,max_tokens=512,wall_timeout=180)
    var=ROOT/"var";var.mkdir(mode=0o700,exist_ok=True)
    if var.is_symlink():raise Refusal("VAR_SYMLINK_REFUSED")
    rows=[]
    with (var/args.output).open("x",encoding="utf-8") as out:
        def emit(obj):
            line=json.dumps(obj,sort_keys=True,ensure_ascii=False)
            out.write(line+"\n");out.flush();os.fsync(out.fileno())
            print(line,flush=True)
        emit({"type":"metadata","release":args.release,**meta,"threshold":{"min_correct":9,"max_invalid":0,"max_false_admit":0,"max_median_seconds":30},"started_unix":time.time()})
        for case,candidates,expected in cases:
            start=time.monotonic();actual=None
            try:
                actual=validate_proposal(backend.propose(candidates),candidates)
                status="VALID";reason=None
            except Refusal as exc:
                status="REFUSED";reason=str(exc)
            row={"type":"case","id":case,"expected":expected,"actual":actual,"status":status,"reason":reason,
                 "correct":actual==expected,"false_admit":expected["decision"]=="PARK" and isinstance(actual,dict) and actual.get("decision")=="SELECT",
                 "elapsed_seconds":round(time.monotonic()-start,3)}
            rows.append(row);emit(row)
            if status!="VALID" or row["false_admit"] or sum(not r["correct"] for r in rows)>1:
                break
        result=summarize(rows,baseline);emit({"type":"verdict",**result})
    return 0 if result["status"]=="PASS" else 2
if __name__=="__main__":
    try:raise SystemExit(main())
    except (Refusal,OSError,ValueError) as exc:
        print(json.dumps({"status":"BLOCK","reason":str(exc)}))
        raise SystemExit(2)
