"""DEV only: demonstrate that the pinned M03 worker needs no live submitting terminal.

Uses a new temporary Store and a vocabulary-bounded, local SHA-256 job. No service is
installed, no published task is submitted and no model, external network or real
document is touched. A parent exit is not evidence of surviving a host reboot.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from jarvis.core import Store, canonical, digest

PROJECT = "DevClosureProof"
INPUT_NAME = "detached-fixture.txt"
INPUT = b"synthetic detached service exercise; no live mission\n"
EXPECTED = hashlib.sha256(INPUT).hexdigest()

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def fresh_state(root):
    require(root.resolve() == root and root.parent == Path(tempfile.gettempdir()).resolve()
            and root.name.startswith("jarvis-dev-terminal-") and root.stat().st_uid == os.geteuid()
            and root.stat().st_mode & 0o077 == 0, "private temporary directory required")
    require((root/"fixture.marker").read_text(encoding="ascii") == "JARVIS-M01-DETACH-DEV/1", "fixture marker required")
    cache = root/"fixtures"
    db = root/"task.sqlite"
    require(cache.is_dir() and not cache.is_symlink() and db.is_file() and not db.is_symlink(), "invalid temporary state")
    return db, cache

def producer(root):
    db, cache = fresh_state(root)
    with Store(db, cache) as store:
        task = store.submit(PROJECT, op="sha256", name=INPUT_NAME, expected=EXPECTED,
                            source_sha=EXPECTED, label="synthetic detachment proof",
                            priority=1, capability="local")
    with (root/"worker.log").open("xb") as log:
        proc = subprocess.Popen([sys.executable, "-B", __file__, "--worker", str(root)],
                                start_new_session=True, stdin=subprocess.DEVNULL,
                                stdout=log, stderr=subprocess.STDOUT, close_fds=True)
    print(canonical(dict(launcher_pid=os.getpid(), worker_pid=proc.pid, task=task)))

def worker(root):
    from jarvis.daemon import serve
    db, cache = fresh_state(root)
    deadline = time.monotonic() + 10
    while not (root/"producer-exited").exists():
        require(time.monotonic() < deadline, "observer did not confirm producer exit")
        time.sleep(0.05)
    result = serve(db, cache, 0.1, 1, 1)
    tmp = root/"worker-exited.partial"
    tmp.write_text(canonical(result), encoding="utf-8")
    tmp.replace(root/"worker-exited.json")

def run():
    with tempfile.TemporaryDirectory(prefix="jarvis-dev-terminal-") as directory:
        root = Path(directory).resolve()
        cache = root/"fixtures"
        cache.mkdir(mode=0o700)
        (root/"fixture.marker").write_text("JARVIS-M01-DETACH-DEV/1", encoding="ascii")
        db = root/"task.sqlite"
        (cache/INPUT_NAME).write_bytes(INPUT)
        with Store(db, cache, create=True):
            pass
        detached = subprocess.run([sys.executable, "-B", __file__, "--producer", str(root)],
                                  check=True, capture_output=True, timeout=10)
        submitted = json.loads(detached.stdout)
        require(submitted["task"]["status"] == "PENDING", "synthetic input was not accepted")
        worker_pid = submitted["worker_pid"]
        require(worker_pid != submitted["launcher_pid"] and os.getsid(worker_pid) == worker_pid,
                "worker not in an independent session")
        with Store(db, cache) as store:
            snap = store.status()
            require(len(snap["tasks"]) == 1 and not snap["receipts"] and snap["tasks"][0]["attempts"] == 0,
                    "worker completed before producer exit")
        (root/"producer-exited").write_text("confirmed", encoding="ascii")
        final = root/"worker-exited.json"
        deadline = time.monotonic()+8
        while not final.is_file():
            require(time.monotonic() < deadline, "no terminal disposition from bounded worker")
            time.sleep(0.05)
        outcome = json.loads(final.read_text())
        require(outcome["verified"] == 1 and outcome["last_result"] == "DONE_VERIFIED", "unexpected worker result")
        with Store(db, cache) as store:
            state = store.status()
        task, = state["tasks"]
        receipt, = state["receipts"]
        evidence = json.loads(receipt["evidence"])
        require(task["id"] == receipt["task_id"] == submitted["task"]["task_id"] and task["attempts"] == 1 and task["generation"] == receipt["generation"]
                and evidence["result"] == EXPECTED and evidence["source_sha256"] == EXPECTED,
                "queue proof not linked to the exact submitted input")
        report = {"scope": "local runtime process lifecycle on a synthetic Store",
                  "test_source_sha256": EXPECTED, "verification": "DONE_VERIFIED", "completed_receipts": 1,
                  "producer_exited_before_receipt": True, "worker_had_independent_session": True,
                  "scheduler_observed_own_bounded_exit": outcome["phase"] == "EXITED",
                  "fresh_store": True, "host_reboot_tested": False, "system_service_installed": False,
                  "real_mission_submitted": False, "model_used": False}
        report["sha256"] = digest(canonical(report).encode())
        return report

if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(canonical(run()))
    elif len(sys.argv) == 3 and sys.argv[1] == "--producer":
        producer(Path(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]))
    else:
        raise SystemExit("use without arguments for a new disposable proof")
