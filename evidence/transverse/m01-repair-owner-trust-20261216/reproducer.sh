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