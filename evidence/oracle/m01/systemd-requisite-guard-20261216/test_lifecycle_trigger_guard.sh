#!/usr/bin/env bash
set -euo pipefail
service=$1
timer=$2
test -s "$service" && test -s "$timer"
command -v systemd-analyze >/dev/null
systemd-analyze --version | head -1

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp "$service" "$tmp/jarvis-oracle.service"
cp "$timer" "$tmp/jarvis-oracle.timer"
cat > "$tmp/quant-local-model.service" <<'UNIT'
[Unit]
Description=Synthetic dependency fixture only
[Service]
Type=oneshot
ExecStart=/usr/bin/true
UNIT

has_target() {
    local directives=$1 file=$2
    awk -v directives="$directives" '
        function check(line, value, count, items, i) {
            if (line ~ ("^[[:space:]]*(" directives ")=")) {
                value=line
                sub(/^[[:space:]]*[^=]+=/, "", value)
                count=split(value, items, /[[:space:]]+/)
                for (i=1; i<=count; i++) if (items[i] == "quant-local-model.service") found=1
            }
        }
        {
            if (continued) logical=logical " " $0
            else logical=$0
            if (logical ~ /\\[[:space:]]*$/) {
                sub(/\\[[:space:]]*$/, "", logical)
                continued=1
                next
            }
            continued=0
            check(logical)
            logical=""
        }
        END { if (continued) check(logical); exit(found ? 0 : 1) }
    ' "$file"
}

insert_unit_lines() {
    local source=$1 destination=$2 directive=$3 mode=$4 value=""
    if (( $# >= 5 )); then value=$5; fi
    awk -v directive="$directive" -v mode="$mode" -v value="$value" '
        /^\[Service\]$/ && !inserted {
            if (mode == "single") print directive "=" value
            else if (mode == "repeated") {
                print directive "=telemetry.service"
                print directive "=quant-local-model.service"
            } else if (mode == "continued") {
                print directive "=telemetry.service \\"
                print "    quant-local-model.service"
            }
            inserted=1
        }
        { print }
        END { if (!inserted) exit 2 }
    ' "$source" > "$destination"
}

prior='Requires|Wants|BindsTo|Upholds'
expanded='Requires|Wants|BindsTo|Upholds|OnFailure|OnSuccess'
if has_target "$expanded" "$tmp/jarvis-oracle.service"; then
    echo 'FAIL_CANDIDATE_HAS_EXPLICIT_QUANT_ACTIVATION_REFERENCE'
    exit 1
fi
echo 'CANDIDATE_NO_EXPLICIT_QUANT_ACTIVATION_REFERENCE=PASS'

for directive in OnFailure OnSuccess; do
    for value in 'telemetry.service quant-local-model.service' 'quant-local-model.service telemetry.service'; do
        fixture=$(mktemp "$tmp/trigger-negative.XXXXXX")
        insert_unit_lines "$tmp/jarvis-oracle.service" "$fixture" "$directive" single "$value"
        if has_target "$prior" "$fixture" || ! has_target "$expanded" "$fixture"; then
            echo "FAIL_TRIGGER_LIST_COUNTEREXAMPLE $directive $value"
            exit 1
        fi
        rm -f -- "$fixture"
    done
done
echo 'TRIGGER_LIST_VALUE_COUNTEREXAMPLES=4/4_PRIOR_GUARD_GAP_AND_EXPANDED_GUARD_BLOCKED'

for directive in OnFailure OnSuccess; do
    repeated=$(mktemp "$tmp/repeated.XXXXXX")
    insert_unit_lines "$tmp/jarvis-oracle.service" "$repeated" "$directive" repeated
    if has_target "$prior" "$repeated" || ! has_target "$expanded" "$repeated"; then
        echo "FAIL_REPEATED_TRIGGER_GUARD $directive"
        exit 1
    fi
    rm -f -- "$repeated"
    continued=$(mktemp "$tmp/continued.XXXXXX")
    insert_unit_lines "$tmp/jarvis-oracle.service" "$continued" "$directive" continued
    if has_target "$prior" "$continued" || ! has_target "$expanded" "$continued"; then
        echo "FAIL_CONTINUED_TRIGGER_GUARD $directive"
        exit 1
    fi
    rm -f -- "$continued"
done
echo 'REPEATED_TRIGGER_NEGATIVES=2/2_BLOCKED'
echo 'CONTINUED_TRIGGER_NEGATIVES=2/2_BLOCKED'

for directive in OnFailure OnSuccess; do
    unrelated=$(mktemp "$tmp/unrelated-trigger.XXXXXX")
    insert_unit_lines "$tmp/jarvis-oracle.service" "$unrelated" "$directive" single telemetry.service
    if has_target "$expanded" "$unrelated"; then
        echo "FAIL_UNRELATED_TRIGGER_FALSE_POSITIVE $directive"
        exit 1
    fi
    rm -f -- "$unrelated"
done
echo 'UNRELATED_TRIGGER_CONTROLS=2/2_PASS'

for directive in OnFailure OnSuccess; do
    fixture="$tmp/$directive.service"
    insert_unit_lines "$tmp/jarvis-oracle.service" "$fixture" "$directive" single quant-local-model.service
    systemd-analyze verify --man=no "$fixture" "$tmp/quant-local-model.service"
done
systemd-analyze verify --man=no "$tmp/jarvis-oracle.service" "$tmp/jarvis-oracle.timer" "$tmp/quant-local-model.service"
echo 'SYSTEMD_ANALYZE_VERIFY_CANDIDATE_TIMER_AND_TRIGGER_FIXTURES=PASS'
echo 'NO_SYSTEMCTL_NO_SERVICE_ACTION_NO_RUNTIME=PASS'
