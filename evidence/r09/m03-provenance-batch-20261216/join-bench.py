"""R09 source-slice benchmark for streaming LEFT JOIN constructor validation."""
import gc, hashlib, json, math, os, platform, sqlite3, statistics, sys, tempfile, time, tracemalloc
from pathlib import Path
HERE=Path(__file__).resolve().parent
ns={"__file__":str(HERE/"bench.py"),"__name__":"bench_import"}
exec(compile((HERE/"bench.py").read_text(),"bench.py","exec"),ns)
join_ns={}
exec(compile((HERE/"constructor-join.py").read_text(),"constructor-join.py","exec"),join_ns)
join_validate=join_ns["validate_all_provenance_join"]

def constructor_join(db):
    join_validate(db,ns["parse_detail"],ns["Refusal"])

def outcome(fn,db):
    try: fn(db); return ("OK",None)
    except Exception as exc: return (type(exc).__name__,str(exc))

def query_count(fn,db):
    q=[]
    db.set_trace_callback(lambda sql:q.append(sql) if sql.lstrip().upper().startswith("SELECT") else None)
    fn(db); db.set_trace_callback(None); return len(q)

def p95(xs): return sorted(xs)[max(0,math.ceil(.95*len(xs))-1)]

def paired(a_fn,b_fn,db,pairs,warmups=4):
    for i in range(warmups):
        if i%2: b_fn(db); a_fn(db)
        else: a_fn(db); b_fn(db)
    a=[]; b=[]
    for i in range(pairs):
        order=[("baseline",a_fn),("join",b_fn)] if i%2==0 else [("join",b_fn),("baseline",a_fn)]
        for label,fn in order:
            t=time.perf_counter_ns(); fn(db); v=(time.perf_counter_ns()-t)/1e6
            (a if label=="baseline" else b).append(v)
    gains=[(x-y)/x*100 if x else 0 for x,y in zip(a,b)]
    return {"pairs":pairs,"baseline_median_ms":statistics.median(a),"join_median_ms":statistics.median(b),
            "paired_median_gain_pct":statistics.median(gains),"baseline_p95_ms":p95(a),"join_p95_ms":p95(b),
            "join_wins":sum(y<x for x,y in zip(a,b)),"baseline_samples_ms":a,"join_samples_ms":b}

def challenge(root,name,mutate=None,expected=None):
    db=ns["create_db"](Path(root)/f"join-challenge-{name}.sqlite",3)
    if mutate: mutate(db)
    a=outcome(lambda x:ns["constructor_baseline"](x),db)
    b=outcome(constructor_join,db)
    assert a==b,(name,a,b)
    if expected is not None: assert a[0]==expected,(name,a,expected)
    db.close()
    return {"case":name,"result":a[0],"detail":a[1]}

def scrambled(db):
    rows=[dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY id")]
    db.execute("DELETE FROM events")
    db.execute("DELETE FROM tasks")
    mapping={rows[0]["id"]:"task-z",rows[1]["id"]:"task-a",rows[2]["id"]:"task-m"}
    for row in rows:
        old=row["id"]; row["id"]=mapping[old]
        db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",tuple(row[k] for k in row.keys()))
        idx=int(old.split("-")[1])
        db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",
                    (1.0,"SUBMITTED",mapping[old],ns["canonical"](ns["make_origin"](idx))))

def distinct_failure_order(db):
    scrambled(db)
    db.execute("UPDATE events SET detail='not-json' WHERE task_id='task-a' AND kind='SUBMITTED'")
    db.execute("DELETE FROM events WHERE task_id='task-m' AND kind='SUBMITTED'")

def main():
    challenges=[]
    challenges.append(challenge(ROOT,"nominal"))
    challenges.append(challenge(ROOT,"missing",lambda db:db.execute("DELETE FROM events WHERE task_id=(SELECT id FROM tasks ORDER BY id LIMIT 1) AND kind='SUBMITTED'"),"Refusal"))
    challenges.append(challenge(ROOT,"duplicate",lambda db:db.execute("INSERT INTO events(at,kind,task_id,detail) SELECT 2,'SUBMITTED',id,'{}' FROM tasks ORDER BY id LIMIT 1"),"Refusal"))
    challenges.append(challenge(ROOT,"malformed_json",lambda db:db.execute("UPDATE events SET detail='not-json' WHERE task_id=(SELECT id FROM tasks ORDER BY id LIMIT 1) AND kind='SUBMITTED'"),"Refusal"))
    challenges.append(challenge(ROOT,"wrong_digest",lambda db:db.execute("UPDATE events SET detail=? WHERE task_id=(SELECT id FROM tasks ORDER BY id LIMIT 1) AND kind='SUBMITTED'",(ns["canonical"]({"origin":ns["make_origin"](0)["origin"],"origin_sha256":"0"*64}),)),"Refusal"))
    challenges.append(challenge(ROOT,"empty_detail",lambda db:db.execute("UPDATE events SET detail='{}' WHERE task_id=(SELECT id FROM tasks ORDER BY id LIMIT 1) AND kind='SUBMITTED'")))
    challenges.append(challenge(ROOT,"orphan_ignored",lambda db:db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(9,'SUBMITTED','orphan','{}')")))
    challenges.append(challenge(ROOT,"null_event_ignored",lambda db:db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(9,'SUBMITTED',NULL,'{}')")))
    challenges.append(challenge(ROOT,"first_failure_order_same_kind",lambda db:(db.execute("DELETE FROM events WHERE task_id=(SELECT id FROM tasks ORDER BY id LIMIT 1) AND kind='SUBMITTED'"),db.execute("INSERT INTO events(at,kind,task_id,detail) SELECT 2,'SUBMITTED',id,'{}' FROM tasks ORDER BY id LIMIT 1 OFFSET 1")),"Refusal"))
    challenges.append(challenge(ROOT,"distinct_failure_order_scrambled_ids",distinct_failure_order,"Refusal"))
    challenges.append(challenge(ROOT,"empty_tasks",lambda db:(db.execute("DELETE FROM events"),db.execute("DELETE FROM tasks"))))
    # No tasks are materialized in Python by the join implementation.
    db=ns["create_db"](Path(ROOT)/"join-challenge-901.sqlite",901)
    assert query_count(constructor_join,db)==1
    challenges.append({"case":"901_tasks_one_select","result":"PASS","detail":"single join query"})
    db.close()

    profiles=[]
    with tempfile.TemporaryDirectory(prefix="r09-constructor-join-") as temp:
      for n,pairs in [(1,40),(10,40),(100,35),(500,20),(1000,12)]:
        path=Path(temp)/f"join-{n}.sqlite"; db=ns["create_db"](path,n)
        assert outcome(ns["constructor_baseline"],db)==outcome(constructor_join,db)
        baseline_selects=query_count(ns["constructor_baseline"],db)
        join_selects=query_count(constructor_join,db)
        timing=paired(ns["constructor_baseline"],constructor_join,db,pairs)
        peaks={}
        for label,fn in [("baseline",ns["constructor_baseline"]),("join",constructor_join)]:
          gc.collect();tracemalloc.start();fn(db);_,peak=tracemalloc.get_traced_memory();tracemalloc.stop();peaks[label]=peak
        plan=[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT t.id AS task_id,e.seq AS event_seq,e.detail AS detail FROM tasks AS t LEFT JOIN events AS e ON e.task_id=t.id AND e.kind='SUBMITTED' ORDER BY t.id")]
        task_plan=[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT id FROM tasks")]
        indexes=[tuple(r) for r in db.execute("PRAGMA index_list(events)")]
        temp_store=db.execute("PRAGMA temp_store").fetchone()[0]
        temp_opts=[r[0] for r in db.execute("PRAGMA compile_options") if "TEMP_STORE" in r[0]]
        auto_index=db.execute("PRAGMA automatic_index").fetchone()[0]
        assert indexes==[]
        before=hashlib.sha256(path.read_bytes()).hexdigest()
        assert outcome(ns["constructor_baseline"],db)==outcome(constructor_join,db)
        after=hashlib.sha256(path.read_bytes()).hexdigest()
        assert before==after and not Path(str(path)+"-journal").exists()
        timing.update({"task_count":n,"baseline_selects":baseline_selects,"join_selects":join_selects,
                       "tracemalloc_peak_bytes":peaks,"query_plan_join":plan,"query_plan_task_list":task_plan,
                       "events_indexes":indexes,"temp_store":temp_store,"temp_store_compile_options":temp_opts,
                       "automatic_index":auto_index,"db_sha256_before_after":before,"db_bytes_unchanged":True})
        profiles.append(timing);db.close()
    result={"python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,"platform":platform.platform(),
            "source_core_blob":ns["CORE_BLOB"],"source_pilot_blob":ns["PILOT_BLOB"],
            "challenge_count":len(challenges),"challenges":challenges,"profiles":profiles,
            "disposition":"PASS_SCOPE_LOCAL_COST_CHARACTERIZATION",
            "limits":["source-slice harness, not full package import or Store.__init__ runtime",
                      "synthetic SQLite fixtures; warm cache",
                      "tracemalloc excludes SQLite C allocations and temporary-index I/O",
                      "automatic partial covering index is transient; TEMP_STORE=1 build may use file-backed temp storage",
                      "no full M03 suite or real mission profile"]}
    (HERE/"JOIN_RESULTS.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    lines=[f"ENV python={result['python']} sqlite={result['sqlite']} platform={result['platform']}",f"CHALLENGES {len(challenges)}/12 PASS"]
    for p in profiles:
      lines.append(f"CONSTRUCTOR_JOIN n={p['task_count']} baseline/join={p['baseline_median_ms']:.6f}/{p['join_median_ms']:.6f}ms gain={p['paired_median_gain_pct']:.2f}% wins={p['join_wins']}/{p['pairs']} p95={p['baseline_p95_ms']:.6f}/{p['join_p95_ms']:.6f}ms SELECTs={p['baseline_selects']}/{p['join_selects']} memory={p['tracemalloc_peak_bytes']['baseline']}/{p['tracemalloc_peak_bytes']['join']}B")
      lines.append(f"PLAN={p['query_plan_join']} TEMP_STORE={p['temp_store']} {p['temp_store_compile_options']} AUTO_INDEX={p['automatic_index']}")
      lines.append(f"DB_BYTES_UNCHANGED n={p['task_count']} sha256={p['db_sha256_before_after']}")
    lines.extend(["PASS_SCOPE_R09_STREAMING_CONSTRUCTOR_JOIN_DEV_ONLY=1","NO_SCHEMA_CHANGE=1 NO_PERSISTENT_INDEX=1 NO_DB_BYTES_CHANGED=1 REAL_PROJECT=NOT_ACCESSED ORACLE=NOT_ACCESSED MODEL=NOT_ACCESSED","PRODUCT_ADOPTION=PARK_PENDING_M03_REVIEW_AND_TEMP_STORE_IO_QUALIFICATION"])
    (HERE/"join-terminal.log").write_text("\n".join(lines)+"\n")
    print("\n".join(lines))

ROOT=os.environ.get("R09_SCRATCH_ROOT")
if __name__=="__main__":
  if not ROOT: raise SystemExit("R09_SCRATCH_ROOT required")
  main()
