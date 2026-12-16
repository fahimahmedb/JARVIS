"""R09 paired three-arm constructor benchmark: streaming, mapping batch, SQL join."""
import gc,hashlib,json,math,os,platform,sqlite3,statistics,sys,tempfile,time,tracemalloc
from pathlib import Path
HERE=Path(__file__).resolve().parent
ns={"__file__":str(HERE/"bench.py"),"__name__":"bench_import"}
exec(compile((HERE/"bench.py").read_text(),"bench.py","exec"),ns)
join_ns={}
exec(compile((HERE/"constructor-join.py").read_text(),"constructor-join.py","exec"),join_ns)

def join_fn(db): join_ns["validate_all_provenance_join"](db,ns["parse_detail"],ns["Refusal"])
funcs={"baseline":ns["constructor_baseline"],"mapping":ns["constructor_batch"],"join":join_fn}

def count(fn,db):
    seen=[]
    db.set_trace_callback(lambda q:seen.append(q) if q.lstrip().upper().startswith("SELECT") else None)
    fn(db);db.set_trace_callback(None);return len(seen)

def p95(xs):return sorted(xs)[max(0,math.ceil(.95*len(xs))-1)]

def benchmark(db,pairs):
    for i in range(6):
        for name in (("baseline","mapping","join") if i%3==0 else (("mapping","join","baseline") if i%3==1 else ("join","baseline","mapping"))):
            funcs[name](db)
    samples={k:[] for k in funcs}
    orders=[("baseline","mapping","join"),("mapping","join","baseline"),("join","baseline","mapping")]
    for i in range(pairs):
        for name in orders[i%3]:
            t=time.perf_counter_ns();funcs[name](db);samples[name].append((time.perf_counter_ns()-t)/1e6)
    summary={}
    for name,xs in samples.items():
        summary[name]={"median_ms":statistics.median(xs),"p95_ms":p95(xs),"samples_ms":xs}
    wins={f"{a}_vs_{b}":sum(x<y for x,y in zip(samples[a],samples[b])) for a in funcs for b in funcs if a!=b}
    return summary,wins

def main():
    profiles=[]
    with tempfile.TemporaryDirectory(prefix="r09-three-arm-") as temp:
      for n,pairs in [(1,40),(10,40),(100,30),(500,20),(1000,12)]:
        path=Path(temp)/f"{n}.sqlite";db=ns["create_db"](path,n)
        outcomes={k:("OK",None) for k in funcs}
        for k,fn in funcs.items():
            try:fn(db)
            except Exception as e:outcomes[k]=(type(e).__name__,str(e))
        assert len(set(outcomes.values()))==1,(n,outcomes)
        q={k:count(fn,db) for k,fn in funcs.items()}
        timing,wins=benchmark(db,pairs)
        memory={}
        for k,fn in funcs.items():
            gc.collect();tracemalloc.start();fn(db);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop();memory[k]=peak
        plans={
          "task_list":[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT id FROM tasks")],
          "mapping":[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT task_id,detail FROM events WHERE kind='SUBMITTED'")],
          "join":[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT t.id AS task_id,e.seq AS event_seq,e.detail AS detail FROM tasks AS t LEFT JOIN events AS e ON e.task_id=t.id AND e.kind='SUBMITTED' ORDER BY t.id")]
        }
        temp_store=db.execute("PRAGMA temp_store").fetchone()[0]
        temp_opts=[r[0] for r in db.execute("PRAGMA compile_options") if "TEMP_STORE" in r[0]]
        auto_index=db.execute("PRAGMA automatic_index").fetchone()[0]
        indexes=[tuple(r) for r in db.execute("PRAGMA index_list(events)")]
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        for fn in funcs.values():fn(db)
        after=hashlib.sha256(path.read_bytes()).hexdigest()
        assert before==after and indexes==[]
        profiles.append({"tasks":n,"pairs":pairs,"query_count":q,"timing":timing,"paired_wins":wins,
                         "tracemalloc_peak_bytes":memory,"query_plans":plans,"events_indexes":indexes,
                         "temp_store":temp_store,"temp_store_compile_options":temp_opts,
                         "automatic_index":auto_index,"db_sha256":before,"db_bytes_unchanged":True})
        db.close()
    result={"python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,"platform":platform.platform(),
            "source_core_blob":ns["CORE_BLOB"],"source_pilot_blob":ns["PILOT_BLOB"],"profiles":profiles,
            "limits":["source-slice synthetic constructor subphase; not full package/runtime",
                      "warm cache; paired interleaved arms; tracemalloc excludes SQLite C allocations and temp-store I/O",
                      "SQLite automatic partial index is transient; build TEMP_STORE=1 may use file-backed temp storage",
                      "no full M03 suite or real mission profile"]}
    (HERE/"THREE_ARM_RESULTS.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    lines=[f"ENV python={result['python']} sqlite={result['sqlite']} platform={result['platform']}"]
    for p in profiles:
        t=p["timing"];q=p["query_count"];m=p["tracemalloc_peak_bytes"]
        lines.append(f"N={p['tasks']} queries baseline/mapping/join={q['baseline']}/{q['mapping']}/{q['join']} memory={m['baseline']}/{m['mapping']}/{m['join']}B")
        lines.append("MEDIAN_ms baseline/mapping/join="+"/".join(f"{t[k]['median_ms']:.6f}" for k in funcs))
        lines.append("P95_ms baseline/mapping/join="+"/".join(f"{t[k]['p95_ms']:.6f}" for k in funcs))
        lines.append("PLAN_JOIN="+str(p["query_plans"]["join"])+f" TEMP_STORE={p['temp_store']} {p['temp_store_compile_options']} AUTO_INDEX={p['automatic_index']}")
        lines.append(f"DB_BYTES_UNCHANGED sha256={p['db_sha256']}")
    lines.append("PASS_SCOPE_R09_THREE_ARM_CONSTRUCTOR_CHARACTERIZATION=1; PRODUCT_ADOPTION=PARK")
    (HERE/"three-arm-terminal.log").write_text("\n".join(lines)+"\n")
    print("\n".join(lines))

ROOT=os.environ.get("R09_SCRATCH_ROOT")
if __name__=="__main__":
  if not ROOT:raise SystemExit("R09_SCRATCH_ROOT required")
  main()
