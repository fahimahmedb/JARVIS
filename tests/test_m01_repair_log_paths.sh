#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_PATH=${1:-deploy/oracle_m01_repair.sh}
bash -n "$SCRIPT_PATH"
source <(sed -n '/^require_private_dir()/,/^}/p; /^prepare_run_dir()/,/^}/p' "$SCRIPT_PATH")

tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT

# A missing base is created, and each run receives a fresh private directory.
normal="$tmp/new-var"
run_dir=$(prepare_run_dir "$normal")
[[ -d "$run_dir" && ! -L "$run_dir" ]]
[[ "$run_dir" == "$normal"/oracle-m01r.* ]]
[[ "$(stat -c '%a' "$run_dir")" == "700" ]]
printf 'synthetic-only\n' | tee "$run_dir/oracle-m01r-stage.log" >/dev/null
[[ "$(cat "$run_dir/oracle-m01r-stage.log")" == "synthetic-only" ]]
second_run_dir=$(prepare_run_dir "$normal")
[[ "$second_run_dir" != "$run_dir" && -d "$second_run_dir" && ! -L "$second_run_dir" ]]
printf 'PASS_NEW_BASE_PRIVATE_RUN_DIR_AND_UNIQUE_RUNS\n'

# Existing bases writable by group/others are refused; non-writable 0755 is allowed.
for mode in 0770 0777 1777; do
    writable="$tmp/writable-$mode"
    mkdir "$writable"
    chmod "$mode" "$writable"
    if run_dir=$(prepare_run_dir "$writable" 2>/dev/null); then
        echo "FAIL_WRITABLE_BASE_ACCEPTED=$mode" >&2
        exit 1
    fi
    printf 'PASS_WRITABLE_BASE_REFUSED=%s\n' "$mode"
done
readable="$tmp/readable-base"
mkdir "$readable"
chmod 0755 "$readable"
readable_run=$(prepare_run_dir "$readable")
[[ -d "$readable_run" && "$(stat -c '%a' "$readable_run")" == 700 ]]
printf 'PASS_READABLE_NONWRITABLE_BASE_ACCEPTED\n'

# The stage directory and its var input directory are checked independently.
stage="$tmp/stage"
mkdir -p "$stage/var"
chmod 0777 "$stage"
if require_private_dir "$stage" 2>/dev/null; then
    echo "FAIL_STAGE_PARENT_WRITABLE_ACCEPTED" >&2
    exit 1
fi
chmod 0700 "$stage"
chmod 0777 "$stage/var"
if require_private_dir "$stage/var" 2>/dev/null; then
    echo "FAIL_STAGE_VAR_WRITABLE_ACCEPTED" >&2
    exit 1
fi
printf 'PASS_STAGE_AND_STAGE_VAR_WRITABLE_REFUSED\n'

# An existing directory symlink is rejected before a run directory is created.
outside="$tmp/outside"
mkdir "$outside"
printf 'sentinel\n' > "$outside/sentinel"
ln -s "$outside" "$tmp/var-link"
if run_dir=$(prepare_run_dir "$tmp/var-link" 2>/dev/null); then
    echo "FAIL_SYMLINK_BASE_ACCEPTED" >&2
    exit 1
fi
[[ -z "$(find "$outside" -mindepth 1 -maxdepth 1 -name 'oracle-m01r.*' -print -quit)" ]]
[[ "$(cat "$outside/sentinel")" == "sentinel" ]]
printf 'PASS_SYMLINK_BASE_REFUSED\n'

# A dangling symlink is also refused without creating its target.
ln -s "$tmp/missing-target" "$tmp/dangling"
if run_dir=$(prepare_run_dir "$tmp/dangling" 2>/dev/null); then
    echo "FAIL_DANGLING_SYMLINK_ACCEPTED" >&2
    exit 1
fi
[[ ! -e "$tmp/missing-target" ]]
printf 'PASS_DANGLING_SYMLINK_REFUSED\n'

# A non-directory base is refused.
touch "$tmp/not-a-directory"
if run_dir=$(prepare_run_dir "$tmp/not-a-directory" 2>/dev/null); then
    echo "FAIL_NON_DIRECTORY_ACCEPTED" >&2
    exit 1
fi
printf 'PASS_NON_DIRECTORY_REFUSED\n'

# A pre-existing log symlink in a real base is bypassed by the fresh run directory.
real_var="$tmp/real-var"
mkdir "$real_var"
ln -s "$outside/sentinel" "$real_var/oracle-m01r-stage.log"
run_dir=$(prepare_run_dir "$real_var")
printf 'new-run-only\n' | tee "$run_dir/oracle-m01r-stage.log" >/dev/null
[[ "$(cat "$outside/sentinel")" == "sentinel" ]]
[[ "$(cat "$run_dir/oracle-m01r-stage.log")" == "new-run-only" ]]
printf 'PASS_PREEXISTING_LOG_SYMLINK_NOT_FOLLOWED\n'
