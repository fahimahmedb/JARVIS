#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_PATH=${1:-deploy/oracle_m01_repair.sh}
bash -n "$SCRIPT_PATH"
if [[ "$EUID" != 0 ]]; then
  echo "SKIP_CROSS_UID_STAGE_TESTS_REQUIRES_ROOT"
  exit 0
fi
command -v setpriv >/dev/null 2>&1 || { echo "SKIP_SETPRIV_UNAVAILABLE"; exit 0; }
tmp=$(mktemp -d)
chmod 755 "$tmp"
BASH_HELPER=$(mktemp)
PY_HELPER=$(mktemp)
trap 'rm -f -- "$BASH_HELPER" "$PY_HELPER"; rm -rf -- "$tmp"' EXIT
sed -n '/^validate_stage_receipts()/,/^}/p' "$SCRIPT_PATH" > "$BASH_HELPER"
chmod 644 "$BASH_HELPER"
sed -n '/^# M01_STAGE_RECEIPT_READER_BEGIN$/,/^# M01_STAGE_RECEIPT_READER_END$/p' "$SCRIPT_PATH" | sed '1d;$d' > "$PY_HELPER"
chmod 644 "$PY_HELPER"
cat >> "$PY_HELPER" <<'PY'
print(read("oracle-stage.log"))
PY

make_stage() {
  local stage=$1 stage_uid=$2 stage_mode=$3 var_uid=$4 var_mode=$5 file_uid=$6 file_mode=$7
  mkdir -p "$stage/var"
  chown "$stage_uid:$stage_uid" "$stage" "$stage/var"
  chmod "$stage_mode" "$stage"
  chmod "$var_mode" "$stage/var"
  for name in oracle-stage.log oracle-tests.log oracle-model-run.json oracle-model-status.json; do
    printf 'SYNTHETIC_STAGE_RECEIPT\n' > "$stage/var/$name"
    chown "$file_uid:$file_uid" "$stage/var/$name"
    chmod "$file_mode" "$stage/var/$name"
  done
}
bash_accepts() {
  setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'source "$1"; validate_stage_receipts "$2"' _ "$BASH_HELPER" "$1" >/dev/null 2>&1
}
python_accepts() {
  setpriv --reuid=1000 --regid=1000 --clear-groups python3 "$PY_HELPER" "$1" >/dev/null 2>&1
}
expect_bash_refuse() {
  if bash_accepts "$1"; then echo "FAIL_BASH_ACCEPTED:$2" >&2; exit 1; fi
  echo "PASS_BASH_REFUSED:$2"
}
expect_python_refuse() {
  if python_accepts "$1"; then echo "FAIL_PYTHON_ACCEPTED:$2" >&2; exit 1; fi
  echo "PASS_PYTHON_REFUSED:$2"
}

mkdir "$tmp/parent-good"; chmod 755 "$tmp/parent-good"
good="$tmp/parent-good/good"
make_stage "$good" 1000 755 1000 700 1000 644
bash_accepts "$good"
echo "PASS_CALLER_OWNED_STAGE_BASH"
python_accepts "$good"
echo "PASS_CALLER_OWNED_STAGE_PYTHON"

mkdir "$tmp/parent-root"; chmod 755 "$tmp/parent-root"
root_stage="$tmp/parent-root/root-stage"
make_stage "$root_stage" 0 755 0 755 0 644
expect_bash_refuse "$root_stage" root-owned-stage-under-uid1000
expect_python_refuse "$root_stage" root-owned-stage-under-uid1000
bash -c 'source "$1"; validate_stage_receipts "$2"' _ "$BASH_HELPER" "$root_stage" >/dev/null
echo "PASS_ROOT_OWNED_STAGE_ROOT_CALLER_BASH"
python3 "$PY_HELPER" "$root_stage" >/dev/null
echo "PASS_ROOT_OWNED_STAGE_ROOT_CALLER_PYTHON"

foreign_stage="$tmp/parent-good/foreign-stage"
make_stage "$foreign_stage" 1001 755 1001 700 1001 644
setpriv --reuid=1001 --regid=1001 --clear-groups bash -c 'printf "FOREIGN_MUTATION\\n" >> "$1/var/oracle-stage.log"' _ "$foreign_stage"
grep -q FOREIGN_MUTATION "$foreign_stage/var/oracle-stage.log"
echo "PASS_FOREIGN_UID_MUTATED_STAGE_RECEIPT"
expect_bash_refuse "$foreign_stage" foreign-stage-owner
expect_python_refuse "$foreign_stage" foreign-stage-owner

foreign_var="$tmp/parent-good/foreign-var"
make_stage "$foreign_var" 1000 755 1001 700 1001 644
expect_bash_refuse "$foreign_var" foreign-var-owner
expect_python_refuse "$foreign_var" foreign-var-owner

foreign_file="$tmp/parent-good/foreign-file"
make_stage "$foreign_file" 1000 755 1000 700 1000 644
chown 1001:1001 "$foreign_file/var/oracle-stage.log"
expect_bash_refuse "$foreign_file" foreign-receipt-owner
expect_python_refuse "$foreign_file" foreign-receipt-owner

mkdir "$tmp/foreign-parent"; chown 1001:1001 "$tmp/foreign-parent"; chmod 755 "$tmp/foreign-parent"
foreign_parent_stage="$tmp/foreign-parent/stage"
make_stage "$foreign_parent_stage" 1000 755 1000 700 1000 644
expect_bash_refuse "$foreign_parent_stage" foreign-parent-owner
expect_python_refuse "$foreign_parent_stage" foreign-parent-owner

mkdir "$tmp/owned-writable-parent"; chown 1000:1000 "$tmp/owned-writable-parent"; chmod 775 "$tmp/owned-writable-parent"
owned_writable_stage="$tmp/owned-writable-parent/stage"
make_stage "$owned_writable_stage" 1000 755 1000 700 1000 644
expect_bash_refuse "$owned_writable_stage" caller-owned-writable-parent
expect_python_refuse "$owned_writable_stage" caller-owned-writable-parent

mkdir "$tmp/root-sticky-parent"; chmod 1777 "$tmp/root-sticky-parent"
sticky_stage="$tmp/root-sticky-parent/stage"
make_stage "$sticky_stage" 1000 755 1000 700 1000 644
bash_accepts "$sticky_stage"
echo "PASS_ROOT_STICKY_PARENT_STAGE"
python_accepts "$sticky_stage"
echo "PASS_ROOT_STICKY_PARENT_PYTHON"

writable_stage="$tmp/parent-good/writable-stage"
make_stage "$writable_stage" 1000 775 1000 700 1000 644
expect_bash_refuse "$writable_stage" group-writable-stage
expect_python_refuse "$writable_stage" group-writable-stage

writable_var="$tmp/parent-good/writable-var"
make_stage "$writable_var" 1000 755 1000 770 1000 644
expect_bash_refuse "$writable_var" group-writable-var
expect_python_refuse "$writable_var" group-writable-var

writable_file="$tmp/parent-good/writable-file"
make_stage "$writable_file" 1000 755 1000 700 1000 664
expect_bash_refuse "$writable_file" group-writable-receipt
expect_python_refuse "$writable_file" group-writable-receipt

actual="$tmp/parent-good/actual"
make_stage "$actual" 1000 755 1000 700 1000 644
ln -s "$actual" "$tmp/parent-good/stage-link"
expect_bash_refuse "$tmp/parent-good/stage-link" stage-symlink
expect_python_refuse "$tmp/parent-good/stage-link" stage-symlink

symlink_var="$tmp/parent-good/symlink-var"
mkdir "$symlink_var"
chown 1000:1000 "$symlink_var"; chmod 755 "$symlink_var"
ln -s "$actual/var" "$symlink_var/var"
expect_bash_refuse "$symlink_var" var-symlink
expect_python_refuse "$symlink_var" var-symlink

symlink_file="$tmp/parent-good/symlink-file"
make_stage "$symlink_file" 1000 755 1000 700 1000 644
rm "$symlink_file/var/oracle-stage.log"
ln -s "$actual/var/oracle-stage.log" "$symlink_file/var/oracle-stage.log"
expect_bash_refuse "$symlink_file" receipt-symlink
expect_python_refuse "$symlink_file" receipt-symlink

large="$tmp/parent-good/large"
make_stage "$large" 1000 755 1000 700 1000 644
truncate -s 4194305 "$large/var/oracle-stage.log"
expect_bash_refuse "$large" receipt-over-4MiB
expect_python_refuse "$large" receipt-over-4MiB

echo "RESULT=PASS_M01_STAGE_RECEIPT_TRUST_GUARD"
