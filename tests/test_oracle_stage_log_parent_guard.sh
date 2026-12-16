#!/usr/bin/env bash
# Synthetic-only regression for the Oracle staging log parent/path guard.
set -Eeuo pipefail

SCRIPT_PATH=${1:-deploy/oracle_stage.sh}
test -f "$SCRIPT_PATH"
bash -n "$SCRIPT_PATH"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sed -n '/^# M01_STAGE_LOG_PARENT_GUARD_BEGIN$/,/^# M01_STAGE_LOG_PARENT_GUARD_END$/p' "$SCRIPT_PATH" | sed '1d;$d' > "$work/helper.sh"
grep -q '^prepare_stage_var_dir()' "$work/helper.sh"
source "$work/helper.sh"

expect_pass() {
    local dir=$1
    (cd "$dir" && prepare_stage_var_dir)
}
expect_block() {
    local dir=$1 expected=$2 rc
    if (cd "$dir" && prepare_stage_var_dir) 2> "$work/error.log"; then
        echo "FAIL_EXPECTED_BLOCK:$expected" >&2
        exit 1
    else
        rc=$?
    fi
    test "$rc" -eq 2
    grep -q "$expected" "$work/error.log"
}

# Missing var is created as an owner-only directory.
mkdir -m 700 "$work/new-var"
expect_pass "$work/new-var"
test "$(stat -c '%u %a' "$work/new-var/var")" = "$(id -u) 700"
echo "PASS_CREATE_PRIVATE_VAR"

# Existing owner-only var and owner-only log are reusable.
mkdir -m 700 "$work/private-existing"
mkdir -m 700 "$work/private-existing/var"
: > "$work/private-existing/var/oracle-stage.log"
chmod 600 "$work/private-existing/var/oracle-stage.log"
expect_pass "$work/private-existing"
echo "PASS_REUSE_PRIVATE_VAR_AND_LOG"

# Exercise the exact tee process-substitution path after the guard succeeds.
mkdir -m 700 "$work/guarded-tee"
(
    cd "$work/guarded-tee"
    umask 077
    prepare_stage_var_dir
    exec > >(tee var/oracle-stage.log) 2>&1
    tee_pid=$!
    printf 'GUARDED_TEE_OUTPUT\\n'
    exec 1>&- 2>&-
    wait "$tee_pid"
)
test -f "$work/guarded-tee/var/oracle-stage.log"
test "$(cat "$work/guarded-tee/var/oracle-stage.log")" = GUARDED_TEE_OUTPUT
test "$(stat -c '%a' "$work/guarded-tee/var/oracle-stage.log")" = 600
echo "PASS_GUARDED_TEE_PROCESS_SUBSTITUTION"

# A symlinked var directory is rejected before any log can be opened.
mkdir -m 700 "$work/symlink-var"
mkdir -m 700 "$work/symlink-var/outside"
ln -s "$work/symlink-var/outside" "$work/symlink-var/var"
expect_block "$work/symlink-var" BLOCK_STAGE_VAR_BASE_UNSAFE
test ! -e "$work/symlink-var/outside/oracle-stage.log"
echo "PASS_REJECT_VAR_SYMLINK"

# A writable var directory is rejected, not silently reused or chmodded.
mkdir -m 700 "$work/writable-var"
mkdir -m 777 "$work/writable-var/var"
expect_block "$work/writable-var" BLOCK_STAGE_VAR_BASE_MODE
test "$(stat -c '%a' "$work/writable-var/var")" = 777
echo "PASS_REJECT_WRITABLE_VAR_WITHOUT_CHMOD"

# A regular file where var should be is rejected.
mkdir -m 700 "$work/non-directory-var"
: > "$work/non-directory-var/var"
expect_block "$work/non-directory-var" BLOCK_STAGE_VAR_BASE_UNSAFE
echo "PASS_REJECT_NON_DIRECTORY_VAR"

# An untrusted writable parent without sticky-bit protection is rejected.
mkdir -m 700 "$work/untrusted-parent"
chmod 777 "$work/untrusted-parent"
expect_block "$work/untrusted-parent" BLOCK_STAGE_VAR_PARENT_UNTRUSTED
test ! -e "$work/untrusted-parent/var"
echo "PASS_REJECT_UNTRUSTED_PARENT"

# A root-owned sticky parent remains admissible (e.g. /tmp semantics).
mkdir -m 700 "$work/sticky-parent"
chmod 1777 "$work/sticky-parent"
expect_pass "$work/sticky-parent"
test "$(stat -c '%a' "$work/sticky-parent/var")" = 700
echo "PASS_ALLOW_ROOT_STICKY_PARENT"

# tee must not follow an existing log symlink.
mkdir -m 700 "$work/log-symlink"
mkdir -m 700 "$work/log-symlink/var"
: > "$work/log-symlink/outside.log"
chmod 600 "$work/log-symlink/outside.log"
ln -s "$work/log-symlink/outside.log" "$work/log-symlink/var/oracle-stage.log"
expect_block "$work/log-symlink" BLOCK_STAGE_LOG_PATH_UNSAFE
echo "PASS_REJECT_LOG_SYMLINK"

# Existing logs must be regular, owned by EUID, and exactly mode 0600.
mkdir -m 700 "$work/log-mode"
mkdir -m 700 "$work/log-mode/var"
: > "$work/log-mode/var/oracle-stage.log"
chmod 644 "$work/log-mode/var/oracle-stage.log"
expect_block "$work/log-mode" BLOCK_STAGE_LOG_MODE
echo "PASS_REJECT_PERMISSIVE_LOG"

mkdir -m 700 "$work/log-fifo"
mkdir -m 700 "$work/log-fifo/var"
mkfifo "$work/log-fifo/var/oracle-stage.log"
expect_block "$work/log-fifo" BLOCK_STAGE_LOG_PATH_UNSAFE
echo "PASS_REJECT_NONREGULAR_LOG"

# Foreign-owner checks are exercised when the local scratch identity can chown.
if [[ "$EUID" -eq 0 ]]; then
    mkdir -m 700 "$work/foreign-parent"
    chown 65534:65534 "$work/foreign-parent"
    expect_block "$work/foreign-parent" BLOCK_STAGE_VAR_PARENT_OWNER
    echo "PASS_REJECT_FOREIGN_PARENT_OWNER"

    mkdir -m 700 "$work/foreign-var"
    mkdir -m 700 "$work/foreign-var/var"
    chown 65534:65534 "$work/foreign-var/var"
    expect_block "$work/foreign-var" BLOCK_STAGE_VAR_BASE_OWNER
    echo "PASS_REJECT_FOREIGN_VAR_OWNER"

    mkdir -m 700 "$work/foreign-log"
    mkdir -m 700 "$work/foreign-log/var"
    : > "$work/foreign-log/var/oracle-stage.log"
    chmod 600 "$work/foreign-log/var/oracle-stage.log"
    chown 65534:65534 "$work/foreign-log/var/oracle-stage.log"
    expect_block "$work/foreign-log" BLOCK_STAGE_LOG_OWNER
    echo "PASS_REJECT_FOREIGN_LOG_OWNER"
else
    echo "SKIP_FOREIGN_OWNER_CASES_NONROOT"
fi

echo "PASS_STAGE_LOG_PARENT_GUARD_REGRESSION"
