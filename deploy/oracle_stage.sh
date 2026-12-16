#!/usr/bin/env bash
# OWNER-run staging gate. No install, no persistent service changes, no secrets.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/.."
# M01_STAGE_LOG_PARENT_GUARD_BEGIN
prepare_stage_var_dir() {
    local parent_owner parent_mode parent_bits base_owner base_mode base_bits
    local log_owner log_mode log_bits

    # Refuse an untrusted staging-directory parent before creating or opening logs.
    if [[ ! -d . || -L . ]]; then
        printf 'BLOCK_STAGE_VAR_PARENT_TYPE\\n' >&2
        return 2
    fi
    if ! read -r parent_owner parent_mode < <(stat -c '%u %a' -- .); then
        printf 'BLOCK_STAGE_VAR_PARENT_STAT\\n' >&2
        return 2
    fi
    if [[ "$parent_owner" != 0 && "$parent_owner" != "$EUID" ]]; then
        printf 'BLOCK_STAGE_VAR_PARENT_OWNER\\n' >&2
        return 2
    fi
    parent_bits=$((8#$parent_mode))
    if (( (parent_bits & 0022) != 0 && (parent_bits & 01000) == 0 )); then
        printf 'BLOCK_STAGE_VAR_PARENT_UNTRUSTED\\n' >&2
        return 2
    fi

    if [[ -L var || ( -e var && ! -d var ) ]]; then
        printf 'BLOCK_STAGE_VAR_BASE_UNSAFE\\n' >&2
        return 2
    fi
    if [[ ! -e var ]]; then
        mkdir -m 700 -- var || {
            printf 'BLOCK_STAGE_VAR_BASE_CREATE\\n' >&2
            return 2
        }
    fi
    if [[ -L var || ! -d var ]]; then
        printf 'BLOCK_STAGE_VAR_BASE_CHANGED\\n' >&2
        return 2
    fi
    if ! read -r base_owner base_mode < <(stat -c '%u %a' -- var); then
        printf 'BLOCK_STAGE_VAR_BASE_STAT\\n' >&2
        return 2
    fi
    if [[ "$base_owner" != "$EUID" ]]; then
        printf 'BLOCK_STAGE_VAR_BASE_OWNER\\n' >&2
        return 2
    fi
    base_bits=$((8#$base_mode))
    if (( (base_bits & 07777) != 0700 )); then
        printf 'BLOCK_STAGE_VAR_BASE_MODE\\n' >&2
        return 2
    fi

    # tee truncates this fixed path; never follow an existing symlink or
    # reuse a log whose owner/mode is not the expected private file.
    if [[ -L var/oracle-stage.log || ( -e var/oracle-stage.log && ! -f var/oracle-stage.log ) ]]; then
        printf 'BLOCK_STAGE_LOG_PATH_UNSAFE\\n' >&2
        return 2
    fi
    if [[ -e var/oracle-stage.log ]]; then
        if ! read -r log_owner log_mode < <(stat -c '%u %a' -- var/oracle-stage.log); then
            printf 'BLOCK_STAGE_LOG_STAT\\n' >&2
            return 2
        fi
        if [[ "$log_owner" != "$EUID" ]]; then
            printf 'BLOCK_STAGE_LOG_OWNER\\n' >&2
            return 2
        fi
        log_bits=$((8#$log_mode))
        if (( (log_bits & 07777) != 0600 )); then
            printf 'BLOCK_STAGE_LOG_MODE\\n' >&2
            return 2
        fi
    fi
}
# M01_STAGE_LOG_PARENT_GUARD_END
prepare_stage_var_dir || exit 2
exec > >(tee var/oracle-stage.log) 2>&1
echo "=== JARVIS ORACLE M01 ==="
printf "STAGE_DIR=%s\n" "$PWD"
date -u +%FT%TZ
printf 'RELEASE=%s\n' "${1:-missing}"
[[ ${1:-} =~ ^[a-f0-9]{40}$ ]]
test "$(hostname)" = quant-p0-targer
test "$(uname -m)" = aarch64
test "$(nproc)" -ge 2
sudo -n true
free -h
df -h /
python3 --version
systemctl is-active --quiet quant-local-model.service
MODEL_PID="$(systemctl show quant-local-model.service -p MainPID --value)"
[[ "$MODEL_PID" =~ ^[1-9][0-9]*$ ]]
PORT="$(sudo -n ss -H -ltnp | python3 -c '
import sys,re
pid=sys.argv[1]
ports=set()
for line in sys.stdin:
    if not re.search(r"pid="+re.escape(pid)+r"(?:,|\))",line):continue
    address=line.split()[3]
    if not address.startswith("127.0.0.1:"):
        raise SystemExit("BLOCK_MODEL_NON_LOOPBACK_LISTENER")
    ports.add(int(address.rsplit(":",1)[1]))
if len(ports)!=1:raise SystemExit("BLOCK_MODEL_PORT_NOT_UNIQUE")
print(ports.pop())
' "$MODEL_PID")"
echo "MODEL_PID=$MODEL_PID LOOPBACK_PORT=$PORT"
python3 - "$PORT" <<'PY'
import http.client,json,sys
c=http.client.HTTPConnection("127.0.0.1",int(sys.argv[1]),timeout=10)
try:
    c.request("GET","/v1/models")
    r=c.getresponse()
    assert r.status==200
    data=json.loads(r.read(65537))
    ids=[m.get("id") for m in data["data"]]
    assert "gpt-oss-10.2b-q4-k-m" in ids,ids
    print("MODEL_HTTP_PASS",ids)
finally:c.close()
PY
WEIGHT=/opt/quant-research-local-model/models/456fa90a60ea5249f26c0c2e5c69aab5a91d4676/gpt-oss-10b-q4_k_m.gguf
test "$(sudo -n stat -c %s "$WEIGHT")" = 7723072288
printf '%s  %s\n' f3a19b894d725229f57a80d28014ee6ad3543bcfcd5dd4496f7b3599e169d240 "$WEIGHT" | sudo -n sha256sum --check
echo "MODEL_IDENTITY_PASS"
# M01_QUANT_NO_REACTIVATION_BEGIN
# OWNER forbids Quant reactivation without a new decision. Never stop or restore it here.
assert_quant_units_inactive() {
    local unit state
    for unit in \
        quant-research-worker-v2.timer \
        quant-research-worker.timer \
        quant-research-worker.service \
        quant-research-worker-v2.service
    do
        if ! state="$(systemctl show "$unit" -p ActiveState --value)"; then
            printf 'BLOCK_QUANT_UNIT_STATE_UNKNOWN:%s\n' "$unit" >&2
            return 2
        fi
        if [[ "$state" != "inactive" ]]; then
            printf 'BLOCK_QUANT_UNIT_NOT_INACTIVE:%s:%s\n' "$unit" "$state" >&2
            return 2
        fi
    done
}
# M01_QUANT_NO_REACTIVATION_END
assert_quant_units_inactive
echo "QUANT_WORKERS_QUIESCENT"
python3 -m unittest discover -s tests -v > var/oracle-tests.log 2>&1 || { tail -60 var/oracle-tests.log; exit 1; }
tail -5 var/oracle-tests.log
python3 tools/check_governance.py
DEMO="$(python3 tools/create_demo_workspace.py)"
echo "WORKSPACE=$DEMO"
python3 -m jarvis.pilot --workspace "$DEMO" init
python3 -m jarvis.pilot --workspace "$DEMO" run --max-wakes 4 --interval 0.1 --local-model gpt-oss-10.2b-q4-k-m --model-port "$PORT" | tee var/oracle-model-run.json
python3 -m jarvis.pilot --workspace "$DEMO" status > var/oracle-model-status.json
python3 - <<'PY'
import json
from pathlib import Path
r=json.loads(Path("var/oracle-model-run.json").read_text())
s=json.loads(Path("var/oracle-model-status.json").read_text())
assert r["verified"]==4 and len(s["tasks"])==len(s["receipts"])==len(s["origins"])==4, (r, len(s["receipts"]))
assert all(t["status"]=="DONE_VERIFIED" for t in s["tasks"])
assert all(o and o["kind"]=="git-synthetic" for o in s["origins"].values())
print("PASS_REAL_MODEL_SYNTHETIC_PIPELINE", "receipts",len(s["receipts"]))
PY
python3 -m jarvis.pilot --workspace "$DEMO" run --max-wakes 1 --interval 0.1 --local-model gpt-oss-10.2b-q4-k-m --model-port "$PORT" | tee var/oracle-repeat.json
python3 - <<'PY'
import json
from pathlib import Path
r=json.loads(Path("var/oracle-repeat.json").read_text())
assert r["verified"]==0 and r["last_result"]=="IDLE_NO_ADMISSIBLE_WORK",r
print("PASS_NO_DUPLICATE")
PY
sha256sum var/oracle-tests.log var/oracle-model-run.json var/oracle-model-status.json var/oracle-repeat.json
echo "M01_PASS_NO_H24_ACTIVATION"
