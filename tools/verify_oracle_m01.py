"""Read the already-executed M01 receipt; never repeats the gate."""
import hashlib
import json
import re
import sys
from pathlib import Path

RELEASE="dc8309a14c21968cbd645cd1a080ffbfe6e7a050"
MODEL="gpt-oss-10.2b-q4-k-m"

def verify(stage):
    stage=Path(stage)
    if stage.parent!=Path("/home/ubuntu") or not re.fullmatch(r"jarvis-stage\.[A-Za-z0-9]+",stage.name) or stage.is_symlink() or (stage/"var").is_symlink():
        raise ValueError("M01_STAGE_PATH_REFUSED")
    var=stage/"var"
    def read(name):
        path=var/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size>4*1024*1024:
            raise ValueError("M01_LOG_NOT_AVAILABLE:"+name)
        return path.read_bytes()
    log=read("oracle-stage.log").decode()
    for marker in ("RELEASE="+RELEASE,"MODEL_IDENTITY_PASS","QUANT_WORKERS_QUIESCENT","PASS_REAL_MODEL_SYNTHETIC_PIPELINE","PASS_NO_DUPLICATE","M01_PASS_NO_H24_ACTIVATION","QUANT_TIMER_RESTORED","STAGE_EXIT=0"):
        if marker not in log.splitlines() and not any(l.startswith(marker+" ") for l in log.splitlines()):
            raise ValueError("M01_GATE_MISSING:"+marker)
    model=re.findall(r"^MODEL_PID=(\d+) LOOPBACK_PORT=8080$",log,re.M)
    if len(model)!=1:raise ValueError("M01_MODEL_PID")
    tests=read("oracle-tests.log").decode()
    if not re.search(r"^Ran 84 tests\b",tests,re.M) or not tests.rstrip().endswith("OK"):
        raise ValueError("M01_ARM_TESTS_NOT_VERIFIED")
    run=json.loads(read("oracle-model-run.json"));state=json.loads(read("oracle-model-status.json"))
    repeat=json.loads(read("oracle-repeat.json"))
    ids={t["id"] for t in state["tasks"]}
    if not (len(ids)==len(state["tasks"])==len(state["receipts"])==len(state["origins"])==4 and run["verified"]==4 and all(t["status"]=="DONE_VERIFIED" for t in state["tasks"]) and set(state["origins"])==ids and all(o and o["kind"]=="git-synthetic" for o in state["origins"].values()) and repeat["verified"]==0 and repeat["last_result"]=="IDLE_NO_ADMISSIBLE_WORK"):
        raise ValueError("M01_E2E_INVARIANT")
    traces=[json.loads(line.removeprefix("REAL_MODEL_TRACE ")) for line in log.splitlines() if line.startswith("REAL_MODEL_TRACE ")]
    if not (len(traces)==4 and all(t["model"]==MODEL and t["status"]=="VALID_PROPOSAL" and t["proposal"]["decision"]=="SELECT" and t["proposal"]["task_id"] in t["candidate_ids"] for t in traces) and {t["proposal"]["task_id"] for t in traces}==ids):
        raise ValueError("M01_REAL_PROPOSAL_TRACE_INVARIANT")
    return {"status":"PASS_M01_RECEIPT","release":RELEASE,"model_pid":int(model[0]),"tests":84,"receipts":4,"real_proposals":4,"stage_log_sha256":hashlib.sha256(log.encode()).hexdigest()}

if __name__=="__main__":
    try:print(json.dumps(verify(sys.argv[1]),sort_keys=True))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(json.dumps({"status":"BLOCK_M01_RECEIPT","reason":str(exc)}))
        raise SystemExit(2)
