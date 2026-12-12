"""Bounded local scheduler. No provider, network or system-service installation."""
from __future__ import annotations
import argparse
import fcntl
import json
import os
import signal
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from .core import Store, Refusal
from .__main__ import dbpath, FIXTURES

def write_status(path: Path, data: dict):
    fd, name = tempfile.mkstemp(prefix=".heartbeat-", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as out:
            json.dump(data, out, sort_keys=True)
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def serve(path: Path, fixtures: Path, interval: float, batch: int, max_wakes: int | None, *, step=None, stop_on_admission_refusal=False):
    if not 0.1 <= interval <= 3600 or not 1 <= batch <= 20 or (max_wakes is not None and not 1 <= max_wakes <= 10000):
        raise Refusal("SCHEDULER_BOUNDS")
    if not path.is_file() or path.is_symlink():
        raise Refusal("DATABASE_NOT_AVAILABLE")
    lock_path = path.with_suffix(".scheduler.lock")
    status_path = path.with_suffix(".scheduler.json")
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Refusal("SCHEDULER_ALREADY_RUNNING") from exc
        halt = threading.Event()
        previous = {}
        for sig in (signal.SIGTERM, signal.SIGINT):
            previous[sig] = signal.signal(sig, lambda *_: halt.set())
        state = {"instance": uuid.uuid4().hex, "pid": os.getpid(), "wake": 0, "verified": 0, "blocked": 0,
                 "last_result": None, "phase": "STARTING", "reason": None}
        def publish(phase, reason=None):
            state.update(phase=phase, reason=reason, observed_at=time.time())
            write_status(status_path, state)
        try:
            publish("STARTING")
            while not halt.is_set():
                state["wake"] += 1
                publish("RUNNING")
                with Store(path, fixtures) as store:
                    for _ in range(batch):
                        if halt.is_set():
                            break
                        # STOP is checked in Store.claim, under the reservation transaction.
                        if step is None:
                            result = store.run_once(owner="scheduler-"+state["instance"][:16])
                        else:
                            cycle = step(store)
                            state["last_admission"] = cycle["admission"]
                            result = cycle["execution"]
                            admission=cycle["admission"]
                            if stop_on_admission_refusal and admission.get("reason")=="MODEL_PROPOSAL_REFUSED":
                                state["last_result"]="BLOCK"
                                state["blocked"]+=1
                                publish("EXITED","MODEL_PROPOSAL_REFUSED")
                                return state
                            if stop_on_admission_refusal and admission.get("status")=="PARK":
                                state["last_result"]="PARK"
                                publish("EXITED","MODEL_ABSTAINED")
                                return state
                        state["last_result"] = result["status"]
                        if result["status"] == "DONE_VERIFIED":
                            state["verified"] += 1
                        elif result["status"] == "BLOCK":
                            state["blocked"] += 1
                        elif result["status"] == "STOP":
                            publish("EXITED", "GLOBAL_STOP")
                            return state
                        elif result["status"] == "IDLE_NO_ADMISSIBLE_WORK":
                            break
                if max_wakes is not None and state["wake"] >= max_wakes:
                    publish("EXITED", "WAKE_LIMIT")
                    return state
                publish("WAITING")
                halt.wait(interval)
            publish("EXITED", "SIGNAL")
            return state
        except Exception as exc:
            publish("ERROR", type(exc).__name__)
            raise
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
    finally:
        os.close(fd)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", default="state.sqlite")
    p.add_argument("--interval", type=float, default=5)
    p.add_argument("--batch", type=int, default=4)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--max-wakes", type=int, default=10)
    group.add_argument("--forever", action="store_true")
    args = p.parse_args()
    try:
        state = serve(dbpath(args.db), FIXTURES, args.interval, args.batch, None if args.forever else args.max_wakes)
        print(json.dumps(state, sort_keys=True))
        return 0
    except (Refusal, OSError, sqlite3.Error, ValueError) as exc:
        print(json.dumps({"status":"BLOCK","reason":str(exc)}), file=sys.stderr)
        return 2
if __name__ == "__main__":
    sys.exit(main())
