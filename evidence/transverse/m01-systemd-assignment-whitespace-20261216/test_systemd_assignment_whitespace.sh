#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
T=$(mktemp -d)
trap 'rm -rf "$T"' EXIT
systemd-analyze --version | head -1
cat >"$T/quant-local-model.service" <<'UNIT'
[Unit]
Description=Synthetic dependency target only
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
expanded='Requires|Wants|BindsTo|Upholds|OnFailure|OnSuccess'
for directive in Requires OnFailure OnSuccess; do
    printf '[Unit]\n%s = quant-local-model.service\n[Service]\nType=oneshot\nExecStart=/usr/bin/true\n' "$directive" >"$T/source.service"
    set +e
    output=$(SYSTEMD_LOG_LEVEL=debug systemd-analyze verify --man=no "$T/source.service" "$T/quant-local-model.service" 2>&1)
    rc=$?
    set -e
    case "$directive" in
        Requires) relation='RequiredBy: source.service' ;;
        OnFailure) relation='OnFailureOf: source.service' ;;
        OnSuccess) relation='OnSuccessOf: source.service' ;;
    esac
    test "$rc" -eq 0
    printf '%s\n' "$output" | grep -Fq "$relation"
    if has_target "$expanded" "$T/source.service"; then
        echo "FAIL_MATCHER_DID_NOT_MISS_SPACED_ASSIGNMENT $directive"
        exit 1
    fi
    printf '%s: SYSTEMD_VERIFY=PASS RELATION=%s MATCHER=BYPASS\n' "$directive" "$relation"
    printf '[Unit]\n%s=quant-local-model.service\n[Service]\nType=oneshot\nExecStart=/usr/bin/true\n' "$directive" >"$T/direct.service"
    if ! has_target "$expanded" "$T/direct.service"; then
        echo "FAIL_MATCHER_MISSED_DIRECT_CONTROL $directive"
        exit 1
    fi
    echo "$directive: DIRECT_CONTROL=MATCHED"
done
echo 'SPACED_ASSIGNMENT_COUNTEREXAMPLES=3/3'
echo 'DIRECT_CONTROLS=3/3'
echo 'NO_SYSTEMCTL_NO_SERVICE_ACTION_NO_RUNTIME=PASS'
echo 'PASS_SYSTEMD_ASSIGNMENT_WHITESPACE_GAP'
