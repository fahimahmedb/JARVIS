"""Four matched variants on one read-only WAL connection per synthetic graph."""
from pathlib import Path
import sys
import gc
import platform
import json
import sqlite3
import time
import tracemalloc
from statistics import median

sys.path.insert(0,str(Path(__file__).resolve().parent))
from opportunity import m03, variant
from board_trial import board


def case(mod, name):
    n = 4 if name == "tiny" else 14
    cards = tuple(mod.Card(f"dev-{i}", (f"dev-{i-1}",) if i and name == "chain" else (),
                           "todo" if i and name == "chain" else "ready", 1, 0 if name == "ties" else (5*i+2)%19-4,
                           None, True, True, False, f"witness-{i}") for i in range(n))
    forced = ("dev-3", "dev-8") if name == "required" else ()
    return mod.Frame("scope", "dev", "pin", "value/slot", cards, n+1, 0, 0, 1, 0, True, required=forced)


def profile(name):
    graph, ddl = m03()
    versions = {k:variant(k[0]=="1", k[1]=="1").board for k in ("00","01","11","10")}
    frames = {k:case(v,name) for k,v in versions.items()}
    pin = versions["00"].fingerprint(frames["00"])
    wall, cpu, peak = [], [], []
    reps = {"tiny":32,"chain":8}.get(name,1)
    with board(frames["00"], ddl) as (conn,_):
        def run(k):
            return versions[k].review(conn, graph, frames[k], expected=pin, attest=lambda s:s, evidence={})
        ref = run("00")
        if ref["status"] != "DEV_ADVICE":
            raise ValueError(ref)
        keys = list(versions)
        for k in keys:
            if json.dumps(run(k)) != json.dumps(ref):
                raise ValueError(f"{name} {k} parity")
        for i in range(8):
            order = keys[i%4:] + keys[:i%4]
            w, c = {}, {}
            for k in (order if i<4 else order[::-1]):
                gc.collect()
                t0, c0 = time.perf_counter_ns(), time.process_time_ns()
                for _ in range(reps):
                    actual = run(k)
                w[k], c[k] = (time.perf_counter_ns()-t0)/reps, (time.process_time_ns()-c0)/reps
                if json.dumps(actual) != json.dumps(ref):
                    raise ValueError("answer drift")
            wall.append(w)
            cpu.append(c)
        for i in range(2):
            p = {}
            for k in (keys if i == 0 else keys[::-1]):
                gc.collect()
                tracemalloc.start()
                try:
                    actual = run(k)
                    p[k] = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                if actual != ref:
                    raise ValueError("trace result")
            peak.append(p)
    summary = {k:dict(wall_ns=median(w[k] for w in wall),
                      cpu_ns=median(c[k] for c in cpu),peak_bytes=max(p[k] for p in peak),
                      faster_than_00=sum(w[k]<w["00"] for w in wall)) for k in keys}
    return dict(name=name, identical=True, reps=reps, wall_ns=wall, cpu_ns=cpu,
                python_peak_bytes=peak, summary=summary)


if __name__=="__main__":
    print(json.dumps(dict(python=platform.python_version(), arch=platform.machine(),
                          sqlite=sqlite3.sqlite_version, synthetic=True, model=False,
                          factors=["R09 rank","share states"], profiles=[
                              profile(n) for n in ("tiny","chain","dense","ties","required")
                          ]),indent=2))
