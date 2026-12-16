#!/usr/bin/env bash
set -Eeuo pipefail
work=$(mktemp -d /tmp/jarvis-m01-parent-mode-fixture.XXXXXX)
trap 'rm -rf -- "$work"' EXIT

# Exact prepare_run_dir body copied from candidate source blob 298ec2175a0d3b7aa926d9f57f80079af1cca40c.
prepare_run_dir_candidate() {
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

# Reproduce the uncovered parent-mode case; only a disposable scratch directory is changed.
world="$work/world-writable"
mkdir "$world"
chmod 0777 "$world"
run_dir=$(prepare_run_dir_candidate "$world")
[[ "$(stat -c '%a' "$world")" == 777 ]]
[[ "$(stat -c '%a' "$run_dir")" == 700 ]]
echo 'FINDING_PARENT_WRITABLE_ACCEPTED=REPRODUCED'
echo 'PASS_CHILD_RUN_DIR_PRIVATE=0700'

# Minimal scratch-only guard proposal: current-UID ownership and no group/world write bits.
prepare_run_dir_guarded() {
    local base=$1 owner mode
    if [[ -L "$base" || ( -e "$base" && ! -d "$base" ) ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_UNSAFE\n' >&2
        return 2
    fi
    if [[ ! -e "$base" ]]; then
        mkdir -m 700 -- "$base" || return 2
    fi
    if [[ -L "$base" || ! -d "$base" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_CHANGED\n' >&2
        return 2
    fi
    if ! read -r owner mode < <(stat -c '%u %a' -- "$base"); then
        printf 'BLOCK_M01R_RUN_DIR_BASE_STAT\n' >&2
        return 2
    fi
    if [[ "$owner" != "$EUID" ]] || (( (8#$mode & 8#022) != 0 )); then
        printf 'BLOCK_M01R_RUN_DIR_BASE_PERMISSIONS\n' >&2
        return 2
    fi
    mktemp -d "$base/oracle-m01r.XXXXXXXX"
}

for mode in 0770 0777 1777; do
    base="$work/guard-$mode"
    mkdir "$base"
    chmod "$mode" "$base"
    if prepare_run_dir_guarded "$base" >/dev/null 2>&1; then
        echo "FAIL_WRITABLE_BASE_ACCEPTED=$mode" >&2
        exit 1
    fi
    echo "PASS_WRITABLE_BASE_REFUSED=$mode"
done

for mode in 0700 0755; do
    base="$work/guard-safe-$mode"
    mkdir "$base"
    chmod "$mode" "$base"
    run_dir=$(prepare_run_dir_guarded "$base")
    [[ -d "$run_dir" && "$(stat -c '%a' "$run_dir")" == 700 ]]
    echo "PASS_SAFE_BASE_ACCEPTED=$mode"
done

# Preserve existing symlink and non-directory refusals.
mkdir "$work/outside"
ln -s "$work/outside" "$work/symlink-base"
if prepare_run_dir_guarded "$work/symlink-base" >/dev/null 2>&1; then exit 1; fi
touch "$work/file-base"
if prepare_run_dir_guarded "$work/file-base" >/dev/null 2>&1; then exit 1; fi
echo 'PASS_SYMLINK_AND_FILE_CONTROLS'
