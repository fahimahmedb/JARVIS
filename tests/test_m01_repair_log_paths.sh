#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_PATH=${1:-deploy/oracle_m01_repair.sh}
bash -n "$SCRIPT_PATH"
source <(sed -n '/^directory_is_not_writable_by_others()/,/^}/p; /^prepare_run_dir()/,/^}/p' "$SCRIPT_PATH")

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

# A group/world-writable base can be modified by another UID; refuse before creating a run.
unsafe_base="$tmp/unsafe-base"
mkdir -m 700 "$unsafe_base"
chmod 0777 "$unsafe_base"
if run_dir=$(prepare_run_dir "$unsafe_base" 2>/dev/null); then
    echo "FAIL_GROUP_WORLD_WRITABLE_BASE_ACCEPTED" >&2
    exit 1
fi
[[ -z "$(find "$unsafe_base" -mindepth 1 -maxdepth 1 -name 'oracle-m01r.*' -print -quit)" ]]
printf 'PASS_GROUP_WORLD_WRITABLE_BASE_REFUSED\n'

# A private base is still unsafe if its immediate parent allows another UID to replace it.
unsafe_parent="$tmp/unsafe-parent"
mkdir -m 700 "$unsafe_parent"
chmod 0777 "$unsafe_parent"
unsafe_child="$unsafe_parent/private-base"
mkdir -m 700 "$unsafe_child"
if run_dir=$(prepare_run_dir "$unsafe_child" 2>/dev/null); then
    echo "FAIL_GROUP_WORLD_WRITABLE_PARENT_ACCEPTED" >&2
    exit 1
fi
[[ -z "$(find "$unsafe_child" -mindepth 1 -maxdepth 1 -name 'oracle-m01r.*' -print -quit)" ]]
printf 'PASS_GROUP_WORLD_WRITABLE_PARENT_REFUSED\n'

# A group-writable parent (0770) is also replaceable by another UID in the shared group.
group_parent="$tmp/group-parent"
mkdir -m 700 "$group_parent"
chmod 0770 "$group_parent"
group_child="$group_parent/private-base"
mkdir -m 700 "$group_child"
if run_dir=$(prepare_run_dir "$group_child" 2>/dev/null); then
    echo "FAIL_GROUP_WRITABLE_PARENT_ACCEPTED" >&2
    exit 1
fi
[[ -z "$(find "$group_child" -mindepth 1 -maxdepth 1 -name 'oracle-m01r.*' -print -quit)" ]]
printf 'PASS_GROUP_WRITABLE_PARENT_REFUSED\n'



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
