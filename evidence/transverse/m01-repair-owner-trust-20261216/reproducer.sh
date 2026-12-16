#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

directory_is_not_writable_by_others() {
    local dir=$1 mode
    [[ -d "$dir" && ! -L "$dir" ]] || return 1
    mode=$(stat -c '%a' -- "$dir") || return 1
    [[ "$mode" =~ ^[0-7]{3,4}$ ]] || return 1
    (( (8#$mode & 0022) == 0 ))
}

prepare_run_dir() {
    local base=$1 parent
    parent=$(dirname -- "$base")
    if [[ -L "$parent" || ! -d "$parent" ]] || ! directory_is_not_writable_by_others "$parent"; then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_REPLACEABLE\n' >&2
        return 2
    fi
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
    if ! directory_is_not_writable_by_others "$base"; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_REPLACEABLE\n' >&2
        return 2
    fi
    mktemp -d "$base/oracle-m01r.XXXXXXXX"
}

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT

# Counterexample: privileged caller + foreign-owned base mode 0755.
repo="$scratch/repo"
outside="$scratch/outside"
mkdir -m 755 "$repo" "$outside"
mkdir -m 755 "$repo/var"
chown nobody:nogroup "$repo/var"
cd "$repo"
printf 'IDENTITIES caller_uid=%s base_owner=%s base_mode=%s\n' "$(id -u)" "$(stat -c '%u:%g' var)" "$(stat -c '%a' var)"
RUN_DIR="$(prepare_run_dir var)"
printf 'GUARD_ACCEPTED run_dir=%s owner=%s mode=%s\n' "$RUN_DIR" "$(stat -c '%u:%g' "$RUN_DIR")" "$(stat -c '%a' "$RUN_DIR")"
runuser -u nobody -- mv -- "$RUN_DIR" "$RUN_DIR.saved"
runuser -u nobody -- ln -s -- "$outside" "$RUN_DIR"
printf 'FOREIGN_OWNER_REPLACED_RUN_DIR target=%s\n' "$(readlink "$RUN_DIR")"
printf 'SYNTHETIC-ONLY\n' | tee "$RUN_DIR/oracle-m01r-stage.log" >/dev/null
[[ "$(cat "$outside/oracle-m01r-stage.log")" == "SYNTHETIC-ONLY" ]]
printf 'TEE_TARGET_CONTENT=%s\n' "$(cat "$outside/oracle-m01r-stage.log")"
printf 'PASS_COUNTEREXAMPLE_OWNER_MISMATCH_MODE_0755\n'

# Control: same mode, but base owned by caller; foreign UID cannot replace run-dir.
repo2="$scratch/repo2"
mkdir -p -m 755 "$repo2/var"
cd "$repo2"
trusted_run=$(prepare_run_dir var)
if runuser -u nobody -- mv -- "$trusted_run" "$trusted_run.foreign" 2>/dev/null; then
    printf 'FAIL_TRUSTED_OWNER_REPLACED_RUN_DIR\n' >&2
    exit 1
fi
[[ -d "$trusted_run" && ! -L "$trusted_run" ]]
printf 'PASS_CONTROL_CALLER_OWNED_BASE_MODE_0755\n'
printf 'RESULT=PASS_SCOPE_PRIVILEGED_OWNER_MISMATCH_COUNTEREXAMPLE_WITH_CONTROL\n'
