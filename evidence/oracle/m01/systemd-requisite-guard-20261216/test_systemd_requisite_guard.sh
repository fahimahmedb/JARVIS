#!/usr/bin/env bash
set -euo pipefail

service=$1
timer=$2
test -n "$service" && test -n "$timer"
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

has_pull_in_dependency() {
    local f=$1
    awk '
        function check(line, value, count, dependencies, i) {
            if (line ~ /^[[:space:]]*(Requires|Wants|BindsTo|Upholds)=/) {
                value=line
                sub(/^[[:space:]]*[^=]+=/, "", value)
                count=split(value, dependencies, /[[:space:]]+/)
                for (i=1; i<=count; i++) {
                    if (dependencies[i] == "quant-local-model.service") found=1
                }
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
        END {
            if (continued) check(logical)
            exit(found ? 0 : 1)
        }
    ' "$f"
}

policy_check() {
    local f=$1
    grep -Fqx 'After=quant-local-model.service' "$f" || return 1
    grep -Fqx 'Requisite=quant-local-model.service' "$f" || return 1
    if has_pull_in_dependency "$f"; then
        return 1
    fi
    for directive in 'Type=oneshot' 'User=jarvis' 'Group=jarvis' 'UMask=0077' 'NoNewPrivileges=yes' 'ProtectSystem=strict' 'ProtectHome=yes' 'PrivateTmp=yes' 'PrivateDevices=yes' 'ProtectKernelTunables=yes' 'ProtectKernelModules=yes' 'ProtectControlGroups=yes' 'RestrictSUIDSGID=yes' 'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6' 'IPAddressDeny=any' 'IPAddressAllow=localhost' 'CapabilityBoundingSet=' 'AmbientCapabilities=' 'TasksMax=32' 'MemoryMax=512M' 'CPUQuota=50%'; do
        grep -Fqx "$directive" "$f" || return 1
    done
}

policy_check "$tmp/jarvis-oracle.service"
printf 'CANDIDATE_POLICY=PASS\n'

# Negative control: restore the old pull-in dependency; policy must reject it.
sed 's/^Requisite=quant-local-model\.service$/Requires=quant-local-model.service/' "$tmp/jarvis-oracle.service" > "$tmp/baseline.service"
if policy_check "$tmp/baseline.service"; then
    echo 'FAIL: baseline pull-in dependency accepted'
    exit 1
fi
printf 'BASELINE_NEGATIVE_CONTROL=BLOCKED\n'

# List-valued pull-in directives must be rejected even when the target is not the first token.
assert_list_dependency_blocked() {
    local directive=$1 dependencies=$2 fixture
    fixture=$(mktemp "$tmp/list-negative.XXXXXX")
    cp "$tmp/jarvis-oracle.service" "$fixture"
    printf '%s=%s\n' "$directive" "$dependencies" >> "$fixture"
    if policy_check "$fixture"; then
        echo "FAIL_LIST_PULL_IN_ACCEPTED $directive $dependencies" >&2
        rm -f -- "$fixture"
        return 1
    fi
    rm -f -- "$fixture"
}
for directive in Requires Wants BindsTo Upholds; do
    assert_list_dependency_blocked "$directive" 'telemetry.service quant-local-model.service'
    assert_list_dependency_blocked "$directive" 'quant-local-model.service telemetry.service'
done
printf 'LIST_VALUE_NEGATIVES=8/8_BLOCKED\n'

# Repeated list-valued directives must also be scanned, not just the first occurrence.
repeated="$tmp/repeated-requires.service"
cp "$tmp/jarvis-oracle.service" "$repeated"
printf 'Requires=telemetry.service\nRequires=quant-local-model.service\n' >> "$repeated"
if policy_check "$repeated"; then
    echo 'FAIL_REPEATED_PULL_IN_ACCEPTED' >&2
    exit 1
fi
printf 'REPEATED_DIRECTIVE_NEGATIVE=BLOCKED\n'

# systemd joins backslash-continued lines; a target on a continuation line must be rejected.
assert_continued_dependency_blocked() {
    local mode=$1 fixture
    fixture=$(mktemp "$tmp/continued-negative.XXXXXX")
    cp "$tmp/jarvis-oracle.service" "$fixture"
    if [[ "$mode" == spaced ]]; then
        cat >> "$fixture" <<'UNIT'
Requires=telemetry.service \
    quant-local-model.service
UNIT
    elif [[ "$mode" == unspaced ]]; then
        cat >> "$fixture" <<'UNIT'
Requires=telemetry.service\
quant-local-model.service
UNIT
    else
        echo "FAIL_UNKNOWN_CONTINUATION_MODE=$mode" >&2
        return 1
    fi
    if policy_check "$fixture"; then
        echo "FAIL_CONTINUED_PULL_IN_ACCEPTED $mode" >&2
        rm -f -- "$fixture"
        return 1
    fi
    rm -f -- "$fixture"
}
assert_continued_dependency_blocked spaced
assert_continued_dependency_blocked unspaced
printf 'LINE_CONTINUATION_NEGATIVES=2/2_BLOCKED\n'


# Unrelated pull-in dependencies remain allowed by this target-specific guard.
unrelated="$tmp/unrelated-requires.service"
cp "$tmp/jarvis-oracle.service" "$unrelated"
printf 'Requires=telemetry.service\n' >> "$unrelated"
policy_check "$unrelated"
printf 'UNRELATED_DEPENDENCY_CONTROL=PASS\n'


# Parse only; these commands do not start, stop, enable, or contact any service.
systemd-analyze verify --man=no "$tmp/jarvis-oracle.service" "$tmp/jarvis-oracle.timer" "$tmp/quant-local-model.service"
systemd-analyze verify --man=no "$tmp/baseline.service" "$tmp/quant-local-model.service"
printf 'SYSTEMD_ANALYZE_VERIFY_CANDIDATE_AND_BASELINE=PASS\n'
printf 'SERVICE_HARDENING_DIRECTIVES_PRESERVED=PASS\n'
printf 'NO_SYSTEMCTL_OR_RUNTIME_ACTION=PASS\n'
