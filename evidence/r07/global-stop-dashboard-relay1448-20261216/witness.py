"""New DEV composition: global STOP plus pre-existing project STOP, no real service."""
import hashlib, json, sqlite3, sys, tempfile, re, os
from pathlib import Path
PINS = {
 "__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
 "__main__.py":"2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
 "core.py":"4d34003bc6218bf993a6ebe2a93743733f6a1cf5",
 "daemon.py":"e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
 "memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
 "model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
 "supervisor.py":"d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea",
 "pilot.py":"9f36c0d420620c9ff4ff3a883047d98063b44ff0",
 "dashboard.py":"6e94dd4620dd80697ead93c5fe604c7777a07981",
}
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
root=Path(__file__).resolve().parent
print("WITNESS",blob(Path(__file__).read_bytes()),"PID",os.getpid(),"PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,flush=True)
for name, expected in PINS.items():
    actual=blob((root/"jarvis"/name).read_bytes())
    assert actual==expected,(name,actual,expected)
    print("PIN",name,actual,flush=True)
sys.path.insert(0,str(root))
from jarvis.core import Store, Refusal, digest, observe
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot, render

def task(s,i):
    return next(t for t in s["tasks"] if t["id"]==i)
def tile(h,label,n):
    assert f'{label}<div class="num">{n}</div>' in h,(label,n)
def section(h,p):
    return h.split(f"<section><h2>{p}</h2>",1)[1].split("</section>",1)[0]
def snapshot(w,store):
    before=store.status()
    s,at=_read_snapshot(w)
    assert at>0
    h=render(s,read_at=at)
    assert store.status()==before
    assert "quiescence non attestée" in h and "Présence réelle du processus : UNKNOWN" in h
    return s,h
def stale(store,w,lease):
    try:
        store.finish(lease,observe(w.cache,"sha256","fixture.txt"))
    except Refusal as e:
        assert str(e)=="STALE_OR_STOPPED_LEASE",str(e)
    else:
        raise AssertionError("stale lease accepted")
def submit(store,p,label):
    return store.submit(p,"sha256","fixture.txt",digest(payload),digest(payload),label=label)["task_id"]
def check(label):
    print("PASS",label,flush=True)

with tempfile.TemporaryDirectory(prefix="r07-global-stop-",dir=root) as scratch:
    base=Path(scratch); home=base/"synthetic-global-stop";home.mkdir()
    (home/"repos").mkdir(); (home/"cache").mkdir()
    names=("synthetic-a","synthetic-b","synthetic-c")
    (home/"catalog.json").write_text(json.dumps({"projects":[{"project":p,"repo":"synthetic-repo-"+p} for p in names]}))
    payload=b"only synthetic global stop fixture\n"
    (home/"cache"/"fixture.txt").write_bytes(payload)
    w=Workspace(home.name,base=base)
    with Store(w.db,w.cache,create=True) as store:
        a=submit(store,names[0],"A")
        b=submit(store,names[1],"B")
        c=submit(store,names[2],"C")
        l=store.claim("worker-c",allowed_projects=(names[2],));assert l["id"]==c
        assert store.finish(l,observe(w.cache,"sha256","fixture.txt"))["status"]=="DONE_VERIFIED"
        store.stop(names[0],True)
        l=store.claim("worker-b",allowed_projects=(names[1],));assert l["id"]==b
        s,h=snapshot(w,store)
        assert not s["global_stop"] and task(s,a)["status"]=="PENDING" and task(s,b)["status"]=="LEASED"
        assert "STOP projet enregistré" in section(h,names[0])
        assert "aucun arrêt propre au projet enregistré" in section(h,names[1])
        assert "STOP global applicable" not in h
        tile(h,"Tâches vérifiées",1);tile(h,"Reçus",1);tile(h,"Blocages/PARK",0)
        check("1 pre-existing project STOP distinct from global state, prior receipt")
        store.stop(None,True)
        s,h=snapshot(w,store); row=task(s,b)
        assert s["global_stop"] and row["status"]=="BLOCK" and row["reason"]=="STOP_EFFECT_OUTCOME_UNKNOWN"
        assert row["generation"]==l["generation"]+1 and row["owner"] is None
        assert task(s,a)["status"]=="PENDING" and task(s,c)["status"]=="DONE_VERIFIED"
        assert len(s["receipts"])==1 and s["receipts"][0]["task_id"]==c
        assert "STOP global applicable · STOP projet enregistré" in section(h,names[0])
        for p in names[1:]:
            assert "STOP global applicable · aucun arrêt propre au projet enregistré" in section(h,p)
        assert "STOP_EFFECT_OUTCOME_UNKNOWN" in section(h,names[1])
        assert store.claim("blocked-worker",allowed_projects=names) is None
        stale(store,w,l)
        tile(h,"Tâches vérifiées",1);tile(h,"Reçus",1);tile(h,"Blocages/PARK",1)
        check("2 global STOP applies to all, quarantines prior lease, no extra success")
        store.stop(None,False)
        s,h=snapshot(w,store)
        assert not s["global_stop"] and task(s,b)==row
        assert "STOP global applicable" not in h
        assert "STOP projet enregistré" in section(h,names[0])
        assert "STOP_EFFECT_OUTCOME_UNKNOWN" in section(h,names[1])
        assert store.claim("blocked-a",allowed_projects=(names[0],)) is None
        assert store.claim("blocked-b",allowed_projects=(names[1],)) is None
        stale(store,w,l)
        tile(h,"Tâches vérifiées",1);tile(h,"Reçus",1);tile(h,"Blocages/PARK",1)
        check("3 global resume does not clear recorded project STOP or quarantine")
        store.stop(names[0],False)
        la=store.claim("worker-a",allowed_projects=(names[0],));assert la["id"]==a
        assert store.finish(la,observe(w.cache,"sha256","fixture.txt"))["status"]=="DONE_VERIFIED"
        s,h=snapshot(w,store)
        assert task(s,b)==row and {x["task_id"] for x in s["receipts"]}=={a,c}
        assert store.claim("blocked-b",allowed_projects=(names[1],)) is None
        assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED' AND task_id=?",(b,)).fetchone()[0]==1
        assert "STOP_EFFECT_OUTCOME_UNKNOWN" in section(h,names[1])
        assert "STOP projet enregistré" not in h
        tile(h,"Tâches vérifiées",2);tile(h,"Reçus",2);tile(h,"Blocages/PARK",1)
        check("4 explicit synthetic project resume permits A, never retries B")
assert not Path(scratch).exists()
print("RESULT 4/4 CHECKPOINTS PASS; one new composed scenario; fixture cleaned",flush=True)
