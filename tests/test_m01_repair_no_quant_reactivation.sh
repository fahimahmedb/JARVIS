#!/usr/bin/env bash
# Synthetic-only regression for the M01 repair gate's Quant no-reactivation rule.
set -Eeuo pipefail

SCRIPT_PATH=${1:-deploy/oracle_m01_repair.sh}
test -f "$SCRIPT_PATH"
bash -n "$SCRIPT_PATH"

if grep -Eq 'systemctl[[:space:]]+(start|stop|restart|enable|disable|mask|unmask)([[:space:]]|$)' "$SCRIPT_PATH"; then
    echo "FAIL_MUTATING_SYSTEMCTL_IN_REPAIR_SCRIPT" >&2
    exit 1
fi
if grep -Eq 'restore_timer|WAS_ACTIVE' "$SCRIPT_PATH"; then
    echo "FAIL_LEGACY_TIMER_RESTORE_PATH" >&2
    exit 1
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin"

sed -n '/^# M01R_QUANT_NO_REACTIVATION_BEGIN$/,/^# M01R_QUANT_NO_REACTIVATION_END$/p' "$SCRIPT_PATH" | sed '1d;$d' > "$work/helper.sh"
grep -q '^assert_quant_units_inactive()' "$work/helper.sh"
TIMER=quant-research-worker-v2.timer
source "$work/helper.sh"

cat > "$work/bin/systemctl" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >> "$CALLS"
[ "${1:-}" = show ] || { printf 'UNEXPECTED_MUTATION:%s\n' "$*" >&2; exit 97; }
unit=${2:-}
[ "${FAIL_UNIT:-}" != "$unit" ] || exit 1
case "$unit" in
  quant-research-worker-v2.timer) state=${STATE_TIMER:-inactive} ;;
  quant-research-worker.timer) state=${STATE_TIMER_V1:-inactive} ;;
  quant-research-worker.service) state=${STATE_WORKER_V1:-inactive} ;;
  quant-research-worker-v2.service) state=${STATE_WORKER_V2:-inactive} ;;
  *) exit 1 ;;
esac
printf '%s\n' "$state"
SH
chmod +x "$work/bin/systemctl"
export PATH="$work/bin:$PATH"
export CALLS="$work/calls.log"
: > "$CALLS"

# Nominal: all four units inactive; only read-only status calls occur.
assert_quant_units_inactive
test "$(wc -l < "$CALLS")" -eq 4
if grep -Ev '^show ' "$CALLS" >/dev/null; then
    echo "FAIL_NON_READ_ONLY_COMMAND" >&2
    exit 1
fi
echo "PASS_ALL_INACTIVE_READ_ONLY"

# Counterexample: an active Quant timer blocks without stopping or restoring it.
: > "$CALLS"
if STATE_TIMER=active assert_quant_units_inactive 2> "$work/active.err"; then
    echo "FAIL_ACTIVE_TIMER_ACCEPTED" >&2
    exit 1
else
    rc=$?
fi
test "$rc" -eq 2
grep -q 'BLOCK_QUANT_UNIT_NOT_INACTIVE:quant-research-worker-v2.timer:active' "$work/active.err"
test "$(wc -l < "$CALLS")" -eq 1
if grep -Ev '^show ' "$CALLS" >/dev/null; then
    echo "FAIL_ACTIVE_TIMER_MUTATION" >&2
    exit 1
fi
echo "PASS_ACTIVE_TIMER_BLOCKED_WITHOUT_MUTATION"

# A failed worker service is not silently treated as inactive.
: > "$CALLS"
if STATE_WORKER_V2=failed assert_quant_units_inactive 2> "$work/failed.err"; then
    echo "FAIL_FAILED_SERVICE_ACCEPTED" >&2
    exit 1
else
    rc=$?
fi
test "$rc" -eq 2
grep -q 'BLOCK_QUANT_UNIT_NOT_INACTIVE:quant-research-worker-v2.service:failed' "$work/failed.err"
echo "PASS_FAILED_SERVICE_BLOCKED"

# A failed state read is UNKNOWN and fails closed.
: > "$CALLS"
if FAIL_UNIT=quant-research-worker-v2.timer assert_quant_units_inactive 2> "$work/unknown.err"; then
    echo "FAIL_UNKNOWN_STATE_ACCEPTED" >&2
    exit 1
else
    rc=$?
fi
test "$rc" -eq 2
grep -q 'BLOCK_QUANT_UNIT_STATE_UNKNOWN:quant-research-worker-v2.timer' "$work/unknown.err"
echo "PASS_UNKNOWN_STATE_BLOCKED"

if grep -Ev '^show ' "$CALLS" >/dev/null; then
    echo "FAIL_NON_READ_ONLY_COMMAND" >&2
    exit 1
fi
echo "PASS_NO_START_STOP_ENABLE_DISABLE"
