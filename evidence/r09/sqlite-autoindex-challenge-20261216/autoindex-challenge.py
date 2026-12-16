"""R09 scratch challenge; source pins are recorded in RECEIPT.md.
Reproduces the exact current per-task SELECT, candidate provenance_many,
and streaming constructor JOIN SQL/loop; no product imports or writes.
"""
import gc, hashlib, json, math, platform, sqlite3, statistics, sys, tempfile, time, tracemalloc
from pathlib import Path

def canon(x): return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def sha(b): return hashlib.sha256(b).hexdigest()
def origin(i):
    o={"kind":"git-synthetic","commit":f"{i:040x}","manifest_blob":f"{i+1:040x}","source_blob":f"{i+2:040x}","source_name":f"source-{i:06d}.txt","source_sha":f"{i:064x}"}
    return {"origin":o,"origin_sha256":sha(canon(o).encode())}
def parse(raw):
    try:
        d=json.loads(raw)
        if d=={}: return None
        if not isinstance(d,dict) or set(d)!={"origin","origin_sha256"} or not isinstance(d["origin"],dict) or sha(canon(d["origin"]).encode())!=d["origin_sha256"]: raise RuntimeError("ORIGIN_EVIDENCE_INVARIANT_FAILURE")
        return d["origin"]
    except (ValueError,TypeError,KeyError) as e: raise RuntimeError("ORIGIN_EVIDENCE_INVARIANT_FAILURE") from e
_M=object(); _D=object()
def mapping_many(db,ids):
    origins={i:_M for i in ids}
    if not origins: return origins
    for r in db.execute("SELECT task_id, detail FROM events WHERE kind='SUBMITTED'"):
        i=r["task_id"]
        if i is None or i not in origins: continue
        origins[i]=r["detail"] if origins[i] is _M else _D
    for i in origins:
        raw=origins[i]
        if raw is _M or raw is _D: raise RuntimeError("ADMISSION_EVENT_INVARIANT_FAILURE")
        origins[i]=parse(raw)
    return origins
def baseline(db):
    for r in db.execute("SELECT id FROM tasks"):
        rows=db.execute("SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'",(r["id"],)).fetchall()
        if len(rows)!=1: raise RuntimeError("ADMISSION_EVENT_INVARIANT_FAILURE")
        parse(rows[0]["detail"])
def mapping(db): mapping_many(db,[r["id"] for r in db.execute("SELECT id FROM tasks")])
def join(db):
    sql="""SELECT t.id AS task_id,e.seq AS event_seq,e.detail AS detail FROM tasks AS t LEFT JOIN events AS e ON e.task_id=t.id AND e.kind='SUBMITTED' ORDER BY t.id"""
    current=None; count=0; raw=None
    def finish(n,d):
        if n!=1: raise RuntimeError("ADMISSION_EVENT_INVARIANT_FAILURE")
        parse(d)
    for r in db.execute(sql):
        i=r["task_id"]
        if current is not None and i!=current: finish(count,raw); count=0; raw=None
        current=i
        if r["event_seq"] is not None: count+=1; raw=r["detail"]
    if current is not None: finish(count,raw)
FUNCS={"baseline":baseline,"mapping":mapping,"join":join}
def dbmake(path,n,auto):
    db=sqlite3.connect(path,isolation_level=None); db.row_factory=sqlite3.Row
    db.execute(f"PRAGMA automatic_index={auto}"); db.execute("PRAGMA journal_mode=DELETE"); db.execute("PRAGMA synchronous=FULL")
    db.executescript("CREATE TABLE tasks(id TEXT PRIMARY KEY); CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT,at REAL NOT NULL,kind TEXT NOT NULL,task_id TEXT,detail TEXT NOT NULL);")
    db.execute("BEGIN")
    for i in range(n):
        tid=f"task-{i:06d}"; db.execute("INSERT INTO tasks VALUES(?)",(tid,))
        db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(float(i),"SUBMITTED",tid,canon(origin(i))))
        for k in ("LEASED","HEARTBEAT","PARK"): db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(i+.1,k,tid,"{}"))
    db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(n+1.,"SUBMITTED","orphan","{}"))
    db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",(n+2.,"SUBMITTED",None,"{}")); db.execute("COMMIT")
    return db
def outcome(fn,db):
    try: fn(db); return ("OK",None)
    except Exception as e: return (type(e).__name__,str(e))
def challenges(auto):
    out=[]
    for name,sql,params,expected in [("nominal",None,None,"OK"),("missing","DELETE FROM events WHERE task_id=? AND kind='SUBMITTED'",("task-000000",),"RuntimeError"),("duplicate","INSERT INTO events(at,kind,task_id,detail) VALUES(9,'SUBMITTED',?,'{}')",("task-000000",),"RuntimeError"),("malformed","UPDATE events SET detail='not-json' WHERE task_id=? AND kind='SUBMITTED'",("task-000000",),"RuntimeError")]:
        with tempfile.TemporaryDirectory() as d:
            db=dbmake(Path(d)/"x.sqlite",3,auto)
            if sql: db.execute(sql,params)
            vals={k:outcome(f,db) for k,f in FUNCS.items()}; assert len(set(vals.values()))==1 and next(iter(vals.values()))[0]==expected,(name,vals)
            out.append(name+":"+expected); db.close()
    return ",".join(out)
def count(fn,db):
    a=[]; db.set_trace_callback(lambda q:a.append(q) if q.lstrip().upper().startswith("SELECT") else None); fn(db); db.set_trace_callback(None); return len(a)
def p95(a): return sorted(a)[max(0,math.ceil(.95*len(a))-1)]
def peak(fn,db):
    gc.collect(); tracemalloc.start(); fn(db); _,p=tracemalloc.get_traced_memory(); tracemalloc.stop(); return p
def run(db,pairs):
    order=[("baseline","mapping","join"),("mapping","join","baseline"),("join","baseline","mapping")]
    for i in range(2):
        for k in order[i%3]: FUNCS[k](db)
    s={k:[] for k in FUNCS}
    for i in range(pairs):
        for k in order[i%3]:
            t=time.perf_counter_ns(); FUNCS[k](db); s[k].append((time.perf_counter_ns()-t)/1e6)
    return {k:(statistics.median(v),p95(v)) for k,v in s.items()}

print(f"ENV python={sys.version.split()[0]} sqlite={sqlite3.sqlite_version} platform={platform.platform()}")
print("COMPILE_OPTIONS",[r[0] for r in sqlite3.connect(":memory:").execute("PRAGMA compile_options") if "TEMP_STORE" in r[0]])
for auto in (1,0):
    print(f"AUTO_INDEX={auto} SEMANTIC_CHALLENGES={challenges(auto)}")
    with tempfile.TemporaryDirectory() as root:
        for n,pairs in ((1,20),(10,20),(100,20),(500,10),(1000,6)):
            path=Path(root)/f"n{n}.sqlite"; db=dbmake(path,n,auto); before=sha(path.read_bytes())
            times=run(db,pairs); mem=({k:peak(f,db) for k,f in FUNCS.items()} if auto==1 else None); selects={k:count(f,db) for k,f in FUNCS.items()}
            plan=[tuple(r) for r in db.execute("EXPLAIN QUERY PLAN SELECT t.id AS task_id,e.seq AS event_seq,e.detail AS detail FROM tasks AS t LEFT JOIN events AS e ON e.task_id=t.id AND e.kind='SUBMITTED' ORDER BY t.id")]
            temp=db.execute("PRAGMA temp_store").fetchone()[0]; after=sha(path.read_bytes()); assert before==after and not Path(str(path)+"-journal").exists()
            ids=[r["id"] for r in db.execute("SELECT id FROM tasks")]; assert mapping_many(db,ids)=={i:origin(int(i.split('-')[1]))["origin"] for i in ids}
            print(json.dumps({"auto":auto,"n":n,"pairs":pairs,"median_ms":{k:round(v[0],6) for k,v in times.items()},"p95_ms":{k:round(v[1],6) for k,v in times.items()},"selects":selects,"peak_python_bytes":mem,"plan":plan,"temp_store":temp,"db_sha256":after,"db_unchanged":True},sort_keys=True)); db.close()
