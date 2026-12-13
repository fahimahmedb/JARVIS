"""M06 F16 DEV: native recall routing with private SQLite/FTS5 fixture readers.
Real read-only databases; adapters for persistence API, hydration/discovery,
profile policy and metadata. No runtime, real session, model or authorization.
"""
import hashlib, heapq, json, logging, os, platform, sqlite3, sys, tempfile, types
from contextlib import ExitStack, contextmanager
from enum import Enum
from itertools import islice, zip_longest
from pathlib import Path
from typing import Optional

PIN = "e7ec0c5283c6ca150faecc5f6b7e0769c077634e"
SOURCE = "74dd824c967b36fd4838c321fd74ec11d9ffd547"
RANGES = [(548,568),(752,829),(967,1048)]
def gitblob(b):
    return hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest()
assert sys.flags.isolated and __debug__
if len(sys.argv) == 2:
    source = Path(sys.argv[1]).read_bytes()
    assert gitblob(source) == SOURCE
    lines = source.decode().split("\n")
    raw = "".join("\n".join(lines[a-1:b])+"\n" for a,b in RANGES).encode()
else:
    assert len(sys.argv) == 1
    raw = Path(__file__).with_name("session_recall_excerpt.txt").read_bytes()
assert gitblob(raw) == PIN
print("SOURCE",SOURCE,"EXCERPT",PIN,"PROBE",gitblob(Path(__file__).read_bytes()),flush=True)
print("RUNTIME",platform.python_version(),platform.system(),platform.machine(),"SQLite",sqlite3.sqlite_version,"PID",os.getpid(),flush=True)

class SearchSort(Enum):
    RELEVANCE = "relevance"
    NEWEST = "newest"
    OLDEST = "oldest"
SearchHit = types.SimpleNamespace

def mod(name):
    m = types.ModuleType(name)
    sys.modules[name] = m
    if "." in name:
        pkg, attr = name.rsplit(".",1)
        setattr(sys.modules[pkg],attr,m)
    else:
        m.__path__ = []
    return m

def quiet(fn,default,*a,**kw):
    try: return fn()
    except Exception: return default

def loud(fn,*a):
    try: return fn(),None
    except Exception as e: return None,error(str(e))

def error(msg,success=False): return json.dumps({"success":success,"error":msg})
def ok(**kw): return json.dumps({"success":True,**kw})

with tempfile.TemporaryDirectory(prefix="m06-recall-fixture-") as tmp:
    root = Path(tmp).resolve()
    homes = {n:root/n for n in ("default","secondary")}
    for name,rows in (("default",[("a","user","FIXTURE shared A"),("b","user","FIXTURE shared B")]),
                      ("secondary",[("c","user","FIXTURE shared C")])):
        home = homes[name]; home.mkdir(mode=0o700)
        with sqlite3.connect(home/"state.db") as db:
            db.execute("CREATE TABLE sessions (id TEXT PRIMARY KEY)")
            db.execute("CREATE VIRTUAL TABLE msgs USING fts5(sid UNINDEXED, role UNINDEXED, content)")
            db.executemany("INSERT INTO sessions VALUES (?)",[(row[0],) for row in rows])
            db.executemany("INSERT INTO msgs VALUES (?,?,?)",rows)
        db.close()
    before = {n:gitblob((h/"state.db").read_bytes()) for n,h in homes.items()}
    opened, closed, calls = [], [], []
    active = "default"; routed = True; interactive = False
    class Reader:
        def __init__(self,path):
            self.conn = sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)
            self.conn.row_factory = sqlite3.Row
            self.sessions = self.messages = self.search = self
        def ready(self):
            assert self.conn.execute("SELECT count(*) FROM sessions").fetchone()[0] > 0
        def get(self,sid):
            r=self.conn.execute("SELECT id FROM sessions WHERE id=?",(sid,)).fetchone()
            return dict(r) if r else None
        def read_transcript(self,sid):
            return [dict(r) for r in self.conn.execute("SELECT sid,role,content FROM msgs WHERE sid=?",(sid,))]
        def search_messages(self,**kw):
            calls.append(dict(kw))
            clauses=["msgs MATCH ?"]
            args=[kw["query"]]
            for col,values in (("role",kw["role_filter"]),("sid",kw.get("session_ids"))):
                if values is not None:
                    if not values:return []
                    clauses.append(col+" IN ("+",".join("?" for _ in values)+")")
                    args.extend(values)
            rows=self.conn.execute("SELECT rowid,sid,role,content FROM msgs WHERE "+" AND ".join(clauses)+" ORDER BY rowid LIMIT ?",[*args,kw["limit"]])
            return [SearchHit(session_id=r["sid"],message_id=r["rowid"],content=r["content"],timestamp=0) for r in rows]
    @contextmanager
    def reader(target):
        target=Path(target).resolve()
        path=target/"state.db" if target.is_dir() else target
        assert path in {h/"state.db" for h in homes.values()}
        r=Reader(path); opened.append(path)
        try: yield r
        finally: r.conn.close();closed.append(path)
    for name in ("agent","hermes_cli","approval","hermes_constants","storage_user_copy","persistence_assembly"):
        mod(name)
    mod("agent.secret_scope").serves_routed_profile=lambda:routed
    mod("approval.context").is_local_interactive_session=lambda *p:interactive
    hp=mod("hermes_cli.profiles")
    hp.get_profile_dir=lambda n:homes[n]
    hp.normalize_profile_name=lambda n:n.strip()
    def validate(n):
        if n not in homes:raise ValueError("unknown fixture profile")
    hp.validate_profile_name=validate
    hp.profile_exists=lambda n:n in homes
    hc=sys.modules["hermes_constants"]
    hc.get_hermes_home=lambda:homes[active]
    hc.hermes_home_key=lambda p:str(Path(p).resolve())
    sys.modules["persistence_assembly"].open_persistence_reader=reader
    sys.modules["storage_user_copy"].format_session_db_unavailable=lambda:"fixture unavailable"
    ns=dict(globals(),_quiet=quiet,_loud=loud,tool_error=error,_ok=ok,
            _get_session_meta=lambda p,s:p.sessions.get(s),_shape_message=lambda m,**k:m,
            _session_meta_block=lambda m:m,_session_link=lambda s,p:f"fixture:{p}/{s}",
            _READ_MAX_CONTENT=1000,_DISCOVER_SEARCH_FIELDS=("id","session_id","role","snippet"),
            _clamp_int=lambda n,d,lo,hi:max(lo,min(hi,n if type(n) is int else d)),
            _parse_iso_bound=lambda v:None,_normalize_exclude_session_ids=lambda v:v or [])
    exec(compile(raw,"<pinned recall excerpts>","exec"),ns)
    def results(hits):return [{"sid":h.session_id,"content":h.content} for h in hits]
    # These are explicit fixture adapters, not the native discovery/lineage implementation.
    def discover(persistence,query,limit,sort,role_filter,detail,current_session_id,link_profile,after_ts,before_ts,exclude_session_ids):
        hits=ns["_search_rows"](persistence,query,role_filter,limit,sort,after_ts,before_ts)
        return ok(results=results([h for h in hits if h.session_id not in exclude_session_ids]),current_session_id=current_session_id)
    def search_session(persistence,sid,query,roles,limit,sort,detail,current_session_id,profile,after_ts,before_ts):
        hits=ns["_search_rows"](persistence,query,roles,limit,sort,after_ts,before_ts,session_ids=[sid])
        return ok(results=results(hits))
    ns.update(_discover=discover,_search_session=search_session)
    def invoke(**kw):
        old=len(opened)
        result=json.loads(ns["session_search"](**kw))
        assert opened==closed
        return result,len(opened)-old
    r,n=invoke(query="shared",limit=10,current_session_id="b")
    assert n==1 and {x["sid"] for x in r["results"]}=={"a","b"} and "session_ids" not in calls[-1]
    print("OBSERVED_NATIVE_SEARCH_ROWS_NO_PROJECT_FILTER_PROFILE_FTS_A_AND_B",flush=True)
    r,n=invoke(query="shared",session_id="b")
    assert n==1 and [x["sid"] for x in r["results"]]==["b"] and calls[-1]["session_ids"]==["b"]
    print("PASS_EXPLICIT_SESSION_NARROWING_FTS_FIXTURE",flush=True)
    r,_=invoke(query="shared",limit=10,exclude_session_ids=["a"])
    assert [x["sid"] for x in r["results"]]==["b"]
    r,n=invoke(session_id="a",current_session_id="b",exclude_session_ids=["a"])
    assert n==1 and r["success"] and r["messages"][0]["content"]=="FIXTURE shared A"
    print("OBSERVED_DISCOVERY_EXCLUSION_NOT_READ_AUTHORITY_NATIVE_DISPATCH",flush=True)
    r,n=invoke(query="shared",session_id="a",exclude_session_ids=["a"])
    assert n==1 and [x["sid"] for x in r["results"]]==["a"]
    print("OBSERVED_DISCOVERY_EXCLUSION_NOT_SEARCH_IN_SESSION_AUTHORITY",flush=True)
    r,n=invoke(session_id="c")
    assert n==1 and not r["success"]
    print("PASS_BARE_ID_NO_CROSS_PROFILE_FALLTHROUGH",flush=True)
    active="secondary"
    r,n=invoke(profile="default",session_id="a")
    assert n==0 and not r["success"] and "own sessions" in r["error"]
    r,n=invoke(session_id="c")
    assert n==1 and r["success"]
    print("PASS_ROUTED_SECONDARY_DENIES_OTHER_PROFILE_POSITIVE_OWN",flush=True)
    active="default"
    r,n=invoke(profile="secondary",session_id="c")
    assert n==1 and r["success"]
    active="secondary";interactive=True
    r,n=invoke(profile="default",session_id="a")
    assert n==1 and r["success"]
    print("OBSERVED_NATIVE_ROOT_AND_LOCAL_INTERACTIVE_CROSS_PROFILE_POLICY",flush=True)
    r,n=invoke(profile="secondary",query="shared",current_session_id="c")
    assert n==1 and r["current_session_id"] is None
    print("OBSERVED_EXPLICIT_PROFILE_RESETS_CURRENT_SESSION_ARGUMENT",flush=True)
    assert before=={n:gitblob((h/"state.db").read_bytes()) for n,h in homes.items()}
    assert opened==closed
    print("OWN_READ_ONLY_DB_BYTES_UNCHANGED_HANDLES_CLOSED",len(opened),flush=True)
assert not root.exists()
print("OWN_FIXTURE_CLEANUP_TRUE",flush=True)
print("PASS_SCOPE_F16_SESSION_RECALL_ROUTING_EXCERPTS_SQLITE_FIXTURE=8/8",flush=True)
