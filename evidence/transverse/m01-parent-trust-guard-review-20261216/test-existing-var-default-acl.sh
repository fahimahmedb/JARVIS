#!/usr/bin/env bash
set -Eeuo pipefail
HELPER=${1:?path to exact extracted candidate helper}
source "$HELPER"
command -v setpriv >/dev/null

tmp=$(mktemp -d)
chmod 0755 "$tmp"
trap 'rm -rf -- "$tmp"' EXIT
parent="$tmp/trusted-parent"
base="$parent/var"
mkdir -m 0755 "$parent"
chown 1000:1000 "$parent"
mkdir -m 0700 "$base"
chown 1000:1000 "$base"

# An already-existing var has a default ACL granting UID 1001 rwx.
# The candidate must still create a run-dir inaccessible to UID 1001.
python3 - "$base" <<'PY'
import os, struct, sys
entries = [
    (0x01, 7, 0xffffffff),  # ACL_USER_OBJ
    (0x02, 7, 1001),        # ACL_USER 1001
    (0x04, 0, 0xffffffff),  # ACL_GROUP_OBJ
    (0x10, 7, 0xffffffff),  # ACL_MASK
    (0x20, 0, 0xffffffff),  # ACL_OTHER
]
acl = struct.pack('<I', 2) + b''.join(struct.pack('<HHI', *entry) for entry in entries)
os.setxattr(sys.argv[1], 'system.posix_acl_default', acl, follow_symlinks=False)
PY

run_dir=$(setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; cd "$2"; prepare_run_dir var' _ "$HELPER" "$parent")
full_run_dir="$parent/$run_dir"
printf 'PARENT owner=%s mode=%s BASE owner=%s mode=%s RUN owner=%s mode=%s\n' \
  "$(stat -c %u "$parent")" "$(stat -c %a "$parent")" \
  "$(stat -c %u "$base")" "$(stat -c %a "$base")" \
  "$(stat -c %u "$full_run_dir")" "$(stat -c %a "$full_run_dir")"

if setpriv --reuid=1001 --regid=1001 --clear-groups bash -c 'test -x "$1" && test -w "$1"' _ "$full_run_dir"; then
  echo 'FAIL_FOREIGN_DEFAULT_ACL_ACCESS'; exit 1
fi
if setpriv --reuid=1001 --regid=1001 --clear-groups touch "$full_run_dir/foreign-write" 2>/dev/null; then
  echo 'FAIL_FOREIGN_DEFAULT_ACL_WRITE'; exit 1
fi
echo 'PASS_EXISTING_VAR_DEFAULT_ACL_MASKED_BY_MKTEMP_MODE_0700'
