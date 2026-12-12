#!/usr/bin/env bash
# OWNER-run real model qualification. No download, no permanent service changes.
set -Eeuo pipefail
umask 077
cd "$(dirname "$0")/../.."
ROOT="$PWD"
ACQ="$1"
RELEASE="$2"
test "$(hostname)" = quant-p0-targer
test "$(uname -m)" = aarch64
test "$(id -u)" -ne 0
[[ "$RELEASE" =~ ^[a-f0-9]{40}$ ]]
[[ "$ACQ" =~ ^/home/ubuntu/jarvis-reuse\.[A-Za-z0-9]+$ ]]
test ! -L "$ACQ"
for tool in git python3 sha256sum timeout sudo curl ss; do command -v "$tool" >/dev/null; done
sudo -n true
RUN="$(mktemp -d "$HOME/jarvis-qwen-gate.XXXXXXXX")"
echo "QWEN_GATE_DIR=$RUN RELEASE=$RELEASE"
exec > >(tee "$RUN/stage.log") 2>&1
Q_TIMER=quant-research-worker-v2.timer
Q_MODEL=quant-local-model.service
TIMER_TOUCHED=0
MODEL_TOUCHED=0
PID=
restore() {
    rc=$?
    trap - EXIT INT TERM HUP
    set +e
    if [[ -n "$PID" ]]; then
        if kill -0 "$PID" 2>/dev/null; then
            kill -TERM "$PID" 2>/dev/null
            for i in $(seq 1 15); do kill -0 "$PID" 2>/dev/null || break; sleep 1; done
            if kill -0 "$PID" 2>/dev/null; then kill -KILL "$PID" 2>/dev/null; fi
        fi
        wait "$PID" 2>/dev/null
        if kill -0 "$PID" 2>/dev/null; then echo BLOCK_TEMP_SERVER_STILL_RUNNING; rc=2
        else echo TEMP_SERVER_STOPPED; fi
    fi
    if [[ "$MODEL_TOUCHED" = 1 ]]; then
        if sudo -n systemctl start "$Q_MODEL" && systemctl is-active --quiet "$Q_MODEL"; then
            echo QUANT_MODEL_RESTORED
        else echo BLOCK_QUANT_MODEL_RESTORE; rc=2; fi
    fi
    if [[ "$TIMER_TOUCHED" = 1 ]]; then
        if sudo -n systemctl start "$Q_TIMER" && systemctl is-active --quiet "$Q_TIMER"; then
            echo QUANT_TIMER_RESTORED
        else echo BLOCK_QUANT_TIMER_RESTORE; rc=2; fi
    fi
    for p in "$RUN"/model.log "$RUN"/canary.jsonl; do
        if test -f "$p"; then sha256sum "$p"; fi
    done
    echo "QWEN_GATE_EXIT=$rc"
    exit "$rc"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
test -f "$ACQ/acquire.log" && test ! -L "$ACQ/acquire.log"
for marker in 'PASS_HERMES_SOURCE_IDENTITY 750c82d8c6ea29fe0d431cd71d4baef86692eb64' PASS_UV_ARM64_ARCHIVE_IDENTITY PASS_QWEN_WEIGHT_IDENTITY PASS_ACQUISITION_NO_INSTALL_NO_ACTIVATION ACQUISITION_EXIT=0; do
    if ! grep -Fxq "$marker" "$ACQ/acquire.log"; then
        echo "BLOCK_ACQUISITION_RECEIPT:$marker"
        tail -40 "$ACQ/acquire.log"
        exit 2
    fi
done
HERMES="$ACQ/hermes-source"
test ! -L "$HERMES"
test "$(git -C "$HERMES" rev-parse HEAD)" = 750c82d8c6ea29fe0d431cd71d4baef86692eb64
for item in 'LICENSE 6dd14de3f2831fa3022aaa0ac8012d103cf18fd4' 'pyproject.toml 8eeec941399dffb987df30cbb8ada7cd7b6cdabf' 'uv.lock 274f123cf618acc6ca87aaa55376dfb6f7abda34'; do
    read -r path expected <<< "$item"
    test "$(git -C "$HERMES" hash-object "$path")" = "$expected"
done
test -z "$(git -C "$HERMES" status --porcelain --untracked-files=no)"
UV="$ACQ/uv-arm64.tar.gz"
test ! -L "$UV"
test "$(stat -c %s "$UV")" = 16705348
printf '%s  %s\n' 9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767 "$UV" | sha256sum --check
WEIGHT="$ACQ/models/Qwen3.5-4B-Q4_K_M.gguf"
test ! -L "$ACQ/models" && test ! -L "$WEIGHT"
test "$(stat -c %s "$WEIGHT")" = 3032091584
printf '%s  %s\n' 217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14 "$WEIGHT" | sha256sum --check
echo PASS_ACQUISITION_RECONCILED
ARCHIVE=/opt/quant-research-local-model/assets/263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e.tar.gz
if ! sudo -n test -f "$ARCHIVE"; then echo BLOCK_HISTORICAL_RUNTIME_ARCHIVE_MISSING; exit 2; fi
test "$(sudo -n stat -c %s "$ARCHIVE")" = 14054733
sudo -n cat "$ARCHIVE" > "$RUN/runtime.tar.gz"
printf '%s  %s\n' 263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e "$RUN/runtime.tar.gz" | sha256sum --check
mkdir "$RUN/runtime" "$RUN/home"
python3 - "$RUN" <<'PY'
import sys,tarfile
from pathlib import Path
run=Path(sys.argv[1])
with tarfile.open(run/"runtime.tar.gz","r:gz") as t:
    assert sum(m.size for m in t.getmembers())<=250*1024*1024,"RUNTIME_EXPANSION_LIMIT"
    t.extractall(run/"runtime",filter="data")
PY
BIN="$(python3 - "$RUN" <<'PY'
import sys
from pathlib import Path
p=Path(sys.argv[1])/"runtime"
bins=[x for x in p.rglob("llama-server") if x.is_file() and not x.is_symlink()]
assert len(bins)==1
print(bins[0])
PY
)"
test -x "$BIN"
LIB="$(dirname "$BIN")"
env -i HOME="$RUN/home" PATH=/usr/bin:/bin LD_LIBRARY_PATH="$LIB" LC_ALL=C timeout 30 "$BIN" --version
env -i HOME="$RUN/home" PATH=/usr/bin:/bin LD_LIBRARY_PATH="$LIB" LC_ALL=C timeout 30 "$BIN" --help > "$RUN/runtime-help.txt" 2>&1
for flag in --jinja --ctx-size --parallel --cache-type-k --cache-type-v --flash-attn --no-ui --no-agent --no-ui-mcp-proxy; do
    grep -Fq -- "$flag" "$RUN/runtime-help.txt"
done
echo PASS_PINNED_RUNTIME
test -z "$(ss -H -ltn 'sport = :8081')"
# A claim is created only after all read-only prerequisites pass.
mkdir "$ACQ/qwen-tool-gate-v1.claim" || { echo BLOCK_QWEN_GATE_ALREADY_CLAIMED; exit 2; }
printf '%s\n' "$RELEASE" "$RUN" > "$ACQ/qwen-tool-gate-v1.claim/identity"
systemctl is-active --quiet "$Q_TIMER"
systemctl is-active --quiet "$Q_MODEL"
test "$(systemctl show quant-research-worker.timer -p ActiveState --value)" = inactive
TIMER_TOUCHED=1
sudo -n systemctl stop "$Q_TIMER"
for unit in "$Q_TIMER" quant-research-worker.timer quant-research-worker.service quant-research-worker-v2.service; do
    state="$(systemctl show "$unit" -p ActiveState --value)"
    echo "$unit $state"
    test "$state" = inactive
done
MODEL_TOUCHED=1
sudo -n systemctl stop "$Q_MODEL"
test "$(systemctl show "$Q_MODEL" -p ActiveState --value)" = inactive
test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -ge 9437184
echo QUANT_QUIESCENT_MEMORY_GATE_PASS
(
    ulimit -v 8388608
    exec env -i HOME="$RUN/home" PATH=/usr/bin:/bin LD_LIBRARY_PATH="$LIB" LC_ALL=C \
        "$BIN" --model "$WEIGHT" --host 127.0.0.1 --port 8081 \
        --alias jarvis-qwen35-4b --ctx-size 65536 --parallel 1 \
        --threads 2 --threads-batch 2 --cache-type-k q8_0 --cache-type-v q8_0 --flash-attn on \
        --jinja --no-ui --no-agent --no-ui-mcp-proxy
) > "$RUN/model.log" 2>&1 &
PID=$!
echo "TEMP_MODEL_PID=$PID"
ready=0
for i in $(seq 1 120); do
    if ! kill -0 "$PID" 2>/dev/null; then tail -60 "$RUN/model.log"; echo BLOCK_MODEL_START_EXIT; exit 2; fi
    if curl -q --noproxy '*' --fail --silent --max-time 1 http://127.0.0.1:8081/health >/dev/null; then ready=1; break; fi
    if test "$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" -lt 1048576; then echo BLOCK_MEMORY_START; exit 2; fi
    sleep 1
done
test "$ready" = 1
sudo -n ss -H -ltnp | python3 -c '
import sys,re
pid=sys.argv[1]
addresses=[line.split()[3] for line in sys.stdin if re.search(r"pid="+re.escape(pid)+r"(?:,|\))",line)]
assert addresses==["127.0.0.1:8081"],addresses
print("PASS_TEMP_MODEL_LOOPBACK")
' "$PID"
echo "QWEN_TOOL_CANARY_START"
timeout --signal=TERM --kill-after=10s 720 python3 "$ROOT/tools/qwen_tool_gate.py" --output "$RUN/canary.jsonl"
echo PASS_QWEN_TOOL_GATE_NO_ACTIVATION
