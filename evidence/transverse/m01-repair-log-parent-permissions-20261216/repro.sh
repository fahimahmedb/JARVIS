#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

# Exact helper body copied from deploy/oracle_m01_repair.sh at blob
# 298ec2175a0d3b7aa926d9f57f80079af1cca40c.
prepare_run_dir() {
    local base=$1
    if [[ -L "$base" || ( -e "$base" && ! -d "$base" ) ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_UNSAFE\n' >&2
        return 2
    fi
    if [[ ! -e "$base" ]]; then
        mkdir -m 700 -- "$base" || {
            printf 'BLOCK_M01R_RUN_DIR_BASE_CREATE\n' >&2
            return 2
        }
    fi
    if [[ -L "$base" || ! -d "$base" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_CHANGED\n' >&2
        return 2
    fi
    mktemp -d "$base/oracle-m01r.XXXXXXXX"
}

[[ "$(id -u)" = 0 ]] || { echo 'BLOCK_TEST_REQUIRES_ROOT_FOR_RUNUSER' >&2; exit 2; }
command -v runuser >/dev/null
id nobody >/dev/null

tmp=$(mktemp -d)
chmod 0755 "$tmp"
trap 'rm -rf -- "$tmp"' EXIT

# Adverse parent: the candidate accepts a world-writable, non-sticky directory.
base="$tmp/shared"
outside="$tmp/outside"
mkdir "$base" "$outside"
chmod 0777 "$base" "$outside"
run_dir=$(prepare_run_dir "$base")
[[ "$(stat -c '%a' "$run_dir")" = 700 ]]
# A foreign UID can rename the 0700 run directory via its writable parent,
# then replace its pathname with a symlink before the caller opens the log.
runuser -u nobody -- bash -c 'set -e; mv -- "$1" "$2/original-run-dir"; ln -s -- "$3" "$1"' _ "$run_dir" "$base" "$outside"
printf 'transverse-race-witness\n' | tee "$run_dir/oracle-m01r-stage.log" >/dev/null
[[ "$(cat "$outside/oracle-m01r-stage.log")" = 'transverse-race-witness' ]]
printf 'NEGATIVE_PARENT_ACCEPTED=1\nRUN_DIR_MODE=700\nFOREIGN_UID_REPLACED_RUN_DIR=1\nTEE_REDIRECTED_OUTSIDE=1\n'

# Positive control 1: sticky parent blocks a foreign UID from renaming it.
base2="$tmp/sticky"
mkdir "$base2"
chmod 1777 "$base2"
run_dir2=$(prepare_run_dir "$base2")
if runuser -u nobody -- mv -- "$run_dir2" "$base2/original-run-dir" 2>/dev/null; then
    echo 'STICKY_PARENT_PROTECTION=FAIL'
    exit 1
else
    echo 'STICKY_PARENT_PROTECTION=PASS'
fi

# Positive control 2: non-writable parent blocks a foreign UID from renaming it.
base3="$tmp/private"
mkdir "$base3"
chmod 0755 "$base3"
run_dir3=$(prepare_run_dir "$base3")
if runuser -u nobody -- mv -- "$run_dir3" "$base3/original-run-dir" 2>/dev/null; then
    echo 'NONWRITABLE_PARENT_PROTECTION=FAIL'
    exit 1
else
    echo 'NONWRITABLE_PARENT_PROTECTION=PASS'
fi
