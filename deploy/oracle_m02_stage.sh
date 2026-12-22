#!/usr/bin/env bash
# Continue only from the actual M01 receipt. No new installation.
set -Eeuo pipefail
echo "BLOCK_LEGACY_QUANT_GPTOSS_STAGE_RUNNER: retired Quant/gpt-oss staging script; do not execute." >&2
exit 2
umask 077
cd "$(dirname "$0")/.."
STAGE="$1"
RELEASE="$2"
test "$(hostname)" = quant-p0-targer
test "$(uname -m)" = aarch64
[[ "$RELEASE" =~ ^[a-f0-9]{40}$ ]]
if ! M01="$(python3 -m tools.verify_oracle_m01 "$STAGE")"; then
    printf '%s\n' "$M01"
    if [[ "$STAGE" =~ ^/home/ubuntu/jarvis-stage\.[A-Za-z0-9]+$ ]]; then
        tail -n 65 "$STAGE/var/oracle-stage.log" || true
    fi
    exit 2
fi
printf '%s\n' "$M01"
MODEL_PID="$(python3 -c 'import json,sys; print(json.loads(sys.argv[1])["model_pid"])' "$M01")"
test "$MODEL_PID" = "$(systemctl show quant-local-model.service -p MainPID --value)"
systemctl is-active --quiet quant-local-model.service
python3 -m tools.oracle_decision_benchmark --check-corpus
# M02_QUANT_NO_REACTIVATION_BEGIN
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
# M02_QUANT_NO_REACTIVATION_END
trap 'exit 130' INT
trap 'exit 143' TERM HUP
assert_quant_units_inactive
# One claim for this corpus, attached to the original M01 stage; no double benchmark.
CLAIM="$STAGE/var/m02-decision-v1.claim"
mkdir "$CLAIM" || { echo "BLOCK_M02_ALREADY_CLAIMED"; exit 2; }
printf '%s\n' "$RELEASE" "$PWD" > "$CLAIM/identity"
echo "M02_RELEASE=$RELEASE M02_STAGE=$PWD"
python3 -m tools.oracle_decision_benchmark --release "$RELEASE"
sha256sum var/oracle-decision-v1.jsonl
echo "M02_PASS_NO_ACTIVATION"
