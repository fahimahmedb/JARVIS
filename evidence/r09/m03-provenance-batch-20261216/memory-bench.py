"""R09 follow-up: constructor provenance validation peak Python allocation."""
import gc
import json
import os
import platform
import sqlite3
import tempfile
import tracemalloc
from pathlib import Path

HERE=Path(__file__).resolve().parent
ns={"__file__":str(HERE/"bench.py"),"__name__":"bench_import"}
exec(compile((HERE/"bench.py").read_text(),"bench.py","exec"),ns)

results=[]
with tempfile.TemporaryDirectory(prefix="r09-constructor-memory-") as temp:
    for n in (1,10,100,500,1000):
        db=ns["create_db"](Path(temp)/f"{n}.sqlite",n)
        peaks={}
        for label,fn in (("baseline",ns["constructor_baseline"]),
                         ("batch",ns["constructor_batch"])):
            gc.collect()
            tracemalloc.start()
            fn(db)
            _,peak=tracemalloc.get_traced_memory()
            tracemalloc.stop()
            peaks[label]=peak
        results.append({"tasks":n,"baseline_peak_bytes":peaks["baseline"],
                        "batch_peak_bytes":peaks["batch"],
                        "delta_bytes":peaks["batch"]-peaks["baseline"],
                        "ratio":round(peaks["batch"]/max(peaks["baseline"],1),2)})
        db.close()

out={"python":__import__("sys").version.split()[0],"sqlite":sqlite3.sqlite_version,
     "platform":platform.platform(),"source_core_blob":ns["CORE_BLOB"],
     "source_pilot_blob":ns["PILOT_BLOB"],"measurement":"tracemalloc peak Python allocations, constructor provenance-validation subphase only",
     "results":results,
     "decision":"PARK constructor batching; retain candidate evaluation only for Workspace.status",
     "limits":["source-slice harness, not full Store.__init__ package runtime",
               "synthetic tasks/events; no product DB or project",
               "tracemalloc is not RSS"]}
(HERE/"MEMORY.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
lines=[f"ENV python={out['python']} sqlite={out['sqlite']} platform={out['platform']}",
       "MEASURE=tracemalloc peak bytes; constructor provenance-validation subphase only"]
for r in results:
    lines.append(f"TASKS={r['tasks']} BASELINE={r['baseline_peak_bytes']}B BATCH={r['batch_peak_bytes']}B DELTA={r['delta_bytes']}B RATIO={r['ratio']}x")
lines.extend(["PARK_CONSTRUCTOR_BATCHING=1", "KEEP_CANDIDATE_SCOPE=Workspace.status_ONLY", "REAL_PROJECT=NOT_ACCESSED ORACLE=NOT_ACCESSED MODEL=NOT_ACCESSED"])
(HERE/"memory-terminal.log").write_text("\n".join(lines)+"\n")
print("\n".join(lines))
