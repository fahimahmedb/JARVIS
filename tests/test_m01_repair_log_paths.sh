#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_PATH=${1:-deploy/oracle_m01_repair.sh}
bash -n "$SCRIPT_PATH"
HELPER_PATH=$(mktemp)
tmp=$(mktemp -d)
chmod 755 "$tmp"
trap 'rm -f -- "$HELPER_PATH"; rm -rf -- "$tmp"' EXIT
sed -n '/^prepare_run_dir()/,/^}/p' "$SCRIPT_PATH" > "$HELPER_PATH"
chmod 644 "$HELPER_PATH"
source "$HELPER_PATH"

# Safe owner-only parent: creates a private var and unique run directories.
mkdir "$tmp/safe-parent"
chmod 700 "$tmp/safe-parent"
(
  cd "$tmp/safe-parent"
  run_dir=$(prepare_run_dir var)
  [[ -d "$run_dir" && ! -L "$run_dir" ]]
  [[ "$(stat -c '%a' var)" == 700 ]]
  [[ "$(stat -c '%a' "$run_dir")" == 700 ]]
  [[ "$(stat -c '%u' var)" == "$EUID" ]]
  second_run_dir=$(prepare_run_dir var)
  [[ "$second_run_dir" != "$run_dir" ]]
  printf 'PASS_SAFE_PARENT_PRIVATE_AND_UNIQUE_RUN_DIRS\n'
)

# A non-sticky group/world-writable parent is refused before var is created.
for mode in 0770 0777; do
  parent="$tmp/unsafe-parent-$mode"
  mkdir "$parent"
  chmod "$mode" "$parent"
  if (cd "$parent" && prepare_run_dir var >/dev/null 2>&1); then
    printf 'FAIL_UNSAFE_PARENT_ACCEPTED_%s\n' "$mode" >&2
    exit 1
  fi
  [[ ! -e "$parent/var" ]]
  printf 'PASS_NONSTICKY_WRITABLE_PARENT_REFUSED_%s\n' "$mode"
done

# A root-owned sticky parent is acceptable; the created var remains owner-only.
sticky_parent="$tmp/root-sticky-parent"
mkdir "$sticky_parent"
chmod 1777 "$sticky_parent"
(
  cd "$sticky_parent"
  run_dir=$(prepare_run_dir var)
  [[ "$(stat -c '%u' var)" == "$EUID" ]]
  [[ "$(stat -c '%a' var)" == 700 ]]
  [[ "$(stat -c '%a' "$run_dir")" == 700 ]]
  printf 'PASS_ROOT_STICKY_PARENT_ACCEPTED\n'
)

if [[ "$EUID" == 0 ]] && command -v setpriv >/dev/null 2>&1; then
  # A foreign-owned sticky parent is not trusted because its owner can remove the sticky bit.
  foreign_parent="$tmp/foreign-sticky-parent"
  mkdir "$foreign_parent"
  chown 1001:1001 "$foreign_parent"
  chmod 1777 "$foreign_parent"
  if setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; cd "$2"; prepare_run_dir var' _ "$HELPER_PATH" "$foreign_parent" >/dev/null 2>&1; then
    printf 'FAIL_FOREIGN_STICKY_PARENT_ACCEPTED\n' >&2
    exit 1
  fi
  [[ ! -e "$foreign_parent/var" ]]
  printf 'PASS_FOREIGN_STICKY_PARENT_REFUSED\n'

  # A root-owned sticky parent is safe for an unprivileged owner to create var in.
  root_sticky_for_user="$tmp/root-sticky-for-user"
  mkdir "$root_sticky_for_user"
  chmod 1777 "$root_sticky_for_user"
  user_run_dir=$(setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; cd "$2"; prepare_run_dir var' _ "$HELPER_PATH" "$root_sticky_for_user")
  [[ "$(stat -c '%u' "$root_sticky_for_user/var")" == 1000 ]]
  [[ "$(stat -c '%a' "$root_sticky_for_user/var")" == 700 ]]
  [[ "$(stat -c '%u' "$root_sticky_for_user/$user_run_dir")" == 1000 ]]
  [[ "$(stat -c '%a' "$root_sticky_for_user/$user_run_dir")" == 700 ]]
  if setpriv --reuid=1001 --regid=1001 --clear-groups mv "$root_sticky_for_user/var" "$root_sticky_for_user/var.foreign" 2>/dev/null; then
    printf 'FAIL_FOREIGN_UID_RENAMED_STICKY_VAR\n' >&2
    exit 1
  fi
  [[ -d "$root_sticky_for_user/var" && ! -L "$root_sticky_for_user/var" ]]
  printf 'PASS_ROOT_STICKY_PARENT_UNPRIVILEGED_OWNER_AND_RENAME_BLOCK\n'

  # A foreign-owned var is refused even under a root-owned sticky parent.
  foreign_base_parent="$tmp/foreign-base-parent"
  mkdir "$foreign_base_parent"
  chmod 1777 "$foreign_base_parent"
  mkdir "$foreign_base_parent/var"
  chown 1001:1001 "$foreign_base_parent/var"
  chmod 700 "$foreign_base_parent/var"
  if setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; cd "$2"; prepare_run_dir var' _ "$HELPER_PATH" "$foreign_base_parent" >/dev/null 2>&1; then
    printf 'FAIL_FOREIGN_VAR_OWNER_ACCEPTED\n' >&2
    exit 1
  fi
  printf 'PASS_FOREIGN_VAR_OWNER_REFUSED\n'

  # A default ACL for a foreign UID cannot make mode-0700 var/run directories traversable.
  default_acl_parent="$tmp/default-acl-parent"
  mkdir "$default_acl_parent"
  chmod 1777 "$default_acl_parent"
  if python3 - "$default_acl_parent" <<'PY'
import os, struct, sys
entries = [(0x01,7,0xffffffff),(0x02,7,1001),(0x04,0,0xffffffff),(0x10,7,0xffffffff),(0x20,0,0xffffffff)]
acl = struct.pack('<I',2) + b''.join(struct.pack('<HHI', *entry) for entry in entries)
os.setxattr(sys.argv[1], 'system.posix_acl_default', acl, follow_symlinks=False)
PY
  then
    default_run_dir=$(setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; cd "$2"; prepare_run_dir var' _ "$HELPER_PATH" "$default_acl_parent")
    [[ "$(stat -c '%a' "$default_acl_parent/var")" == 700 ]]
    [[ "$(stat -c '%a' "$default_acl_parent/$default_run_dir")" == 700 ]]
    if setpriv --reuid=1001 --regid=1001 --clear-groups bash -c 'test -x "$1" && test -w "$1"' _ "$default_acl_parent/var"; then
      printf 'FAIL_DEFAULT_ACL_GRANTED_VAR_ACCESS\n' >&2
      exit 1
    fi
    if setpriv --reuid=1001 --regid=1001 --clear-groups touch "$default_acl_parent/$default_run_dir/foreign-write" 2>/dev/null; then
      printf 'FAIL_DEFAULT_ACL_GRANTED_RUN_DIR_WRITE\n' >&2
      exit 1
    fi
    printf 'PASS_DEFAULT_ACL_MASKED_BY_PRIVATE_MODE\n'
  else
    printf 'SKIP_DEFAULT_ACL_FIXTURE_UNAVAILABLE\n'
  fi
fi

# An existing var writable by group/others is refused.
wide_base_parent="$tmp/wide-base-parent"
mkdir "$wide_base_parent"
chmod 700 "$wide_base_parent"
mkdir "$wide_base_parent/var"
chmod 0770 "$wide_base_parent/var"
if (cd "$wide_base_parent" && prepare_run_dir var >/dev/null 2>&1); then
  printf 'FAIL_WRITABLE_VAR_ACCEPTED\n' >&2
  exit 1
fi
printf 'PASS_GROUP_WRITABLE_VAR_REFUSED\n'

# A named-user access ACL with effective write is reflected in the mode mask and refused.
acl_parent="$tmp/access-acl-parent"
mkdir "$acl_parent"
chmod 700 "$acl_parent"
if python3 - "$acl_parent" <<'PY'
import os, struct, sys
entries = [(0x01,7,0xffffffff),(0x02,7,1001),(0x04,0,0xffffffff),(0x10,7,0xffffffff),(0x20,0,0xffffffff)]
acl = struct.pack('<I',2) + b''.join(struct.pack('<HHI', *entry) for entry in entries)
os.setxattr(sys.argv[1], 'system.posix_acl_access', acl, follow_symlinks=False)
PY
then
  acl_mode=$(stat -c '%a' "$acl_parent")
  [[ "$acl_mode" == 770 ]]
  if (cd "$acl_parent" && prepare_run_dir var >/dev/null 2>&1); then
    printf 'FAIL_ACCESS_ACL_WRITE_ACCEPTED\n' >&2
    exit 1
  fi
  [[ ! -e "$acl_parent/var" ]]
  printf 'PASS_ACCESS_ACL_EFFECTIVE_WRITE_REFUSED\n'
else
  printf 'SKIP_ACCESS_ACL_FIXTURE_UNAVAILABLE\n'
fi

printf 'RESULT=PASS_M01_PARENT_TRUST_GUARD\n'