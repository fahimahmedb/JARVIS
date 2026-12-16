#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
work=$(cd "$(dirname "$0")" && pwd)
created_home=0
if [[ ! -e /home/ubuntu ]]; then mkdir -p /home/ubuntu; chmod 755 /home/ubuntu; created_home=1; fi
scratch=$(mktemp -d /tmp/jarvis-stage-var-review.XXXXXXXX)
chmod 755 "$scratch"
repo="$scratch/repo"
STAGE=$(mktemp -d /home/ubuntu/jarvis-stage.XXXXXXXX)
TRUSTED=$(mktemp -d /home/ubuntu/jarvis-stage.XXXXXXXX)
cleanup() {
    rm -rf -- "$scratch" "$STAGE" "$TRUSTED"
    if [[ "$created_home" == 1 ]]; then rmdir /home/ubuntu; fi
}
trap cleanup EXIT

# Candidate local run-dir helper passes for the caller-owned repo/var.
mkdir -m 755 "$repo"
mkdir -m 700 "$repo/var"
chown -R 1000:1000 "$repo"
run_dir=$(setpriv --reuid=1000 --regid=1000 --clear-groups bash -c 'cd "$1"; source "$2"; prepare_run_dir var' _ "$repo" "$work/helper.sh")
printf 'LOCAL_HELPER_ACCEPTED caller_uid=1000 run_dir=%s\n' "$run_dir"

# Stage is a separate tree owned by UID 1001, readable and writable by that owner.
chmod 755 "$STAGE"
mkdir -m 755 "$STAGE/var"
chown 1001:1001 "$STAGE" "$STAGE/var"
setpriv --reuid=1001 --regid=1001 --clear-groups sh -c 'printf "SYNTHETIC-ONLY-STAGE-RECEIPT\\n" > "$1/var/oracle-stage.log"' _ "$STAGE"
chmod 644 "$STAGE/var/oracle-stage.log"

# Exact lexical path and directory checks from deploy/oracle_m01_repair.sh, as UID 1000.
setpriv --reuid=1000 --regid=1000 --clear-groups bash -c '
  STAGE="$1"
  [[ "$STAGE" =~ ^/home/ubuntu/jarvis-stage\.[A-Za-z0-9]+$ ]]
  test ! -L "$STAGE"
  test ! -L "$STAGE/var"
  test -d "$STAGE/var"
  printf "STAGE_PREFLIGHT_ACCEPTED caller_uid=%s stage_owner=%s var_owner=%s\\n" "$(id -u)" "$(stat -c "%u:%g" "$STAGE")" "$(stat -c "%u:%g" "$STAGE/var")"
' _ "$STAGE"

# Foreign owner changes the receipt after preflight; candidate Python read() consumes it.
setpriv --reuid=1001 --regid=1001 --clear-groups sh -c 'printf "SYNTHETIC-ONLY-FOREIGN-RECEIPT-UPDATED\\n" > "$1/var/oracle-stage.log"' _ "$STAGE"
chmod 644 "$STAGE/var/oracle-stage.log"
setpriv --reuid=1000 --regid=1000 --clear-groups python3 - "$STAGE" <<'PY'
import sys
from pathlib import Path
p=Path(sys.argv[1]) / "var"
def read(name):
    f=p/name
    if f.is_symlink() or not f.is_file() or f.stat().st_size>4*1024*1024:
        raise SystemExit("BLOCK_ORIGINAL_RECEIPT:"+name)
    return f.read_text()
value=read("oracle-stage.log")
assert value == "SYNTHETIC-ONLY-FOREIGN-RECEIPT-UPDATED\n"
print("READ_ACCEPTED=" + value.strip())
print("PASS_COUNTEREXAMPLE_FOREIGN_STAGE_RECEIPT_MUTATION")
PY

# Control: owner-matched private stage and var block UID 1001 mutation/replacement.
chmod 700 "$TRUSTED4"
kdir -m 700 "$TRUSTED4/var"
chown 1000:1000 "$TRUSTED" "$TRUSTED/var"
printf 'TRUSTED\n' > "$TRUSTED/var/oracle-stage.log"
chown 1000:1000 "$TRUSTED/var/oracle-stage.log"
if setpriv --reuid=1001 --regid=1001 --clear-groups sh -c 'printf "MUTATED\\n" > "$1/var/oracle-stage.log"' _ "$TRUSTED" 2>/dev/null; then
    printf 'FAIL_TRUSTED_STAGE_FILE_MODIFIED\n' >&2; exit 1
fi
if setpriv --reuid=1001 --regid=1001 --clear-groups mv -- "$TRUSTED/var" "$TRUSTED/var.saved" 2>/dev/null; then
    printf 'FAIL_TRUSTED_STAGE_VAR_REPLACED\n' >&2; exit 1
fi
test "$(cat "$TRUSTED/var/oracle-stage.log")"" = TRUSTED
irintf 'PASS_CONTROL_CALLER_OWNED_PRIVATE_STAGE\n'
printf 'RESULT=PASS_SCOPE_STAGE_VAR_FOREIGN_OWNER_AND_RECEIPT_MUTATION\n'
