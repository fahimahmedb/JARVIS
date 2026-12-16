"""M05 synthetic global STOP scope and quarantine display, no server or network."""
import hashlib,sys,sqlite3,tempfile,json,os
from pathlib import Path
def git_blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
print("PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,"PID",os.getpid(),flush=True)
root=Path(__file__).resolve().parent
for name,pin in PINS.items():
    assert git_blob((root/"jarvis"/name).read_bytes())==pin
    print("PIN",name,pin,flush=True)
sys.path.insert(0,str(root))
from jarvis.core import Store, Refusal, digest, observe
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot,render
def task(snap,ident):return next(t for t in snap["tasks"] if t["id"]==ident)
def pflags(snap):return {p["id"]:p["stopped"] for p in snap["projects"]}
def section(body,project):return body.split(f"<h2>{project}</h2>",1)[1].split("</section>",1)[0]
def read(store,w):
    before=store.status()
    snap,at=_read_snapshot(w)
    body=render(snap,read_at=at)
    assert at>0 and before==store.status()
    return snap,body
with tempfile.TemporaryDirectory(prefix="m05-global-stop-fixture-",dir=root) as scratch:
    base=Path(scratch); w=base/"synthetic-global-stop";w.mkdir()
    (w/"repos").mkdir();(w/"cache").mkdir()
    projects=["synthetic-a","synthetic-b","synthetic-c"]
    (w/"catalog.json").write_text(json.dumps({"projects":[{"project":p,"repo":p+"-repo"} for p in projects]}))
    payload=b"synthetic scope fixture\n";(w/"cache"/"fixture.txt").write_bytes(payload)
    workspace=Workspace(w.name,base=base)
    with Store(workspace.db,workspace.cache,create=True) as store:
        ids={p:store.submit(p,"sha256","fixture.txt",digest(payload),digest(payload),label=p)["task_id"] for p in projects}
        a,b,c=projects
        store.stop(a,True)
        lease=store.claim("worker-b",allowed_projects=(b,))
        assert lease["id"]==ids[b]
        initial,html=read(store,workspace)
        assert not initial["global_stop"] and pflags(initial)=={a:1,b:0,c:0}
        assert "STOP projet enregistré" in section(html,a) and "STOP global applicable" not in html
        assert "aucun arrêt propre au projet enregistré" in section(html,b)
        assert task(initial,ids[b])["status"]=="LEASED"
        print("PASS 1 local scope and active fixture lease",flush=True)
        store.stop(None,True)
        stopped,html=read(store,workspace)
        assert stopped["global_stop"] and pflags(stopped)=={a:1,b:0,c:0}
        assert all("STOP global applicable" in section(html,p) for p in projects)
        assert "STOP projet enregistré" in section(html,a) and "STOP projet enregistré" not in section(html,b)
        blocked=task(stopped,ids[b]);assert blocked["status"]=="BLOCK" and blocked["reason"]=="STOP_EFFECT_OUTCOME_UNKNOWN"
        assert "Motif enregistré : STOP_EFFECT_OUTCOME_UNKNOWN" in section(html,b)
        assert "quiescence non attestée" in html and not stopped["receipts"]
        assert all(store.claim("worker-x",allowed_projects=(p,)) is None for p in projects)
        print("PASS 2 registered global scope dominates all projects; quarantine and zero receipts",flush=True)
        store.stop(None,False)
        resumed,html=read(store,workspace)
        assert not resumed["global_stop"] and pflags(resumed)=={a:1,b:0,c:0}
        assert "STOP global applicable" not in html and "STOP projet enregistré" in section(html,a)
        assert "aucun arrêt propre au projet enregistré" in section(html,b)
        assert task(resumed,ids[b])==blocked and "STOP_EFFECT_OUTCOME_UNKNOWN" in section(html,b)
        assert store.claim("worker-x",allowed_projects=(a,)) is None
        assert store.claim("worker-x",allowed_projects=(b,)) is None
        try:store.finish(lease,observe(workspace.cache,"sha256","fixture.txt"))
        except Refusal as e:assert str(e)=="STALE_OR_STOPPED_LEASE"
        else:raise AssertionError("stale fixture lease accepted")
        print("PASS 3 synthetic global resume retains local STOP and ambiguous quarantine",flush=True)
        clease=store.claim("worker-c",allowed_projects=(c,));assert clease["id"]==ids[c]
        end,html=read(store,workspace)
        assert task(end,ids[c])["status"]=="LEASED" and task(end,ids[b])==blocked
        assert "Statut enregistré : LEASED" in section(html,c) and "STOP projet enregistré" in section(html,a)
        assert 'Tâches vérifiées<div class="num">0</div>' in html and 'Reçus<div class="num">0</div>' in html
        assert not end["receipts"]
        print("PASS 4 independent C can claim; dashboard never claims completion or mutates store",flush=True)
assert not Path(scratch).exists()
print("RESULT 4/4 CHECKPOINTS PASS; one composed scenario; fixture cleaned",flush=True)
