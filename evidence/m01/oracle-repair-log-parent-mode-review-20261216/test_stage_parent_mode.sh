#!/usr/bin/env bash
set -Eeuo pipefail
work=$(mktemp -d /tmp/jarvis-m01-stage-fixture.XXXXXX)
trap 'rm -rf -- "$work"' EXIT

# Exact path predicates and read() conditions copied from candidate source blob 298ec2175a0d3b7aa926d9f57f80079af1cca40c.
stage="$work/jarvis-stage.SCRATCH"
mkdir -p "$stage/var"
chmod 0777 "$stage" "$stage/var"
printf 'synthetic-only\n' > "$stage/var/oracle-stage.log"
[[ ! -L "$stage" ]]
[[ ! -L "$stage/var" ]]
[[ -d "$stage/var" ]]
[[ "$(stat -c '%a' "$stage")" == 777 ]]
[[ "$(stat -c '%a' "$stage/var")" == 777 ]]
echo 'FINDING_STAGE_PARENT_WRITABLE_ACCEPTED=REPRODUCED'
python3 - "$stage" <<'PY'
import sys
from pathlib import Path
p=Path(sys.argv[1])/"var"
f=p/"oracle-stage.log"
if f.is_symlink() or not f.is_file() or f.stat().st_size>4*1024*1024:
    raise SystemExit("BLOCK_ORIGINAL_RECEIPT:oracle-stage.log")
assert f.read_text()=="synthetic-only\n"
print("FINDING_STAGE_RECEIPT_READ_ACCEPTED=REPRODUCED")
PY

# Scratch-only proposed guard, tested separately on both stage and stage/var.
require_private_dir() {
    local dir=$1 owner mode
    [[ ! -L "$dir" && -d "$dir" ]] || return 2
    read -r owner mode < <(stat -c '%u %a' -- "$dir") || return 2
    [[ "$owner" == "$EUID" ]] || return 2
    (( (8#$mode & 8#022) == 0 )) || return 2
}
for target in stage var; do
    base="$work/guard-$target"
    mkdir -p "$base"
    chmod 0777 "$base"
    if require_private_dir "$base"; then
        echo "FAIL_WRITABLE_${target^^}_ACCEPTED" >&2
        exit 1
    fi
    echo "PASS_WRITABLE_${target^^}_REFUSED"
done
safe="$work/safe-stage"
mkdir -p "$safe/var"
chmod 0755 "$safe"
chmod 0700 "$safe/var"
require_private_dir "$safe"
require_private_dir "$safe/var"
echo 'PASS_SAFE_STAGE_AND_VAR_ACCEPTED'
