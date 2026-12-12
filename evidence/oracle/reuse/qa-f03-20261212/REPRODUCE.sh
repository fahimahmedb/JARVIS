#!/usr/bin/env bash
# No network, no installation, no mutation of the given source checkouts.
# Run on local Mac with the already available pinned Git objects.
set -euo pipefail
umask 077
HERE="$(cd "$(dirname "$0")" && pwd -P)"
HERMES="$(cd "$1" && pwd -P)"
JARVIS="$(cd "$2" && pwd -P)"
PYTHON=/usr/local/bin/python3
test "$(uname -s)" = Darwin
test -x /usr/bin/sandbox-exec
"$PYTHON" -B -c 'import sys,sqlite3; assert sys.version_info[:3]==(3,13,7) and sqlite3.sqlite_version=="3.50.4", "different environment: reassess journal mode and Python first"'
D="$(mktemp -d /private/tmp/jarvis-qa-f03-replay.XXXXXXXX)"
echo "QA_SCRATCH=$D"
mkdir -p "$D/src" "$D/pins" "$D/out" "$D/legacy-src/hermes_cli" "$D/home"
"$PYTHON" -B - "$HERE" "$HERMES" "$JARVIS" "$D" <<'PY'
import hashlib,json,subprocess,sys
from pathlib import Path
here,hermes,jarvis,d=map(Path,sys.argv[1:])
pins=json.loads((here/"SOURCE_PINS.json").read_text())
def git(repo,*args):return subprocess.check_output(["git","-C",str(repo),*args])
def blob(raw):return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
for p,expected in pins["original_blobs"].items():
    raw=git(hermes,"show",pins["hermes_release"]+":"+p);assert blob(raw)==expected,p
    dst=d/"src"/p;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(raw)
    if p in ("hermes_cli/kanban_db_connect.py","hermes_cli/kanban_pr_acceptance_store.py"):
        (d/"legacy-src"/p).write_bytes(raw)
for p,v in pins["patches"].items():
    raw=git(jarvis,"show",pins["jarvis_candidate"]+":evidence/oracle/reuse/builder-guards-20261212/"+p)
    assert blob(raw)==v["blob"] and hashlib.sha256(raw).hexdigest()==v["sha256"],p
    (d/"pins"/p).write_bytes(raw)
subprocess.run(["git","init","-q",str(d/"src")],check=True)
for p in ("02_store.patch","01_graph.patch"):
    for args in (["--check"],[]):
        subprocess.run(["git","-C",str(d/"src"),"apply",*args,str(d/"pins"/p)],check=True)
for p,expected in pins["patched_blobs"].items():assert blob((d/"src"/p).read_bytes())==expected,p
for f in ("qa_native.py","qa_store.py","qa_fanout.py","qa_restart_mutation.py","inspect_sqlite.py"):
    (d/"out"/f).write_bytes((here/f).read_bytes())
print("PASS_EXACT_APPLY")
PY
cat > "$D/out/sandbox.sb" <<EOF
(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath "$D"))
EOF
export HOME="$D/home" HERMES_HOME="$D/home/.hermes" PYTHONDONTWRITEBYTECODE=1
cd "$D"
for test in qa_store qa_fanout qa_restart_mutation; do
    /usr/bin/sandbox-exec -f out/sandbox.sb "$PYTHON" -B "out/$test.py" 2>&1 | tee "out/$test.log"
done
/usr/bin/sandbox-exec -f out/sandbox.sb "$PYTHON" -B out/inspect_sqlite.py > out/sqlite-evidence.json
"$PYTHON" -B -c 'import json; d=json.load(open("out/sqlite-evidence.json")); print(d["verdict"],d["databases"])'
echo "PASS_REPRODUCED_SCOPED_QA"
