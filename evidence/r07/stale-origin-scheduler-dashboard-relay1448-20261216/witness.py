"""DEV only: actual scheduler heartbeat and persisted blocked row, no service."""
import hashlib, json, sqlite3, sys, tempfile, os
from pathlib import Path
PINS={
 "jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
 "jarvis/__main__.py":"2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
 "jarvis/core.py":"cdb44c1bc49caad04ea0dced00fd09ca143c688e",
 "jarvis/supervisor.py":"019d1394bb5ce0b2bfd39ee0a80a2475bdf6604d",
 "jarvis/daemon.py":"e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
 "jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
 "jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
 "jarvis/pilot.py":"9f36c0d420620c9ff4ff3a883047d98063b44ff0",
 "jarvis/dashboard.py":"6e94dd4620dd80697ead93c5fe604c7777a07981",
 "test_supervisor.py":"5113c36aaec67afd23169413f7a253ce60b92566",
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
root=Path(__file__).resolve().parent
print("WITNESS",blob(Path(__file__).read_bytes()),"PID",os.getpid(),"PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,flush=True)
for path,pin in PINS.items():
    actual=blob((root/path).read_bytes());assert actual==pin,(path,actual,pin)
    print("PIN",path,actual,flush=True)
sys.path.insert(0,str(root))
from jarvis.core import Store
from jarvis.supervisor import Supervisor
from jarvis.daemon import serve
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot, render
from test_supervisor import SupervisorTests as Fixture
def tile(h,label,n):
    assert f'{label}<div class="num">{n}</div>' in h,(label,n)
def check(label):
    print("PASS",label,flush=True)

with tempfile.TemporaryDirectory(prefix="r07-stale-origin-consumer-",dir=root) as scratch:
    base=Path(scratch); home=base/"synthetic-stale-origin";home.mkdir()
    (home/"repos").mkdir(); (home/"cache").mkdir()
    p="synthetic-alpha"
    (home/"catalog.json").write_text(json.dumps({"projects":[{"project":p,"repo":p}]}))
    w=Workspace(home.name,base=base)
    # Reuse only the pinned fixture helper methods, not any maintained test.
    f=Fixture();f.repos=w.repos;f.data=b"alpha\nbeta\n"
    memory,repo,specs=f.create(p,two=False)
    with Store(w.db,w.cache,create=True) as store:
        admitted=Supervisor(store,[memory]).admit_next()
        assert admitted["status"]=="ADMITTED";ident=admitted["task_id"]
        old=memory.snapshot()
        (repo/"unrelated.txt").write_text("synthetic note")
        f.write_commit(repo,p,specs,"unrelated change")
        new=memory.snapshot()
        assert old.commit!=new.commit and old.manifest_blob==new.manifest_blob and old.tasks[0].blob==new.tasks[0].blob
    seen=[];reader_calls=[]
    def forbidden(*args):
        reader_calls.append(1)
        raise AssertionError("stale task reached reader")
    def step(store):
        result=Supervisor(store,[memory]).cycle(document_observer=forbidden)
        seen.append(result)
        return result
    # Synchronous bounded function call, not a deployed service; only this fixture DB.
    first=serve(w.db,w.cache,0.1,2,1,step=step)
    assert len(seen)==2 and not reader_calls
    assert seen[0]["execution"]["status"]=="BLOCK" and seen[0]["execution"]["reason"]=="DOCUMENT_SCOPE_PRE_EFFECT_REFUSED"
    assert seen[1]["execution"]["status"]=="IDLE_NO_ADMISSIBLE_WORK"
    assert seen[1]["admission"]["blocks"]==[]
    assert first["phase"]=="EXITED" and first["reason"]=="WAKE_LIMIT" and first["last_result"]=="IDLE_NO_ADMISSIBLE_WORK"
    assert first["blocked"]==1 and first["verified"]==0 and first["last_admission"]["blocks"]==[]
    check("1 actual cycle BLOCK then IDLE persists bounded daemon heartbeat")
    with Store(w.db,w.cache) as store:
        before=store.status(); s,at=_read_snapshot(w);h=render(s,read_at=at)
        assert before==store.status()
    row=next(t for t in s["tasks"] if t["id"]==ident)
    assert row["status"]=="BLOCK" and row["reason"]=="DOCUMENT_SCOPE_PRE_EFFECT_REFUSED" and row["generation"]==1
    assert s["receipts"]==[] and s["scheduler_last_observation"]==first
    tile(h,"Blocages/PARK",1);tile(h,"Tâches vérifiées",0);tile(h,"Reçus",0)
    assert "EXITED / WAKE_LIMIT" in h and "Statut enregistré : BLOCK" in h
    assert "Présence réelle du processus : UNKNOWN" in h and "quiescence non attestée" in h
    check("2 real Workspace and renderer preserve durable BLOCK despite idle cycle")
    # Restart bounded scheduler on same blocked fixture. No requeue/rearm of task.
    second=serve(w.db,w.cache,0.1,1,1,step=step)
    assert second["instance"]!=first["instance"] and second["blocked"]==0 and second["verified"]==0
    assert second["last_result"]=="IDLE_NO_ADMISSIBLE_WORK" and second["last_admission"]["blocks"]==[]
    assert len(seen)==3 and not reader_calls
    with Store(w.db,w.cache) as store:
        before=store.status();s2,at2=_read_snapshot(w);h2=render(s2,read_at=at2)
        assert store.status()==before
        assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED' AND task_id=?",(ident,)).fetchone()[0]==1
    assert next(t for t in s2["tasks"] if t["id"]==ident)==row
    assert s2["receipts"]==[] and s2["scheduler_last_observation"]==second
    tile(h2,"Blocages/PARK",1);tile(h2,"Tâches vérifiées",0);tile(h2,"Reçus",0)
    assert "Statut enregistré : BLOCK" in h2 and "Présence réelle du processus : UNKNOWN" in h2
    check("3 new scheduler instance with zero transient blocks does not erase durable block")
    assert "Motif enregistré : UNKNOWN (motif absent ou non reconnu)" in h2
    assert "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED" not in h2
    assert row["reason"]=="DOCUMENT_SCOPE_PRE_EFFECT_REFUSED"
    print("BOUNDARY exact persisted reason is in JSON state, generic UNKNOWN in HTML; no new authority",flush=True)
assert not Path(scratch).exists()
print("RESULT 3/3 CHECKPOINTS PASS; one new composed scenario; fixture cleaned",flush=True)
