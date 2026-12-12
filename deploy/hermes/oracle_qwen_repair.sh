#!/usr/bin/env bash
# One-shot environmental repair after verified Qwen P0 RED. No new download.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/../.."
ROOT="$PWD"
ACQ=/home/ubuntu/jarvis-reuse.pj6wmLVd
RED=/home/ubuntu/jarvis-qwen-gate.ydTiI2Dx
RELEASE="$1"
[[ "$RELEASE" =~ ^[a-f0-9]{40}$ ]]
test "$(hostname)" = quant-p0-targer
test "$(uname -m)" = aarch64
test "$(id -un)" = ubuntu
sudo -n true
test "$(stat -fc %T /sys/fs/cgroup)" = cgroup2fs
grep -qw memory /sys/fs/cgroup/cgroup.controllers
for mark in PASS_ACQUISITION_RECONCILED PASS_PINNED_RUNTIME PASS_TEMP_MODEL_LOOPBACK TEMP_SERVER_STOPPED QUANT_MODEL_RESTORED QUANT_TIMER_RESTORED QWEN_GATE_EXIT=2; do grep -Fxq "$mark" "$RED/stage.log"; done
printf '%s  %s\n' 480e2aa6c1a9526eba33c16ce56c2747e3308367c98eebf38a4898c23bdf1dd5 "$RED/model.log" b2ed92f2dc6b52d7cbe8ccc2b77220089889f34b17b4a7337d84b6c0f9a74aae "$RED/canary.jsonl" | sha256sum --check
grep -Fq 'std::bad_alloc' "$RED/model.log"
WEIGHT="$ACQ/models/Qwen3.5-4B-Q4_K_M.gguf"
test ! -L "$ACQ" && test ! -L "$ACQ/models" && test ! -L "$WEIGHT"
test "$(stat -c '%s %Y %Z %U %a' "$WEIGHT")" = '3032091584 1797087362 1797087475 ubuntu 600'
grep -Fxq "$WEIGHT: OK" "$RED/stage.log"
echo "REUSE_PREVIOUS_WEIGHT_HASH_SAME_STAT"
test -z "$(ss -H -ltn 'sport = :8081')"
RUN="$(mktemp -d "$HOME/jarvis-qwen-repair.XXXXXXXX")"
echo "QWEN_REPAIR_DIR=$RUN RELEASE=$RELEASE"
exec > >(tee "$RUN/stage.log") 2>&1
ARCHIVE="$RED/runtime.tar.gz"
printf '%s  %s\n' 263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e "$ARCHIVE" | sha256sum --check
mkdir "$RUN/runtime" "$RUN/home"
python3 - "$ARCHIVE" "$RUN/runtime" <<'PY'
import sys,tarfile
with tarfile.open(sys.argv[1],"r:gz") as t:
    assert sum(m.size for m in t.getmembers())<=250*1024*1024
    t.extractall(sys.argv[2],filter="data")
PY
BIN="$RUN/runtime/llama-b11742/llama-server"
LIB="$(dirname "$BIN")"
test -x "$BIN"
UNIT=jarvis-qwen-p0-repair.service
TIMER=quant-research-worker-v2.timer
MODEL=quant-local-model.service
TIMER_TOUCHED=0
MODEL_TOUCHED=0
UNIT_STARTED=0
restore(){
    rc=$?
    trap - EXIT INT TERM HUP
    set +e
    if [[ "$UNIT_STARTED" = 1 ]]; then
        sudo -n systemctl stop "$UNIT"
        if systemctl is-active --quiet "$UNIT"; then echo BLOCK_TEMP_UNIT_ACTIVE; rc=2
        else echo TEMP_UNIT_STOPPED; fi
        sudo -n journalctl -u "$UNIT" --no-pager -o short-iso > "$RUN/model-journal.log"
    fi
    if [[ "$MODEL_TOUCHED" = 1 ]]; then
        if sudo -n systemctl start "$MODEL" && systemctl is-active --quiet "$MODEL"; then echo QUANT_MODEL_RESTORED
        else echo BLOCK_QUANT_MODEL_RESTORE; rc=2; fi
    fi
    if [[ "$TIMER_TOUCHED" = 1 ]]; then
        if sudo -n systemctl start "$TIMER" && systemctl is-active --quiet "$TIMER"; then echo QUANT_TIMER_RESTORED
        else echo BLOCK_QUANT_TIMER_RESTORE; rc=2; fi
    fi
    for p in "$RUN"/model.log "$RUN"/model-journal.log "$RUN"/canary.jsonl; do if test -f "$p"; then sha256sum "$p"; fi; done
    echo "QWEN_REPAIR_EXIT=$rc"
    exit "$rc"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
test "$(systemctl show "$UNIT" -p LoadState --value)" = not-found
systemctl is-active --quiet "$TIMER"
systemctl is-active --quiet "$MODEL"
test "$(systemctl show quant-research-worker.timer -p ActiveState --value)" = inactive
mkdir "$ACQ/qwen-tool-gate-v1r.claim"
printf '%s\n' "$RELEASE" "$RUN" > "$ACQ/qwen-tool-gate-v1r.claim/identity"
TIMER_TOUCHED=1
sudo -n systemctl stop "$TIMER"
for u in "$TIMER" quant-research-worker.timer quant-research-worker.service quant-research-worker-v2.service; do
    test "$(systemctl show "$u" -p ActiveState --value)" = inactive
done
MODEL_TOUCHED=1
sudo -n systemctl stop "$MODEL"
test "$(systemctl show "$MODEL" -p ActiveState --value)" = inactive
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -ge 9437184
UNIT_STARTED=1
sudo -n systemd-run --unit="$UNIT" --property=User=ubuntu --property=Group=ubuntu \
    --property=MemoryMax=8589934592 --property=MemorySwapMax=0 --property=LimitCORE=0 \
    --property=LimitAS=infinity --property=NoNewPrivileges=yes --property=PrivateTmp=yes \
    --property=IPAddressDeny=any --property=IPAddressAllow=localhost --property=RuntimeMaxSec=900 \
    --property=TimeoutStopSec=15 --property=TasksMax=64 \
    --property="WorkingDirectory=$RUN/home" \
    --property="StandardOutput=append:$RUN/model.log" --property="StandardError=append:$RUN/model.log" \
    /usr/bin/env -i HOME="$RUN/home" PATH=/usr/bin:/bin LD_LIBRARY_PATH="$LIB" LC_ALL=C \
    "$BIN" --model "$WEIGHT" --host 127.0.0.1 --port 8081 \
    --alias jarvis-qwen35-4b --ctx-size 65536 --parallel 1 \
    --threads 2 --threads-batch 2 --cache-type-k q8_0 --cache-type-v q8_0 --flash-attn on \
    --jinja --no-ui --no-agent --no-ui-mcp-proxy
CG="$(systemctl show "$UNIT" -p ControlGroup --value)"
[[ "$CG" = /system.slice/jarvis-qwen-p0-repair.service ]]
test "$(cat "/sys/fs/cgroup$CG/memory.max")" = 8589934592
test "$(cat "/sys/fs/cgroup$CG/memory.swap.max")" = 0
PID="$(systemctl show "$UNIT" -p MainPID --value)"
test "$PID" -gt 1
test "$(ps -p "$PID" -o uid= | tr -d ' ')" = "$(id -u)"
echo "PASS_PHYSICAL_MEMORY_CGROUP PID=$PID"
ready=0
for i in $(seq 1 120); do
    if ! systemctl is-active --quiet "$UNIT"; then tail -60 "$RUN/model.log"; echo BLOCK_TEMP_UNIT_EXIT; exit 2; fi
    if curl -q --noproxy '*' --fail --silent --max-time 1 http://127.0.0.1:8081/health >/dev/null; then ready=1; break; fi
    if test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -lt 1048576; then echo BLOCK_MEMORY_START; exit 2; fi
    sleep 1
done
test "$ready" = 1
sudo -n ss -H -ltnp | python3 -c '
import sys,re
pid=sys.argv[1]
a=[line.split()[3] for line in sys.stdin if re.search(r"pid="+re.escape(pid)+r"(?:,|\))",line)]
assert a==["127.0.0.1:8081"],a
print("PASS_TEMP_MODEL_LOOPBACK")
' "$PID"
timeout --signal=TERM --kill-after=10s 720 python3 "$ROOT/tools/qwen_tool_gate.py" --output "$RUN/canary.jsonl"
echo PASS_QWEN_TOOL_GATE_NO_ACTIVATION
