"""Observe the actual pinned test scheduler before and after a harmless queue receipt."""
from pathlib import Path
import hashlib, json, os, signal, subprocess, sys, tempfile, time
from jarvis.core import Store, canonical
from worker_heartbeat import observe_worker

def run():
    with tempfile.TemporaryDirectory(prefix="jarvis-dev-heartbeat-") as name:
        d=Path(name); db=d/"state.sqlite"; inputs=d/"inputs";inputs.mkdir(mode=0o700)
        with Store(db,inputs,create=True):
            pass
        argv=[sys.executable,"-B","-c","import sys;from pathlib import Path;from jarvis.daemon import serve;"
              "serve(Path(sys.argv[1]),Path(sys.argv[2]),0.1,1,80)",str(db),str(inputs)]
        with (d/"worker.log").open("xb") as log:
            p=subprocess.Popen(argv,start_new_session=True,stdin=subprocess.DEVNULL,stdout=log,stderr=log,close_fds=True)
            heartbeat=db.with_suffix(".scheduler.json")
            def wait(predicate, seconds=4):
                stop=time.monotonic()+seconds
                while time.monotonic()<stop:
                    if heartbeat.is_file():
                        snap=json.loads(heartbeat.read_text())
                        if predicate(snap):
                            return snap
                    time.sleep(0.03)
                raise RuntimeError("no synthetic worker observation in time")
            try:
                first=wait(lambda s:s["phase"]=="WAITING" and s["last_result"]=="IDLE_NO_ADMISSIBLE_WORK")
                def view(s, now=None, pid=None):
                    return observe_worker(s,expected_instance=first["instance"],expected_pid=p.pid if pid is None else pid,
                                          expected_process_alive=p.poll() is None,observed_at=time.time() if now is None else now)
                idle=view(first)
                assert idle["availability"]=="OBSERVED_ACTIVE" and idle["worker_local_completions"]==0
                assert idle["task_resume"]==idle["task_delivery"]=="NOT_ESTABLISHED"
                assert view(first, now=first["observed_at"]+60)["availability"]=="UNKNOWN"
                assert view(first, pid=p.pid+1)["availability"]=="UNKNOWN"
                content=b"synthetic heartbeat check as distinct from the user delivery\n"
                (inputs/"heartbeat.txt").write_bytes(content)
                sha=hashlib.sha256(content).hexdigest()
                with Store(db,inputs) as store:
                    task=store.submit("HeartbeatDEV",op="sha256",name="heartbeat.txt",expected=sha,source_sha=sha)
                second=wait(lambda s:s["phase"]=="WAITING" and s["verified"]==1)
                post=view(second)
                assert post["availability"]=="OBSERVED_ACTIVE" and post["worker_local_completions"]==1
                assert post["task_resume"]==post["task_delivery"]=="NOT_ESTABLISHED"
                with Store(db,inputs) as store:
                    row,=store.status()["receipts"]
                    assert row["task_id"]==task["task_id"] and json.loads(row["evidence"])["result"]==sha
                    store.stop()
                p.wait(timeout=4)
                assert p.returncode==0
                final=wait(lambda s:s["phase"]=="EXITED")
                stopped=view(final)
                assert stopped["availability"]=="STOPPED"
                assert stopped["task_delivery"]=="NOT_ESTABLISHED"
                print(canonical(dict(scope="synthetic receipt and actual local scheduler heartbeat only",
                                     before_receipt=idle, after_receipt=post, after_stop=stopped,
                                     refused_stale_and_wrong_pid=True, exact_local_receipts=1,
                                     no_production_or_phone_reception=True)))
            finally:
                if p.poll() is None:
                    p.terminate()
                    try: p.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        p.kill()
                        p.wait(timeout=3)

if __name__=="__main__":
    run()
