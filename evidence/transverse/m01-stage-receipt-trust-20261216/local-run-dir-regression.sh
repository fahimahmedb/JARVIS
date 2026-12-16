#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
work=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
repo="$tmp/repo"
mkdir -m 755 "$repo"
mkdir -m 755 "$repo/var"
chown nobody:nogroup "$repo/var"
cd "$repo"
source "$work/helper.sh"
printf 'CALLER_UID=%s BASE_OWNER=%s BASE_MODE=%s\n' "$(id -u)" "$(stat -c '%u:%g' var)" "$(stat -c '%a' var)"
if run_dir=$(prepare_run_dir var 2>"$tmp/reject.log"); then
    printf 'FAIL_FOREIGN_OWNER_BASE_ACCEPTED\n' >&2
    exit 1
else
    status=$?
    marker=$(cat "$tmp/reject.log")
    printf 'EXPECTED_REJECTION status=%s marker=%s\n' "$status" "$marker"
    [[ "$status" -eq 2 && "$marker" == 'BLOCK_M01R_RUN_DIR_BASE_OWNER' ]]
fi
rm -rf var
mkdir -m 755 var
trusted_run=$(prepare_run_dir var)
if runuser -u nobody -- mv -- "$trusted_run" "$trusted_run.foreign" 2>/dev/null; then
    printf 'FAIL_TRUSTED_BASE_REPLACED\n' >&2
    exit 1
fi
test -d "$trusted_run" && test ! -L "$trusted_run"
printf 'PASS_CONTROL_CALLER_OWNED_BASE_MODE_0755\n'
printf 'RESULT=PASS_SCOPE_LOCAL_RUN_DIR_OWNER_GUARD_CLOSES_PRIOR_COUNTEREXAMPLE\n'
