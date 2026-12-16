#!/usr/bin/env bash
set -euo pipefail

mode=full
if [[ ${1:-} == --dropin-only ]]; then
    mode=dropin
    shift
fi
service=${1:?usage: $0 [--dropin-only] PATH_TO_CANDIDATE_SERVICE}
test -s "$service"
command -v systemctl >/dev/null
command -v systemd-analyze >/dev/null
version=$(systemctl --version | head -n 1)
unit_name=$(basename "$service")

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

has_target_install_also() {
    awk '
        function inspect(line, value, count, items, i) {
            if (section != "Install" || line !~ /^[[:space:]]*Also[[:space:]]*=/) return
            value=line
            sub(/^[[:space:]]*Also[[:space:]]*=[[:space:]]*/, "", value)
            count=split(value, items, /[[:space:]]+/)
            for (i=1; i<=count; i++) {
                if (items[i] == "quant-local-model.service") found=1
            }
        }
        {
            if ($0 ~ /^[[:space:]]*[#;]/) next
            if (continued) logical=logical " " $0
            else logical=$0
            if (logical ~ /\\[[:space:]]*$/) {
                sub(/\\[[:space:]]*$/, "", logical)
                continued=1
                next
            }
            continued=0
            if (logical ~ /^[[:space:]]*\[[^]]+\][[:space:]]*$/) {
                section=logical
                sub(/^[[:space:]]*\[/, "", section)
                sub(/\][[:space:]]*$/, "", section)
                logical=""
                next
            }
            inspect(logical)
            logical=""
        }
        END {
            if (continued) inspect(logical)
            exit(found ? 0 : 1)
        }
    ' "$1"
}

run_dropin_only() {
    local helper="$(dirname "$0")/systemd_install_also_graph_guard.py"
    python3 "$helper" --self-test "$service"
}

if [[ "$mode" == dropin ]]; then
    run_dropin_only
    exit 0
fi

# Candidate must be checked together with its complete system unit drop-in tree.
candidate_root="$tmp/candidate-root"
mkdir -p "$candidate_root/usr/lib/systemd/system"
cp "$service" "$candidate_root/usr/lib/systemd/system/$unit_name"
helper="$(dirname "$0")/systemd_install_also_graph_guard.py"
if python3 "$helper" --check "$candidate_root" "$unit_name" quant-local-model.service; then
    echo 'FAIL_CANDIDATE_HAS_INSTALL_ALSO_QUANT_REFERENCE'
    exit 1
else
    status=$?
    if [[ "$status" -ne 1 ]]; then
        echo "FAIL_INSTALL_ALSO_GRAPH_CHECK_ERROR=$status"
        exit "$status"
    fi
fi
echo 'CANDIDATE_NO_INSTALL_ALSO_QUANT_REFERENCE=PASS'

# Direct target, and target at either position in a multi-valued list.
make_install_fixture() {
    local name=$1
    shift
    {
        cat "$service"
        printf '\n[Install]\n'
        printf '%s\n' "$@"
    } > "$tmp/$name.service"
}
make_install_fixture direct 'WantedBy=multi-user.target' 'Also=quant-local-model.service'
make_install_fixture list_target_last 'WantedBy=multi-user.target' 'Also=telemetry.service quant-local-model.service'
make_install_fixture list_target_first 'WantedBy=multi-user.target' 'Also=quant-local-model.service telemetry.service'
for fixture in direct list_target_last list_target_first; do
    if ! has_target_install_also "$tmp/$fixture.service"; then
        echo "FAIL_INSTALL_ALSO_TOKEN_NOT_DETECTED=$fixture"
        exit 1
    fi
done
echo 'DIRECT_AND_LISTED_INSTALL_ALSO_COUNTEREXAMPLES=3/3_BLOCKED'

# Repeated assignments and a backslash-continued list are still effective references.
make_install_fixture repeated 'Also=telemetry.service' 'Also=quant-local-model.service'
make_install_fixture continued 'Also=telemetry.service \' '    quant-local-model.service'
for fixture in repeated continued; do
    if ! has_target_install_also "$tmp/$fixture.service"; then
        echo "FAIL_INSTALL_ALSO_COMPOSITION_NOT_DETECTED=$fixture"
        exit 1
    fi
done
echo 'REPEATED_AND_CONTINUED_INSTALL_ALSO_COUNTEREXAMPLES=2/2_BLOCKED'

# The matcher is section-scoped and token-exact; unrelated units and comments pass.
make_install_fixture unrelated 'Also=telemetry.service'
make_install_fixture similar_name 'Also=not-quant-local-model.service quant-local-model.service.disabled'
make_install_fixture commented '# Also=quant-local-model.service' '; Also=quant-local-model.service'
{
    printf '[Unit]\nAlso=quant-local-model.service\n'
    cat "$service"
} > "$tmp/wrong_section.service"
for fixture in unrelated similar_name commented wrong_section; do
    if has_target_install_also "$tmp/$fixture.service"; then
        echo "FAIL_INSTALL_ALSO_FALSE_POSITIVE=$fixture"
        exit 1
    fi
done
echo 'UNRELATED_TOKEN_COMMENT_AND_WRONG_SECTION_CONTROLS=4/4_PASS'

make_root() {
    local name=$1
    shift
    local root="$tmp/root-$name"
    mkdir -p "$root/etc/systemd/system" "$root/usr/lib/systemd/system"
    cat > "$root/usr/lib/systemd/system/multi-user.target" <<'UNIT'
[Unit]
Description=Synthetic multi-user target
UNIT
    cat > "$root/usr/lib/systemd/system/quant-local-model.service" <<'UNIT'
[Unit]
Description=Synthetic Quant model
[Install]
WantedBy=multi-user.target
UNIT
    cat > "$root/usr/lib/systemd/system/telemetry.service" <<'UNIT'
[Unit]
Description=Synthetic unrelated telemetry unit
[Install]
WantedBy=multi-user.target
UNIT
    {
        cat <<'UNIT'
[Unit]
Description=Synthetic JARVIS install fixture
[Install]
WantedBy=multi-user.target
UNIT
        printf '%s\n' "$@"
    } > "$root/usr/lib/systemd/system/jarvis-oracle.service"
    systemctl --root="$root" enable jarvis-oracle.service > "$tmp/$name.enable.log" 2>&1
    local links
    links=$(find "$root/etc/systemd/system" -type l -printf '%P\n' | sort)
    local expected=$'multi-user.target.wants/jarvis-oracle.service\nmulti-user.target.wants/quant-local-model.service\nmulti-user.target.wants/telemetry.service'
    if [[ "$links" != "$expected" ]]; then
        printf 'FAIL_SYSTEMCTL_ROOT_LINKS_%s\nEXPECTED:\n%s\nACTUAL:\n%s\n' "$name" "$expected" "$links"
        exit 1
    fi
}
make_root list 'Also=telemetry.service quant-local-model.service'
make_root repeated 'Also=telemetry.service' 'Also=quant-local-model.service'
make_root continued 'Also=telemetry.service \' '    quant-local-model.service'
echo 'SYSTEMCTL_ROOT_LIST_REPEATED_CONTINUED_ENABLEMENT=3/3_PASS'
python3 "$(dirname "$0")/systemd_install_also_graph_guard.py" --self-test "$service"
echo "SYSTEMD_VERSION=$version"
echo 'NO_LIVE_MANAGER_NO_SERVICE_START_NO_HOST_MUTATION=PASS'
