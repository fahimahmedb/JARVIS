"""Independent read-only checks of the persisted synthetic database bytes."""
import hashlib,json,sqlite3
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1]
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def scan(p):
    with closing(sqlite3.connect(p.resolve().as_uri()+"?mode=ro",uri=True)) as c:
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA query_only=ON")
        assert c.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
        assert not c.execute("PRAGMA foreign_key_check").fetchall()
        def rows(q):return [dict(x) for x in c.execute(q)]
        tasks=rows("SELECT id,status,assignee,body,completion_contract,acceptance_revision,current_run_id,tenant,session_id,workspace_kind,workspace_path FROM tasks ORDER BY id")
        events=rows("SELECT id,task_id,run_id,kind,payload,created_at FROM task_events ORDER BY id")
        runs=rows("SELECT id,task_id,profile,status,outcome,summary,started_at,ended_at FROM task_runs ORDER BY id")
        links=rows("SELECT parent_id,child_id FROM task_links ORDER BY parent_id,child_id")
        triggers=rows("SELECT name,sql FROM sqlite_master WHERE type='trigger' ORDER BY name")
        return {"sha256":sha(p),"bytes":p.stat().st_size,"integrity_check":"ok","foreign_key_check":[],"journal_mode":c.execute("PRAGMA journal_mode").fetchone()[0],"tasks":tasks,"events":events,"runs":runs,"links":links,"triggers":triggers,"comments":rows("SELECT task_id,author,body FROM task_comments ORDER BY id"),"subscriptions":rows("SELECT task_id,platform,chat_id,chat_type,notifier_profile,delivery_mode,last_event_id FROM kanban_notify_subs ORDER BY task_id,chat_id")}
def event(obj,t,k):return [x for x in obj["events"] if x["task_id"]==t and x["kind"]==k]
def task(obj,t):return next(x for x in obj["tasks"] if x["id"]==t)
def assert_positive(obj,t,owner,head,negative=0):
    a=event(obj,t,"pr_acceptance")
    assert len(a)==negative+1
    good=[x for x in a if json.loads(x["payload"])["ok"]]
    assert len(good)==1
    p=json.loads(good[0]["payload"])
    assert p["head_sha"]==head and p["ownership"]["assignee"]==owner and p["ownership"]["task_id"]==t
    assert len(event(obj,t,"completed"))==1
    assert len([r for r in obj["runs"] if r["task_id"]==t and r["outcome"]=="completed" and r["ended_at"] is not None])==1
    assert task(obj,t)["status"]=="done"
files=sorted((ROOT/"out/cases").glob("*.sqlite"))+sorted((ROOT/"out/fanout").glob("*.sqlite"))
d={str(p.relative_to(ROOT/"out")):scan(p) for p in files}
assert len(d)==12,len(d)
for k in ("cases/migration-0.sqlite","cases/migration-1.sqlite"):
    x=d[k]
    assert len(x["triggers"])==2 and len(x["runs"])==2
    assert len(event(x,"legacy-history","pr_acceptance"))==1 and len(event(x,"legacy-history","completed"))==1
    assert task(x,"legacy-live")["current_run_id"]==2
    assert all(t["acceptance_revision"] for t in x["tasks"])
assert_positive(d["cases/concurrent.sqlite"],"race","qa","e"*40)
for t,owner,head,neg in (("owner","reviewer","f",0),("body","qa","9",0),("stable","qa","c",0),("negative","qa","8",1)):
    assert_positive(d["cases/restart.sqlite"],t,owner,head*40,neg)
assert_positive(d["cases/crash-before.sqlite"],"crash","qa","7"*40)
assert_positive(d["cases/crash-after.sqlite"],"crash","qa","d"*40)
assert_positive(d["cases/parent.sqlite"],"child","qa","6"*40)
assert_positive(d["cases/change-on-restart.sqlite"],"changed","reviewer","3"*40)
assert_positive(d["cases/change-on-restart.sqlite"],"witness","qa","2"*40)
for k in ("nominal","rollback","concurrent"):
    x=d["fanout/"+k+".sqlite"]
    de=event(x,"root","decomposed")
    assert len(x["tasks"])==4 and len(x["links"])==4 and len(de)==1
    assert set(json.loads(de[0]["payload"])["child_ids"])=={t["id"] for t in x["tasks"] if t["id"]!="root"}
    assert len(x["subscriptions"])==4 and len(x["comments"])==1
x=d["fanout/invalid.sqlite"]
assert len(x["tasks"])==1 and not x["links"] and not x["events"] and not x["comments"]
print(json.dumps({"verdict":"PASS_READONLY_SQLITE","databases":len(d),"scope":"synthetic native SQLite rows only","files":d},indent=2,sort_keys=True))
