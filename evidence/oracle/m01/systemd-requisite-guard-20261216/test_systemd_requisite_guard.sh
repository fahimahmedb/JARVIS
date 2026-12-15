#!/usr/bin/env bash
set -euo pipefail

service=${1:?usage: test_systemd_requisite_guard.sh SERVICE TIMER}
timer=${2:?usage: test_systemd_requisite_guard.sh SERVICE TIMER}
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

policy_check() {
    local f=$1
    grep -Fqx 'After=quant-local-model.service' "$f" || return 1
    grep -Fqx 'Requisite=quant-local-model.service' "$f" || return 1
    if grep -Eq '^(Requires|Wants|BindsTo|Upholds)=quant-local-model\\.service$' "$f"; then
        return 1
    fi
    for directive in \\
        'Type=oneshot' \\
        'User=jarvis' \\
        'Group=jarvis' \\
        'UMask=0077' \\
        'NoNewPrivileges=yes' \\
        'ProtectSystem=strict' \\
        'ProtectHome=yes' \\
        'PrivateTmp=yes' \\
        'PrivateDevices=yes' \\
        'ProtectKernelTunables=yes' \\
        'ProtectKernelModules=yes' \\
        'ProtectControlGroups=yes' \\
        'RestrictSUIDSGID=yes' \\
        'RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6' \\
        'IPAddressDeny=any' \\
        'IPAddressAllow=localhost' \\
        'CapabilityBoundingSet=' \\
        'AmbientCapabilities=' \\
        'TasksMax=32' \\
        'MemoryMax=512M' \\
        'CPUQuota=50%'; do
        grep -Fqx "$directive" "$f" || return 1
    done
}

policy_check "$tmp/jarvis-oracle.service"
printf 'CANDIDATE_POLICY=PASS\\n'

# Negative control: restore the old pull-in dependency; policy must reject it.
sed 's/^Requisite=quant-local-model\\.service$/Requires=quant-local-model.service/' \\
    "$tmp/jarvis-oracle.service" > "$tmp/baseline.service"
if policy_check "$tmp/baseline.service"; then
    echo 'FAIL: baseline pull-in dependency accepted'
    exit 1
fi
printf 'BASELINE_NEGATIVE_CONTROL=BLOCKED\\n'

# Parse only; these commands do not start, stop, enable, or contact any service.
systemd-analyze verify --man=no \\
    "$tmp/jarvis-oracle.service" "$tmp/jarvis-oracle.timer" "$tmp/quant-local-model.service"
systemd-analyze verify --man=no \\
    "$tmp/baseline.service" "$tmp/quant-local-model.service"
printf 'SYSTEMD_ANALYZE_VERIFY_CANDIDATE_AND_BASELINE=PASS\\n'
printf 'SERVICE_HARDENING_DIRECTIVES_PRESERVED=PASS\\n'
printf 'NO_SYSTEMCTL_OR_RUNTIME_ACTION=PASS\\n'
