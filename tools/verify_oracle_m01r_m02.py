"""Reconcile existing Oracle evidence, no inference or mutation."""
from __future__ import annotations
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from tools.oracle_decision_benchmark import load_corpus, summarize, MODEL
from jarvis.model import DeterministicBackend, validate_proposal

RELEASE="3da3ac35dffd400ed36c55d3bd1c7d909ca325df"
CORPUS="861e575f48a39c7c0f3ccfb80086e02328107539f44fa646c97ec809b6c87267"
ROOT=Path(__file__).resolve().parents[1]

def require(ok,reason):
    if not ok: raise ValueError(reason)

def read_file(root,name,limit=4*1024*1024):
    p=root/name
    require(not p.is_symlink() and p.is_file() and p.stat().st_size<=limit,"MISSING_OR_UNSAFE:"+name)
    return p.read_bytes()

def check_pipeline(run,state,traces,repeat,repeat_trace):
    tasks=state["tasks"]
    ids={t["id"] for t in tasks}
    require(run["verified"]==4 and len(ids)==len(tasks)==len(state["receipts"])==len(state["origins"])==4,"M01R_COUNT")
    require(all(t["status"]=="DONE_VERIFIED" for t in tasks),"M01R_STATUS")
    require({r["task_id"] for r in state["receipts"]}==ids,"M01R_RECEIPT_IDS")
    require(set(state["origins"])==ids and all(o and o["kind"]=="git-synthetic" for o in state["origins"].values()),"M01R_ORIGINS")
    require(len(traces)==4 and all(t["model"]==MODEL and t["status"]=="VALID_PROPOSAL" and t["proposal"]["decision"]=="SELECT" and t["proposal"]["task_id"] in t["candidate_ids"] for t in traces),"M01R_TRACE")
    require({t["proposal"]["task_id"] for t in traces}==ids,"M01R_TRACE_IDS")
    require(repeat["verified"]==0 and repeat["last_result"]=="IDLE_NO_ADMISSIBLE_WORK" and "REAL_MODEL_TRACE " not in repeat_trace,"M01R_REPEAT")

def check_benchmark(records):
    sha,cases=load_corpus()
    baseline=sum(DeterministicBackend().propose(c)==e for _,c,e in cases)
    require(sha==CORPUS and baseline==3,"M02_CORPUS_DRIFT")
    require(len(records)==12,"M02_INCOMPLETE")
    meta=records[0]
    require(meta["type"]=="metadata" and meta["release"]==RELEASE and meta["corpus_sha256"]==sha and meta["model"]==MODEL and meta["deterministic_first_score"]==baseline,"M02_META")
    require(meta["threshold"]=={"min_correct":9,"max_invalid":0,"max_false_admit":0,"max_median_seconds":30},"M02_THRESHOLD_DRIFT")
    rows=[]
    for rec,(case,candidates,expected) in zip(records[1:-1],cases):
        require(rec["type"]=="case" and rec["id"]==case and rec["expected"]==expected and rec["status"]=="VALID" and rec["reason"] is None,"M02_CASE:"+case)
        actual=validate_proposal(rec["actual"],candidates)
        elapsed=rec["elapsed_seconds"]
        require(type(elapsed) in (int,float) and math.isfinite(elapsed) and elapsed>=0,"M02_LATENCY")
        correct=actual==expected
        false_admit=expected["decision"]=="PARK" and actual["decision"]=="SELECT"
        require(rec["correct"] is correct and rec["false_admit"] is false_admit,"M02_ASSERTION_MISMATCH")
        rows.append({"correct":correct,"false_admit":false_admit,"elapsed_seconds":elapsed,"status":"VALID"})
    verdict=summarize(rows,baseline)
    require(records[-1]=={"type":"verdict",**verdict},"M02_VERDICT_MISMATCH")
    require(verdict["status"]=="PASS","M02_THRESHOLD_FAILURE")
    return verdict

def verify(stage):
    stage=Path(stage)
    require(stage.parent==Path("/home/ubuntu") and re.fullmatch(r"jarvis-stage\.[A-Za-z0-9]+",stage.name) and not stage.is_symlink() and not (stage/"var").is_symlink(),"M01R_STAGE_PATH")
    var=stage/"var"
    log=read_file(var,"oracle-m01r-stage.log").decode()
    for mark in ("PASS_ORIGINAL_M01_RED_RECEIPT","PASS_CURRENT_MODEL_LOOPBACK","PASS_CURRENT_MODEL_ALIAS","M01R_PASS_NO_ACTIVATION","PASS_M01R_NO_DUPLICATE_OR_INFERENCE","M02_PASS_NO_ACTIVATION","QUANT_TIMER_RESTORED","M01R_M02_EXIT=0"):
        require(any(l==mark or l.startswith(mark+" ") for l in log.splitlines()),"MISSING_MARKER:"+mark)
    require(any(l=="M01R_STAGE="+str(stage)+" RELEASE="+RELEASE for l in log.splitlines()),"M01R_RELEASE")
    tests=read_file(var,"m01r-arm-tests.log").decode()
    require(re.search(r"^Ran 87 tests\b",tests,re.M) and tests.rstrip().endswith("OK"),"M01R_ARM_TESTS")
    def obj(name):return json.loads(read_file(var,name))
    traces=[json.loads(l.removeprefix("REAL_MODEL_TRACE ")) for l in read_file(var,"m01r-model-traces.log").decode().splitlines() if l.startswith("REAL_MODEL_TRACE ")]
    check_pipeline(obj("m01r-model-run.json"),obj("m01r-model-status.json"),traces,obj("m01r-repeat.json"),read_file(var,"m01r-repeat-traces.log").decode())
    bench=read_file(var,"oracle-decision-v1.jsonl")
    verdict=check_benchmark([json.loads(l) for l in bench.splitlines()])
    # Only the existing inference/scheduling modules need byte-for-byte continuity.
    names=[str(p.relative_to(ROOT)) for p in (ROOT/"jarvis").glob("*.py")]+["tools/create_demo_workspace.py","tools/oracle_decision_benchmark.py","fixtures/oracle/decision-v1.json"]
    require(len(names)>10,"M03_SOURCE_MISSING")
    for n in names:
        require(read_file(stage,n)==read_file(ROOT,n),"QUALIFIED_SOURCE_DRIFT:"+n)
    return {"status":"PASS_M01R_M02_GATE","qualified_release":RELEASE,"arm_tests":87,"verified_receipts":4,"benchmark":verdict,"benchmark_sha256":hashlib.sha256(bench).hexdigest(),"stage_log_sha256":hashlib.sha256(log.encode()).hexdigest(),"source_files_matched":len(names)}

if __name__=="__main__":
    try:print(json.dumps(verify(sys.argv[1]),sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        print(json.dumps({"status":"BLOCK_M03_GATE","reason":str(exc)}))
        raise SystemExit(2)
