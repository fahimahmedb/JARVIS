"""Isolated D01 DEV cost including opening and closing a fresh controller connection."""
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(x) for x in (HERE, HERE / "tests", HERE.parent / "phase2", HERE.parent)]
from statistics import median
import tempfile
import json
import platform
import sqlite3
import time
from astra3.turn import review
from turn_fixture import REF, ROWS, WIRE, FEEDBACK, LocalTransaction, create, observation


def run():
    measurements = []
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(32):
            path = Path(tmp) / str(i)
            obs = observation(attempt=f"case-{i}")
            create(path, obs)
            start, cpu = time.perf_counter_ns(), time.process_time_ns()
            reply = review(WIRE, obs, previous=None, allowed=True, dispatched=0, room=True,
                           rows=ROWS, budget=3, version="v2", reference=REF, projection=FEEDBACK,
                           transaction=lambda: LocalTransaction(path))
            measurements.append([time.perf_counter_ns() - start, time.process_time_ns() - cpu])
            if reply["status"] != "REVISE":
                raise RuntimeError("unexpected failure")
    return dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                arch=platform.machine(), synthetic=True, model=False,
                median_wall_cpu_ns=list(map(median, zip(*measurements))),
                wall_cpu_ns=measurements)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
