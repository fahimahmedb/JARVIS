"""R09 source-slice SQLite provenance batching benchmark; no product imports."""
import gc
import hashlib
import json
import math
import os
import platform
import sqlite3
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE_BLOB = "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601"
PILOT_BLOB = "9f36c0d420620c9ff4ff3a883047d98063b44ff0"
CANDIDATE = {}
exec(compile((HERE / "candidate.py").read_text(), "candidate.py", "exec"), CANDIDATE)
Refusal = CANDIDATE["Refusal"]
canonical = CANDIDATE["canonical"]
digest = CANDIDATE["digest"]
parse_detail = CANDIDATE["parse_provenance_detail"]
provenance_batch = CANDIDATE["provenance_many"]
BATCH_SQL = "SELECT task_id, detail FROM events WHERE kind='SUBMITTED'"

def provenance_one(db, task_id):
    rows = db.execute(
        "SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'",
        (task_id,)).fetchall()
    if len(rows) != 1:
        raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
    return parse_detail(rows[0]["detail"])

def provenance_baseline(db, task_ids):
    return {task_id: provenance_one(db, task_id) for task_id in task_ids}

def snapshot(db):
    return {"global_stop": bool(db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]),
            "projects": [dict(r) for r in db.execute("SELECT * FROM projects ORDER BY id")],
            "tasks": [dict(r) for r in db.execute("SELECT * FROM tasks ORDER BY project,id")],
            "receipts": [dict(r) for r in db.execute("SELECT * FROM receipts ORDER BY task_id")],
            "event_count": db.execute("SELECT count(*) FROM events").fetchone()[0],
            "external_network": "NOT_IMPLEMENTED",
            "synthetic_quota_remaining": db.execute("SELECT remaining FROM quota WHERE name='synthetic'").fetchone()[0]}

def store_status(db):
    db.execute("BEGIN")
    try:
        value = snapshot(db)
        db.execute("COMMIT")
        return value
    except BaseException:
        db.execute("ROLLBACK")
        raise

def status_baseline(db):
    value = store_status(db)
    value["origins"] = provenance_baseline(db, [t["id"] for t in value["tasks"]])
    return value

def status_batch(db):
    value = store_status(db)
    value["origins"] = provenance_batch(db, [t["id"] for t in value["tasks"]])
    return value

def constructor_baseline(db):
    for row in db.execute("SELECT id FROM tasks"):
        provenance_one(db, row["id"])

def constructor_batch(db):
    task_ids = [row["id"] for row in db.execute("SELECT id FROM tasks")]
    provenance_batch(db, task_ids)

def make_origin(i):
    origin = {"kind": "git-synthetic", "commit": f"{i:040x}",
              "manifest_blob": f"{i+1:040x}", "source_blob": f"{i+2:040x}",
              "source_name": f"source-{i:06d}.txt", "source_sha": f"{i:064x}"}
    return {"origin": origin,
            "origin_sha256": digest(canonical(origin).encode())}

def create_db(path, n):
    path = Path(path)
    if path.exists():
        path.unlink()  # only a private scratch DB path
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    db.executescript("""
      CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
      INSERT INTO control VALUES(1,0,0);
      CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE tasks(
        id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), op TEXT NOT NULL,
        input TEXT NOT NULL, source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL,
        priority INTEGER NOT NULL, capability TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('PENDING','LEASED','DONE_VERIFIED','BLOCK','PARK','UNKNOWN')),
        owner TEXT, generation INTEGER NOT NULL DEFAULT 0, lease_until REAL,
        attempts INTEGER NOT NULL DEFAULT 0, reason TEXT);
      CREATE TABLE receipts(task_id TEXT PRIMARY KEY REFERENCES tasks(id), generation INTEGER NOT NULL,
        evidence TEXT NOT NULL, created REAL NOT NULL);
      CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL,
        kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
      CREATE TABLE quota(name TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0));
      INSERT INTO quota VALUES('synthetic',2);
    """)
    now = 1_800_000_000.0
    projects = sorted({f"project-{i % 10:02d}" for i in range(n)})
    db.executemany("INSERT INTO projects(id) VALUES(?)", [(p,) for p in projects])
    tasks, events = [], []
    for i in range(n):
        tid, project = f"task-{i:06d}", f"project-{i%10:02d}"
        tasks.append((tid, project, "sha256", f"source-{i:06d}.txt", f"{i:064x}",
                      "{}", f"label-{i}", i%7, "local", "PENDING", None, 0, None, 0, None))
        events.append((now+i, "SUBMITTED", tid, canonical(make_origin(i))))
        events.append((now+i+0.1, "LEASED", tid, "{}"))
        events.append((now+i+0.2, "HEARTBEAT", tid, "{}"))
        events.append((now+i+0.3, "PARK", tid, "{}"))
    events.extend([(now+n+1, "SUBMITTED", "orphan-not-requested", "{}"),
                   (now+n+2, "SUBMITTED", None, "{}")])
    db.executemany("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tasks)
    db.executemany("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)", events)
    return db

def outcome(fn, db, ids):
    try:
        value = fn(db, ids)
        return ("OK", json.dumps(value, ensure_ascii=False, separators=(",", ":")))
    except Exception as exc:
        return (type(exc).__name__, str(exc))

def query_count(fn, db):
    statements = []
    db.set_trace_callback(lambda sql: statements.append(sql)
                          if sql.lstrip().upper().startswith("SELECT") else None)
    fn(db)
    db.set_trace_callback(None)
    return len(statements)

def challenge(root, name, mutate=None, mode="all", expected=None):
    db = create_db(Path(root)/f"challenge-{name}.sqlite", 3)
    ids = [r["id"] for r in db.execute("SELECT id FROM tasks ORDER BY project,id")]
    if mutate:
        mutate(db, ids)
    if mode == "reverse": ids = list(reversed(ids))
    elif mode == "empty": ids = []
    elif mode == "duplicate": ids = ids + [ids[0]]
    elif mode == "null": ids = [None]
    a, b = outcome(provenance_baseline, db, ids), outcome(provenance_batch, db, ids)
    assert a == b, (name, a, b)
    if expected is not None:
        assert a[0] == expected, (name, a, expected)
    if name in {"nominal", "orphan_ignored", "input_order", "duplicate_input_id"}:
        oracle = {tid: make_origin(int(tid.split("-")[1]))["origin"]
                  for tid in dict.fromkeys(ids)}
        assert a[0] == "OK" and json.loads(a[1]) == oracle, (name, a, oracle)
    if mode == "empty":
        assert query_count(lambda conn: provenance_baseline(conn, []), db) == 0
        assert query_count(lambda conn: provenance_batch(conn, []), db) == 0
    db.close()
    return {"case": name, "result": a[0], "detail": a[1][:120]}

def p95(xs):
    return sorted(xs)[max(0, math.ceil(.95*len(xs))-1)]

def paired(a_fn, b_fn, db, pairs, warmups=4):
    for i in range(warmups):
        if i % 2: b_fn(db); a_fn(db)
        else: a_fn(db); b_fn(db)
    a, b = [], []
    for i in range(pairs):
        if i % 2 == 0:
            t=time.perf_counter_ns(); a_fn(db); ta=(time.perf_counter_ns()-t)/1e6
            t=time.perf_counter_ns(); b_fn(db); tb=(time.perf_counter_ns()-t)/1e6
        else:
            t=time.perf_counter_ns(); b_fn(db); tb=(time.perf_counter_ns()-t)/1e6
            t=time.perf_counter_ns(); a_fn(db); ta=(time.perf_counter_ns()-t)/1e6
        a.append(ta); b.append(tb)
    deltas=[x-y for x,y in zip(a,b)]
    gains=[(x-y)/x*100.0 if x else 0.0 for x,y in zip(a,b)]
    return {"pairs": pairs, "baseline_median_ms": statistics.median(a),
            "batch_median_ms": statistics.median(b),
            "paired_median_saved_ms": statistics.median(deltas),
            "paired_median_gain_pct": statistics.median(gains),
            "baseline_p95_ms": p95(a), "batch_p95_ms": p95(b),
            "batch_wins": sum(y < x for x,y in zip(a,b)),
            "baseline_samples_ms": a, "batch_samples_ms": b}

def main():
    env={"python":sys.version.split()[0],"sqlite":sqlite3.sqlite_version,
         "platform":platform.platform(),"source_core_blob":CORE_BLOB,
         "source_pilot_blob":PILOT_BLOB,"automatic_index_default":1}
    challenges=[]
    challenges.append(challenge(ROOT,"nominal"))
    challenges.append(challenge(ROOT,"missing",lambda db,ids: db.execute(
        "DELETE FROM events WHERE task_id=? AND kind='SUBMITTED'",(ids[0],)),expected="Refusal"))
    challenges.append(challenge(ROOT,"duplicate",lambda db,ids: db.execute(
        "INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(1.0,"SUBMITTED",ids[0],"{}")),expected="Refusal"))
    challenges.append(challenge(ROOT,"malformed_json",lambda db,ids: db.execute(
        "UPDATE events SET detail='not-json' WHERE task_id=? AND kind='SUBMITTED'",(ids[0],)),expected="Refusal"))
    challenges.append(challenge(ROOT,"wrong_digest",lambda db,ids: db.execute(
        "UPDATE events SET detail=? WHERE task_id=? AND kind='SUBMITTED'",
        (canonical({"origin":make_origin(0)["origin"],"origin_sha256":"0"*64}),ids[0])),expected="Refusal"))
    challenges.append(challenge(ROOT,"empty_detail",lambda db,ids: db.execute(
        "UPDATE events SET detail='{}' WHERE task_id=? AND kind='SUBMITTED'",(ids[0],))))
    challenges.append(challenge(ROOT,"orphan_ignored",lambda db,ids: db.execute(
        "INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(9.0,"SUBMITTED","unrequested-orphan","{}"))))
    challenges.append(challenge(ROOT,"input_order",mode="reverse"))
    challenges.append(challenge(ROOT,"duplicate_input_id",mode="duplicate"))
    challenges.append(challenge(ROOT,"empty_input",mode="empty"))
    challenges.append(challenge(ROOT,"null_input_id",mode="null",expected="Refusal"))
    def multiple_bad(db,ids):
        db.execute("DELETE FROM events WHERE task_id=? AND kind='SUBMITTED'",(ids[0],))
        db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(8.0,"SUBMITTED",ids[1],"{}"))
        db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(9.0,"SUBMITTED",ids[1],"{}"))
    challenges.append(challenge(ROOT,"first_failure_order",multiple_bad,expected="Refusal"))
    # The task list is a prior snapshot; a task added after it must not leak into origins.
    db=create_db(Path(ROOT)/"challenge-stale-snapshot.sqlite",3)
    ids=[r["id"] for r in db.execute("SELECT id FROM tasks ORDER BY project,id")]
    db.execute("INSERT INTO projects(id) VALUES('project-new')")
    db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("task-new","project-new","sha256","new.txt","a"*64,"{}","new",0,"local","PENDING",None,0,None,0,None))
    db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(99.0,"SUBMITTED","task-new","{}"))
    a,b=provenance_baseline(db,ids),provenance_batch(db,ids)
    assert json.dumps(a,sort_keys=False)==json.dumps(b,sort_keys=False) and "task-new" not in b
    challenges.append({"case":"stale_snapshot_scope","result":"PASS","detail":"new task excluded"})
    db.close()
    db=create_db(Path(ROOT)/"challenge-901.sqlite",901)
    ids=[r["id"] for r in db.execute("SELECT id FROM tasks ORDER BY project,id")]
    assert len(provenance_batch(db,ids))==901 and query_count(lambda c: provenance_batch(c,ids),db)==1
    challenges.append({"case":"large_id_set_901","result":"PASS","detail":"one query; no bind-variable limit"})
    db.close()

    profiles=[]
    with tempfile.TemporaryDirectory(prefix="r09-batch-profile-") as temp:
        for n,pairs in [(1,40),(10,40),(100,35),(500,20),(1000,12)]:
            path=Path(temp)/f"profile-{n}.sqlite"
            db=create_db(path,n)
            before=json.dumps(status_baseline(db),ensure_ascii=False,separators=(",",":"))
            after=json.dumps(status_batch(db),ensure_ascii=False,separators=(",",":"))
            assert before==after
            sc_a=query_count(status_baseline,db); sc_b=query_count(status_batch,db)
            cc_a=query_count(constructor_baseline,db); cc_b=query_count(constructor_batch,db)
            status=paired(status_baseline,status_batch,db,pairs)
            constructor=paired(constructor_baseline,constructor_batch,db,pairs)
            status.update({"baseline_selects":sc_a,"batch_selects":sc_b})
            constructor.update({"baseline_selects":cc_a,"batch_selects":cc_b})
            peaks={}
            for label,fn in [("baseline",status_baseline),("batch",status_batch)]:
                gc.collect(); tracemalloc.start(); fn(db)
                _,peak=tracemalloc.get_traced_memory(); tracemalloc.stop(); peaks[label]=peak
            status["tracemalloc_peak_bytes"]=peaks
            status["query_plan_baseline"]=[tuple(r) for r in db.execute(
                "EXPLAIN QUERY PLAN SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'",(f"task-000000",))]
            status["query_plan_batch"]=[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN "+BATCH_SQL)]
            status["events_indexes"]=[tuple(r) for r in db.execute("PRAGMA index_list(events)")]
            assert status["events_indexes"]==[]
            status["task_count"]=n
            constructor["task_count"]=n
            sha_before=hashlib.sha256(path.read_bytes()).hexdigest()
            assert status_baseline(db)==status_batch(db)
            sha_after=hashlib.sha256(path.read_bytes()).hexdigest()
            assert sha_before==sha_after and not Path(str(path)+"-journal").exists()
            status["db_sha256_before_after"]=sha_before
            status["db_bytes_unchanged"]=True
            profiles.append({"status":status,"constructor_validation":constructor})
            db.close()
    result={"environment":env,"challenge_count":len(challenges),"challenges":challenges,
            "profiles":profiles,"disposition":"PASS_SCOPE_LOCAL_COST_CHARACTERIZATION",
            "product_adoption":"PARK_PRODUCT_ADOPTION_AND_REAL_MISSION_PROFILE",
            "limits":["source-slice harness, not full package import or product runtime",
                      "synthetic SQLite fixtures; warm OS/page cache",
                      "Workspace scheduler heartbeat/file I/O excluded",
                      "tracemalloc is Python allocation peak, not RSS",
                      "no pre-registered product adoption threshold",
                      "no same-run comparison against the separate R09 partial-index candidate"]}
    out=HERE/"RESULTS.json"
    out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    lines=[f"ENV {json.dumps(env,ensure_ascii=False)}",f"CHALLENGES {len(challenges)}/14 PASS"]
    for p in profiles:
        s=p["status"]; c=p["constructor_validation"]
        lines.append(f"STATUS n={s['task_count']} events={s['event_rows'] if 'event_rows' in s else '4n+2'} "
                     f"A/B={s['baseline_median_ms']:.6f}/{s['batch_median_ms']:.6f}ms "
                     f"paired_gain={s['paired_median_gain_pct']:.2f}% wins={s['batch_wins']}/{s['pairs']} "
                     f"p95={s['baseline_p95_ms']:.6f}/{s['batch_p95_ms']:.6f}ms "
                     f"SELECTs={s['baseline_selects']}/{s['batch_selects']} "
                     f"peak={s['tracemalloc_peak_bytes']['baseline']}/{s['tracemalloc_peak_bytes']['batch']}B")
        lines.append(f"CONSTRUCTOR n={c['task_count']} A/B={c['baseline_median_ms']:.6f}/{c['batch_median_ms']:.6f}ms "
                     f"paired_gain={c['paired_median_gain_pct']:.2f}% wins={c['batch_wins']}/{c['pairs']} "
                     f"p95={c['baseline_p95_ms']:.6f}/{c['batch_p95_ms']:.6f}ms "
                     f"SELECTs={c['baseline_selects']}/{c['batch_selects']}")
        lines.append(f"DB_BYTES_UNCHANGED n={s['task_count']} sha256={s['db_sha256_before_after']}")
    lines.extend(["PASS_SCOPE_R09_SQLITE_PROVENANCE_BATCH_READ_DEV_ONLY=1",
                  "NO_SCHEMA_CHANGE=1 NO_INDEX=1 NO_DB_BYTES_CHANGED=1 REAL_PROJECT=NOT_ACCESSED ORACLE=NOT_ACCESSED MODEL=NOT_ACCESSED",
                  "PRODUCT_ADOPTION=PARK_PRODUCT_ADOPTION_AND_REAL_MISSION_PROFILE"])
    (HERE/"terminal.log").write_text("\n".join(lines)+"\n")
    print("\n".join(lines))

ROOT=os.environ.get("R09_SCRATCH_ROOT")
if __name__ == "__main__":
    if not ROOT: raise SystemExit("R09_SCRATCH_ROOT required")
    main()
