#!/usr/bin/env bash
# OWNER: resume after the observed M01 refusal. Never redo the unchanged original gate.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/.."
STAGE="$1"
RELEASE="$2"

validate_stage_receipts() {
    local stage=$1 parent path owner mode bits name file size
    parent=$(dirname -- "$stage")

    if [[ ! -d "$parent" || -L "$parent" ]]; then
        printf 'BLOCK_M01R_STAGE_PARENT_TYPE\n' >&2
        return 2
    fi
    if ! read -r owner mode < <(stat -c '%u %a' -- "$parent"); then
        printf 'BLOCK_M01R_STAGE_PARENT_STAT\n' >&2
        return 2
    fi
    if [[ "$owner" != 0 && "$owner" != "$EUID" ]]; then
        printf 'BLOCK_M01R_STAGE_PARENT_OWNER\n' >&2
        return 2
    fi
    bits=$((8#$mode))
    if (( (bits & 0022) != 0 && (bits & 01000) == 0 )); then
        printf 'BLOCK_M01R_STAGE_PARENT_UNTRUSTED\n' >&2
        return 2
    fi

    for path in "$stage" "$stage/var"; do
        if [[ ! -d "$path" || -L "$path" ]]; then
            printf 'BLOCK_M01R_STAGE_DIRECTORY_TYPE\n' >&2
            return 2
        fi
        if ! read -r owner mode < <(stat -c '%u %a' -- "$path"); then
            printf 'BLOCK_M01R_STAGE_DIRECTORY_STAT\n' >&2
            return 2
        fi
        if [[ "$owner" != 0 && "$owner" != "$EUID" ]]; then
            printf 'BLOCK_M01R_STAGE_DIRECTORY_OWNER\n' >&2
            return 2
        fi
        bits=$((8#$mode))
        if (( (bits & 0022) != 0 )); then
            printf 'BLOCK_M01R_STAGE_DIRECTORY_WRITABLE\n' >&2
            return 2
        fi
    done

    for name in oracle-stage.log oracle-tests.log oracle-model-run.json oracle-model-status.json; do
        file="$stage/var/$name"
        if [[ ! -f "$file" || -L "$file" ]]; then
            printf 'BLOCK_M01R_STAGE_RECEIPT_TYPE:%s\n' "$name" >&2
            return 2
        fi
        if ! read -r owner mode < <(stat -c '%u %a' -- "$file"); then
            printf 'BLOCK_M01R_STAGE_RECEIPT_STAT:%s\n' "$name" >&2
            return 2
        fi
        if [[ "$owner" != 0 && "$owner" != "$EUID" ]]; then
            printf 'BLOCK_M01R_STAGE_RECEIPT_OWNER:%s\n' "$name" >&2
            return 2
        fi
        bits=$((8#$mode))
        if (( (bits & 0022) != 0 )); then
            printf 'BLOCK_M01R_STAGE_RECEIPT_WRITABLE:%s\n' "$name" >&2
            return 2
        fi
        size=$(stat -c '%s' -- "$file") || {
            printf 'BLOCK_M01R_STAGE_RECEIPT_SIZE_STAT:%s\n' "$name" >&2
            return 2
        }
        if [[ ! "$size" =~ ^[0-9]+$ ]] || (( size > 4194304 )); then
            printf 'BLOCK_M01R_STAGE_RECEIPT_SIZE:%s\n' "$name" >&2
            return 2
        fi
    done
}
test "$(hostname)" = quant-p0-targer
test "$(uname -m)" = aarch64
[[ "$RELEASE" =~ ^[a-f0-9]{40}$ ]]
[[ "$STAGE" =~ ^/home/ubuntu/jarvis-stage\.[A-Za-z0-9]+$ ]]
validate_stage_receipts "$STAGE"

prepare_run_dir() {
    local base=$1 parent_owner parent_mode parent_bits base_owner base_mode base_bits

    # This helper is intentionally limited to the single child directory used by this script.
    if [[ "$base" != "var" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_NAME\n' >&2
        return 2
    fi

    # The current working directory is the parent of var. A writable parent is
    # acceptable only when sticky-bit ownership prevents foreign UID renames.
    if [[ ! -d . || -L . ]]; then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_TYPE\n' >&2
        return 2
    fi
    if ! read -r parent_owner parent_mode < <(stat -c '%u %a' -- .); then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_STAT\n' >&2
        return 2
    fi
    if [[ "$parent_owner" != 0 && "$parent_owner" != "$EUID" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_OWNER\n' >&2
        return 2
    fi
    parent_bits=$((8#$parent_mode))
    if (( (parent_bits & 0022) != 0 && (parent_bits & 01000) == 0 )); then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_UNTRUSTED\n' >&2
        return 2
    fi

    if [[ -L "$base" || ( -e "$base" && ! -d "$base" ) ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_UNSAFE\n' >&2
        return 2
    fi
    if [[ ! -e "$base" ]]; then
        mkdir -m 700 -- "$base" || {
            printf 'BLOCK_M01R_RUN_DIR_BASE_CREATE\n' >&2
            return 2
        }
    fi
    if [[ -L "$base" || ! -d "$base" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_CHANGED\n' >&2
        return 2
    fi
    if ! read -r base_owner base_mode < <(stat -c '%u %a' -- "$base"); then
        printf 'BLOCK_M01R_RUN_DIR_BASE_STAT\n' >&2
        return 2
    fi
    if [[ "$base_owner" != "$EUID" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_OWNER\n' >&2
        return 2
    fi
    # The group mode bits include the POSIX access-ACL mask. A mode-0700
    # mkdir/mktemp also masks inherited default-ACL permissions.
    base_bits=$((8#$base_mode))
    if (( (base_bits & 0022) != 0 )); then
        printf 'BLOCK_M01R_RUN_DIR_BASE_WRITABLE\n' >&2
        return 2
    fi

    mktemp -d "$base/oracle-m01r.XXXXXXXX"
}

RUN_DIR="$(prepare_run_dir var)" || exit 2
exec > >(tee "$RUN_DIR/oracle-m01r-stage.log") 2>&1
echo "M01R_STAGE=$PWD RELEASE=$RELEASE"
echo "M01R_RUN_DIR=$RUN_DIR"
python3 - "$STAGE" <<'PY'
# M01_STAGE_RECEIPT_READER_BEGIN
import json,re,sys,os,stat
from pathlib import Path
from datetime import datetime
stage=Path(sys.argv[1])
def trusted_parent(path):
    try:
        st=path.lstat()
    except OSError:
        raise SystemExit("BLOCK_ORIGINAL_STAGE_PARENT")
    if not stat.S_ISDIR(st.st_mode) or st.st_uid not in (0,os.geteuid()):
        raise SystemExit("BLOCK_ORIGINAL_STAGE_PARENT")
    if (st.st_mode & 0o022) and not (st.st_mode & stat.S_ISVTX):
        raise SystemExit("BLOCK_ORIGINAL_STAGE_PARENT")
def trusted_dir(path,label):
    try:
        st=path.lstat()
    except OSError:
        raise SystemExit("BLOCK_ORIGINAL_STAGE_DIRECTORY:"+label)
    if not stat.S_ISDIR(st.st_mode) or st.st_uid not in (0,os.geteuid()) or (st.st_mode & 0o022):
        raise SystemExit("BLOCK_ORIGINAL_STAGE_DIRECTORY:"+label)
trusted_parent(stage.parent)
trusted_dir(stage,"STAGE")
p=stage/"var"
trusted_dir(p,"VAR")
def read(name):
    f=p/name
    try:
        st=f.lstat()
    except OSError:
        raise SystemExit("BLOCK_ORIGINAL_RECEIPT:"+name)
    if not stat.S_ISREG(st.st_mode) or st.st_uid not in (0,os.geteuid()) or (st.st_mode & 0o022) or st.st_size>4*1024*1024:
        raise SystemExit("BLOCK_ORIGINAL_RECEIPT:"+name)
    return f.read_text()
# M01_STAGE_RECEIPT_READER_END
log=read("oracle-stage.log")
for mark in ("RELEASE=dc8309a14c21968cbd645cd1a080ffbfe6e7a050","MODEL_PID=790 LOOPBACK_PORT=8080","MODEL_IDENTITY_PASS","QUANT_WORKERS_QUIESCENT","QUANT_TIMER_RESTORED","STAGE_EXIT=1"):
    assert mark in log.splitlines(),mark
tests=read("oracle-tests.log")
assert re.search(r"^Ran 84 tests\b",tests,re.M) and tests.rstrip().endswith("OK")
traces=[json.loads(line.removeprefix("REAL_MODEL_TRACE ")) for line in log.splitlines() if line.startswith("REAL_MODEL_TRACE ")]
assert len(traces)==4 and all(t["reason"]=="INVALID_PROPOSAL_FIELDS" and t["status"]=="REFUSED" for t in traces)
run=json.loads(read("oracle-model-run.json"));state=json.loads(read("oracle-model-status.json"))
assert run["verified"]==0 and not state["tasks"] and not state["receipts"]
print("PASS_ORIGINAL_M01_RED_RECEIPT", "84 ARM tests", "four real refusals", "zero receipts")
PY
sudo -n true
systemctl is-active --quiet quant-local-model.service
MODEL_PID="$(systemctl show quant-local-model.service -p MainPID --value)"
test "$MODEL_PID" = 790
sudo -n ss -H -ltnp | python3 -c '
import sys,re
ports=set()
for line in sys.stdin:
    if re.search(r"pid=790(?:,|\))",line):
        address=line.split()[3]
        if not address.startswith("127.0.0.1:"):raise SystemExit("BLOCK_MODEL_NON_LOOPBACK")
        ports.add(int(address.rsplit(":",1)[1]))
assert ports=={8080},ports
print("PASS_CURRENT_MODEL_LOOPBACK")
'
WEIGHT=/opt/quant-research-local-model/models/456fa90a60ea5249f26c0c2e5c69aab5a91d4676/gpt-oss-10b-q4_k_m.gguf
test "$(sudo -n stat -c %s "$WEIGHT")" = 7723072288
test "$(sudo -n stat -c %Z "$WEIGHT")" -le "$(date -u -d '2026-12-12 13:21:28' +%s)"
echo "REUSE_ORIGINAL_WEIGHT_HASH unchanged-size-and-ctime-same-service-pid; not a new hash"
python3 - <<'PY'
import http.client,json
c=http.client.HTTPConnection("127.0.0.1",8080,timeout=10)
try:
    c.request("GET","/v1/models");r=c.getresponse()
    assert r.status==200
    assert "gpt-oss-10.2b-q4-k-m" in [m.get("id") for m in json.loads(r.read(65537))["data"]]
finally:c.close()
print("PASS_CURRENT_MODEL_ALIAS")
PY
# Changes affect core transport/scheduler; requalify the new release once, before model calls.
python3 -m unittest discover -s tests -v > "$RUN_DIR/m01r-arm-tests.log" 2>&1 || { tail -60 "$RUN_DIR/m01r-arm-tests.log"; exit 1; }
tail -5 "$RUN_DIR/m01r-arm-tests.log"
grep -Eq '^Ran 87 tests\b' "$RUN_DIR/m01r-arm-tests.log"
python3 tools/check_governance.py
TIMER=quant-research-worker-v2.timer
WAS_ACTIVE=0
restore_timer() {
    rc=$?
    trap - EXIT
    if [[ "$WAS_ACTIVE" = 1 ]]; then
        if sudo -n systemctl start "$TIMER" && systemctl is-active --quiet "$TIMER"; then
            echo "QUANT_TIMER_RESTORED"
        else
            echo "BLOCK_QUANT_TIMER_RESTORE"
            rc=1
        fi
    fi
    echo "M01R_M02_EXIT=$rc"
    exit "$rc"
}
trap restore_timer EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
if systemctl is-active --quiet "$TIMER"; then
    WAS_ACTIVE=1
    sudo -n systemctl stop "$TIMER"
else
    echo "BLOCK_QUANT_TIMER_NOT_ACTIVE_BEFORE_REPAIR"; exit 2
fi
for unit in "$TIMER" quant-research-worker.timer quant-research-worker.service quant-research-worker-v2.service; do
    test "$(systemctl show "$unit" -p ActiveState --value)" = inactive
done
CLAIM="$STAGE/var/m01r-gptoss-choice.claim"
mkdir "$CLAIM" || { echo "BLOCK_M01R_ALREADY_CLAIMED"; exit 2; }
printf '%s\n' "$RELEASE" "$PWD" > "$CLAIM/identity"
DEMO="$(python3 tools/create_demo_workspace.py)"
echo "WORKSPACE=$DEMO"
python3 -m jarvis.pilot --workspace "$DEMO" init
echo "M01R_REAL_MODEL_START"
python3 -m jarvis.pilot --workspace "$DEMO" run --max-wakes 4 --interval 0.1 --local-model gpt-oss-10.2b-q4-k-m --model-port 8080 > "$RUN_DIR/m01r-model-run.json" 2> "$RUN_DIR/m01r-model-traces.log" || { cat "$RUN_DIR/m01r-model-traces.log" "$RUN_DIR/m01r-model-run.json"; exit 2; }
cat "$RUN_DIR/m01r-model-traces.log" "$RUN_DIR/m01r-model-run.json"
python3 -m jarvis.pilot --workspace "$DEMO" status > "$RUN_DIR/m01r-model-status.json"
python3 - "$RUN_DIR" <<'PY'
import json,sys
from pathlib import Path
run_dir=Path(sys.argv[1])
r=json.loads((run_dir/"m01r-model-run.json").read_text())
s=json.loads((run_dir/"m01r-model-status.json").read_text())
traces=[json.loads(x.removeprefix("REAL_MODEL_TRACE ")) for x in (run_dir/"m01r-model-traces.log").read_text().splitlines() if x.startswith("REAL_MODEL_TRACE ")]
ids={t["id"] for t in s["tasks"]}
assert r["verified"]==4 and len(ids)==len(s["tasks"])==len(s["receipts"])==len(s["origins"])==4, (r,len(s["receipts"]))
assert all(t["status"]=="DONE_VERIFIED" for t in s["tasks"])
assert all(o and o["kind"]=="git-synthetic" for o in s["origins"].values())
assert len(traces)==4 and all(t["model"]=="gpt-oss-10.2b-q4-k-m" and t["status"]=="VALID_PROPOSAL" and t["proposal"]["decision"]=="SELECT" and t["proposal"]["task_id"] in t["candidate_ids"] for t in traces)
assert {t["proposal"]["task_id"] for t in traces}==ids
print("PASS_M01R_REAL_MODEL_SYNTHETIC_PIPELINE",len(ids))
PY
python3 -m jarvis.pilot --workspace "$DEMO" run --max-wakes 1 --interval 0.1 --local-model gpt-oss-10.2b-q4-k-m --model-port 8080 > "$RUN_DIR/m01r-repeat.json" 2> "$RUN_DIR/m01r-repeat-traces.log"
python3 - "$RUN_DIR" <<'PY'
import json,sys
from pathlib import Path
run_dir=Path(sys.argv[1])
r=json.loads((run_dir/"m01r-repeat.json").read_text())
assert r["verified"]==0 and r["last_result"]=="IDLE_NO_ADMISSIBLE_WORK",r
assert not any(x.startswith("REAL_MODEL_TRACE ") for x in (run_dir/"m01r-repeat-traces.log").read_text().splitlines())
print("PASS_M01R_NO_DUPLICATE_OR_INFERENCE")
PY
sha256sum "$RUN_DIR/m01r-arm-tests.log" "$RUN_DIR/m01r-model-run.json" "$RUN_DIR/m01r-model-traces.log" "$RUN_DIR/m01r-model-status.json" "$RUN_DIR/m01r-repeat.json"
echo "M01R_PASS_NO_ACTIVATION"
# The corpus and thresholds have not changed. Continue once, only on the repaired gate.
M02_CLAIM="$STAGE/var/m02-decision-v1.claim"
mkdir "$M02_CLAIM" || { echo "BLOCK_M02_ALREADY_CLAIMED"; exit 2; }
printf '%s\n' "$RELEASE" "$PWD" > "$M02_CLAIM/identity"
echo "M02_REAL_BENCHMARK_START"
python3 -m tools.oracle_decision_benchmark --release "$RELEASE"
sha256sum var/oracle-decision-v1.jsonl
echo "M02_PASS_NO_ACTIVATION"
