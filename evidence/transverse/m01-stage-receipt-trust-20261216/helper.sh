prepare_run_dir() {
    local base=$1 parent_owner parent_mode parent_bits base_owner base_mode base_bits
    if [[ "$base" != "var" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_NAME\n' >&2
        return 2
    fi
    if [[ ! -d . || -L . ]]; then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_TYPE\n' >&2
        return 2
    fi
    if ! read -r parent_owner parent_mode < <(stat -c '%u %a' -- .); then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_STAT\n' >&2
        return 2
    fi
    if [[ "$parent_owner" != 0 && "$parent_owner" != "$EUID" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_OWNER\n' >&2
        return 2
    fi
    parent_bits=$((8#$parent_mode))
    if (( (parent_bits & 0022) != 0 && (parent_bits & 01000) == 0 )); then
        printf 'BLOCK_M01R_RUN_DIR_PARENT_UNTRUSTED\n' >&2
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
    if [[ -L "$base" || ! -d "$base" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_CHANGED\n' >&2
        return 2
    fi
    if ! read -r base_owner base_mode < <(stat -c '%u %a' -- "$base"); then
        printf 'BLOCK_M01R_RUN_DIR_BASE_STAT\n' >&2
        return 2
    fi
    if [[ "$base_owner" != "$EUID" ]]; then
        printf 'BLOCK_M01R_RUN_DIR_BASE_OWNER\n' >&2
        return 2
    fi
    base_bits=$((8#$base_mode))
    if (( (base_bits & 0022) != 0 )); then
        printf 'BLOCK_M01R_RUN_DIR_BASE_WRITABLE\n' >&2
        return 2
    fi
    mktemp -d "$base/oracle-m01r.XXXXXXXX"
}
