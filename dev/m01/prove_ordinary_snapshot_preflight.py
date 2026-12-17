"""Old ordinary package on new disposable directories, no service installation."""
from contextlib import closing
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

from ordinary_snapshot_preflight import preflight
def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def build_rehearsal():
    root = Path(__file__).resolve().parent
    spec = importlib.util.spec_from_file_location("builder", root/"deploy/ordinary/build_package.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    old = root/"base/core-old.py"
    require(hashlib.sha1(b"blob "+str(old.stat().st_size).encode()+b"\0"+old.read_bytes()).hexdigest() ==
            "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601", "wrong predecessor core")
    with tempfile.TemporaryDirectory(prefix="m01-legacy-two-checks-dev-") as home:
        d=Path(home).resolve()
        b.stage(d/"package")
        release=d/"package"/b.DATA_NAME
        (release/"core.py").write_bytes(old.read_bytes())
        state=d/"state"
        state.mkdir(mode=0o700)
        def run(*args):
            result=subprocess.run([sys.executable,"-IBS",str(release/"ordinary.py"),"--state",str(state),*args],
                                  check=True,capture_output=True,text=True,timeout=10)
            return json.loads(result.stdout)
        def snapshot(name):
            target=d/(name+".sqlite")
            with closing(sqlite3.connect(state/"queue.sqlite")) as src, closing(sqlite3.connect(target)) as dst:
                src.backup(dst)
            return target
        def measured(name):
            path=snapshot(name)
            old=path.read_bytes()
            report=preflight(path,hashlib.sha256(old).hexdigest())
            require(old==path.read_bytes() and report["database_written"] is False
                    and report["install_or_restore_authorized"] is False, "snapshot check wrote or promoted")
            return report
        run("init")
        require(run("wake")["status"]=="DONE_VERIFIED","failed installation fixture")
        run("stop")
        clean=measured("clean")
        require(clean["status"]=="NO_RETAINED_SIGNAL","unexpected clean snapshot result")
        require(preflight(snapshot("bad-pin"),"0"*64)["reason"]=="SNAPSHOT_SHA256_MISMATCH","wrong pin accepted")
        run("resume")
        input_file=state/"inputs"/"old-attempt.txt"
        data=b"synthetic old adapter ambiguity"
        input_file.write_bytes(data); input_file.chmod(0o600)
        sha=hashlib.sha256(data).hexdigest()
        task=run("submit","sha256",input_file.name,sha,sha)["task_id"]
        legacy_claim='''import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from core import Store
d=Path(sys.argv[2])
with Store(d/"queue.sqlite",d/"inputs") as store:
    print(json.dumps(store.claim("old-worker",seconds=30,available=("local",),
        allowed_projects=("jarvis-ordinary-local",))))
'''
        lease=json.loads(subprocess.run([sys.executable,"-IBS","-c",legacy_claim,str(release),str(state)],
                          check=True,capture_output=True,text=True,timeout=10).stdout)
        require(lease["id"]==task,"incorrect old-core lease")
        run("stop")
        retained=measured("old-marker")
        require(retained["status"]=="BLOCK" and retained["retained_legacy_markers"]==1
                and retained["reacquired_after_stop"]==0,"retained marker not identified")
        # On this fixture only: intentionally reproduce the old worker's replay
        # to create the more difficult snapshot whose marker no longer exists.
        run("resume")
        replay=run("wake")
        require(replay["status"]=="DONE_VERIFIED" and replay["task_id"]==task and replay["attempt"]==2,
                "old worker failed to expose the known fixture edge")
        live=measured("live-copy-not-admitted")
        require(live["reason"]=="DURABLE_STOP_REQUIRED","running snapshot not rejected")
        run("stop")
        erased=measured("marker-erased")
        require(erased["status"]=="BLOCK" and erased["retained_legacy_markers"]==0
                and erased["reacquired_after_stop"]==1,"lost marker made replay evidence invisible")
        return {"scope":"synthetic old ordinary package state only", "clean":clean,"retained_marker":retained,
                "marker_erased":erased,"running_copy":live,"wrong_pin_refused":True,
                "no_install":True,"no_real_state":True}

if __name__=="__main__":
    print(json.dumps(build_rehearsal(),sort_keys=True))
