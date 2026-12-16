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

has_prior_guard_reference() {
    local f=$1
    awk '
        function check(line, value, count, dependencies, i) {
            if (line ~ /^[[:space:]]*(Requires|Wants|BindsTo|Upholds)=/) {
                value=line
                sub(/^[[:space:]]*[^=]+=/, "", value)
                count=split(value, dependencies, /[[:space:]]+/)
                for (i=1; i<=count; i++) if (dependencies[i] == "quant-local-model.service") found=1
            }
        }
        {
            if (continued) logical = logical " " $0
            else logical = $0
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
    ' "$f"
}

has_expanded_guard_reference() {
    local f=$1
    awk '
        function check(line, value, count, dependencies, i) {
            if (line ~ /^[[:space:]]*(Requires|Wants|BindsTo|Upholds|OnFailure|OnSuccess)=/) {
                value=line
                sub(/^[[:space:]]*[^=]+=/, "", value)
                count=split(value, dependencies, /[[:space:]]+/)
                for (i=1; i<=count; i++) if (dependencies[i] == "quant-local-model.service") found=1
            }
        }
        {
            if (continued) logical = logical " " $0
            else logical = $0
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
    ' "$f"
}

insert_unit_lines() {
    local source=$1 destination=$2 directive=$3 mode=$4 value=${5:-}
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

if has_expanded_guard_reference "$tmp/jarvis-oracle.service"; then
    echo 'FAIL_CANDIDATE_HAS_EXPLICIT_QUANT_ACTIVATION_REFERENCE'
    exit 1
fi
echo 'CAANDIDATE_NO_EXPLICIT_QUANT_ACTIVATION_REFERENCE=PASS'

assert_trigger_gap_and_blocked() {
    local directive=$1 value=$2 fixture
    fixture=$(mktemp "$tmp/trigger-negative.XXXXXX)")
    insert_unit_lines "$tmp/jarvis-oracle.service" "$fixture" "$directive" single "$value"
    if has_prior_guard_reference "$fixture"; then
        echo "FAIL_PRIOR_GUARD_UNEXPECTEDLY_DETECTED $directive $value"
        rm -f -- "$fixture"
        return 1
    fi
    if ! has_expanded_guard_reference "$fixture"; then
        echo "FAIL_EXPANDED_GUARD_MISSED $directive $value"
        rm -f -- "$fixture"
        return 1
    fi
    rm -f -- "$fixture"
}
for directive in OnFailure OnSuccess; do
    assert_trigger_gap_and_blocked "$directive" 'telemetry.service quant-local-model.service'
    assert_trigger_gap_and_blocked "$directive" 'quant-local-model.service telemetry.service'
done
echo 'TRIGGER_LIST_VALUE_COUNTEREXAMPLES=4/4_PRIOR_GUARD_GAP_AND_EXPANDED_GUARD_BLOCKED'

for directive in OnFailure OnSuccess; do
    repeated=$(mktemp "$tmp/repeated.XXXXXX)")
    insert_unit_lines "$tmp/jarvis-oracle.service" "$repeated" "$directive" repeated
    if has_prior_guard_reference "$repeated" || ! has_expanded_guard_reference "$repeated"; then
        echo "FAIL_REPEATED_TRIGGER_GUARD $directive"
        exit 1
    fi
    rm -f -- "$repeated"
    continued=$(mktemp "$tmp/continued.XXXXXX")
    insert_unit_lines "$tmp/jarvis-oracle.service" "$continued" "$directive" continued
    if has_prior_guard_reference "$continued" || ! has_expanded_guard_reference "$continued"; then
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
    if has_expanded_guard_reference "$unrelated"; then
        echo "FAIL_UNRELATED_TRIGGER_FALSE_POSITIVE $directive"
        exit 1
    fi
    rm -f -- "$unrelated"
done
echo 'UNRELATED_TRIGGER_CONTROLS=2/2_PASS'

for directive in OnFailure OnSuccess; do
    fixture="$tmp/${directive}.service"
    insert_unit_lines "$tmp/jarvis-oracle.service" "$fixture" "$directive" single quant-local-model.service
    systemd-analyze verify --man=no "$fixture" "$tmp/quant-local-model.service"
done
systemd-analyze verify --man=no "$tmp/jarvis-oracle.service" "$tmp/jarvis-oracle.timer" "$tmp/quant-local-model.service"
echo 'SYSTEMD_ANALYZE_VERIFY_CANDIDATE_TIMER_AND_TRIGGER_FIXTURES=PASS'
echo 'NO_SYSTEMCTL_NO_SERVICE_ACTION_NO_RUNTIME=PASS'
