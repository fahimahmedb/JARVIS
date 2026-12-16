#!/usr/bin/env bash
set -euo pipefail

candidate=${1:?usage: $0 PATH_TO_PR101_CANDIDATE_SERVICE}
test -s "$candidate"
command -v systemd-analyze >/dev/null
version=$(systemd-analyze --version | head -n 1)

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

has_pull_in_dependency() {
    awk '
        function inspect(line, value, count, items, i) {
            if (line !~ /^[[:space:]]*(Requires|Wants|BindsTo|Upholds)=/) return
            value=line
            sub(/^[[:space:]]*[^=]+=/, "", value)
            count=split(value, items, /[[:space:]]+/)
            for (i=1; i<=count; i++) {
                if (items[i] == "quant-local-model.service") found=1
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
            inspect(logical)
            logical=""
        }
        END {
            if (continued) inspect(logical)
            exit(found ? 0 : 1)
        }
    ' "$1"
}

if has_pull_in_dependency "$candidate"; then
    echo 'FAIL_PR101_CANDIDATE_MAIN_FILE_HAS_PULL_IN'
    exit 1
fi
echo 'PR101_CANDIDATE_MAIN_FILE_PULL_IN_SCAN=PASS'

# Prove the main-file matcher itself catches a direct Requires negative control.
sed '/^\\[Service\\]$/i Requires=quant-local-model.service' "$candidate" > "$tmp/direct-negative.service"
if ! has_pull_in_dependency "$tmp/direct-negative.service"; then
    echo 'FAIL_MAIN_FILE_DIRECT_NEGATIVE_NOT_DETECTED'
    exit 1
fi
echo 'MAIN_FILE_DIRECT_REQUIRES_NEGATIVE_CONTROL=BLOCKED'

# Build a candidate-shaped unit with a non-Quant Requisite; keep the Quant path out of the main file.
cat > "$tmp/jarvis-oracle.service" <<'UNIT'
[Unit]
Description=Synthetic JARVIS unit for drop-in policy challenge
After=telemetry.service
Requisite=telemetry.service
[Service]
Type=oneshot
ExecStart=/usr/bin/true
UNIT
cat > "$tmp/telemetry.service" <<'UNIT'
[Unit]
Description=Synthetic telemetry dependency
[Service]
Type=oneshot
ExecStart=/usr/bin/true
UNIT

if has_pull_in_dependency "$tmp/jarvis-oracle.service"; then
    echo 'FAIL_SYNTHETIC_MAIN_FILE_FALSE_POSITIVE'
    exit 1
fi
systemd-analyze verify --man=no "$tmp/jarvis-oracle.service" "$tmp/telemetry.service"
echo 'SYNTHETIC_MAIN_FILE_WITHOUT_DROPIN_VERIFY=PASS'

# A drop-in is outside the main-file scan but is merged by systemd.
mkdir "$tmp/jarvis-oracle.service.d"
cat > "$tmp/jarvis-oracle.service.d/override.conf" <<'UNIT'
[Unit]
Requires=quant-local-model.service
UNIT
if has_pull_in_dependency "$tmp/jarvis-oracle.service"; then
    echo 'FAIL_MAIN_FILE_SCAN_SHOULD_NOT_READ_DROPIN'
    exit 1
fi
echo 'MAIN_FILE_SCAN_STILL_PASSES_WITH_QUANT_REQUIRES_IN_DROPIN=PASS'

if systemd-analyze verify --man=no "$tmp/jarvis-oracle.service" "$tmp/telemetry.service" > "$tmp/missing-quant.log" 2>&1; then
    echo 'FAIL_SYSTEMD_VERIFY_DID_NOT_RESOLVE_DROPIN_REQUIRES'
    exit 1
fi
if ! grep -Fq 'Unit quant-local-model.service not found.' "$tmp/missing-quant.log"; then
    cat "$tmp/missing-quant.log" >&2
    echo 'FAIL_EXPECTED_DROPIN_DEPENDENCY_ERROR_NOT_FOUND'
    exit 1
fi
echo 'SYSTEMD_VERIFY_RECOGNIZES_DROPIN_REQUIRES=PASS'

cat > "$tmp/quant-local-model.service" <<'UNIT'
[Unit]
Description=Synthetic Quant model unit
[Service]
Type=oneshot
ExecStart=/usr/bin/true
UNIT
systemd-analyze verify --man=no "$tmp/jarvis-oracle.service" "$tmp/telemetry.service" "$tmp/quant-local-model.service"
echo 'DROPIN_WITH_SYNTHETIC_QUANT_UNIT_VERIFY=PASS'
echo "SYSTEMD_VERSION=$version"
echo 'NO_SYSTEMCTL_NO_SERVICE_START_NO_LIVE_MANAGER_NO_HOST_MUTATION=PASS'
