#!/usr/bin/env bash
set -Eeuo pipefail
HELPER=${1:?path to owner-check variant}
source "$HELPER"
tmp=$(mktemp -d); chmod 0755 "$tmp"; trap 'rm -rf -- "$tmp"' EXIT
parent="$tmp/parent"; base="$parent/var"
mkdir -m 0755 "$parent"; chown 1000:1000 "$parent"
mkdir -m 0700 "$base"; chown 1000:1000 "$base"
positive=$(setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; prepare_run_dir "$2"' _ "$HELPER" "$base")
[[ -d "$positive" ]]
echo 'OWNER_CHECK_POSITIVE_CONTROL=PASS parent_owner=1000 mode=755'
chown 1001:1001 "$parent"
if setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; prepare_run_dir "$2"' _ "$HELPER" "$base" >/tmp/jarvis-owner-check-negative.out 2>&1; then
  echo 'OWNER_CHECK_NEGATIVE_CONTROL=FAIL_UNTRUSTED_PARENT_ACCEPTED'; exit 1
fi
grep -q 'BLOCK_M01R_RUN_DIR_PARENT_UNTRUSTED_OR_REPLACEABLE' /tmp/jarvis-owner-check-negative.out
echo 'OWNER_CHECK_NEGATIVE_CONTROL=PASS parent_owner=1001 rejected before run-dir creation'
