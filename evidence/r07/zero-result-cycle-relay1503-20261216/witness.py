"""DEV only; distinct zero-valued line-count result vs absent page evidence.
Frozen criteria: on historical M03 exact Store/Supervisor already tested in prior
lots, synthetic local Git repos with empty documents, one acquisition per task.
M04 produces actual checked empty index-0 sentinel using local GitMemory and
real fixture lease guard. A: Supervisor verifies complete page and Store.finish
independently observes zero, persists exactly one typed zero receipt.
B: same valid M04 page produced but omitted at observer seam; Supervisor refuses
coverage, terminal BLOCK, no receipt. Actual read-only M05 Workspace/dashboard
must show 1 verified, 1 receipt, 1 BLOCK, no added claims or state mutation.
No citation needed for line-count task; prior M06 empty-source refusal reused,
not executed. Historical subject only; current M03 candidate and stale-origin
work not touched. No model, native registry, real project, service or network.
"""
import hashlib,json,os,pathlib,re,sqlite3,subprocess,sys,tempfile
root=pathlib.Path(__file__).resolve().parent
pins={
 "jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
 "jarvis/__main__.py":"2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
 "jarvis/core.py":"cdb44c1bc49caad04ea0dced00fd09ca143c688e",
 "jarvis/supervisor.py":"019d1394bb5ce0b2bfd39ee0a80a2475bdf6604d",
 "jarvis/daemon.py":"e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
 "jarvis/memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56",
 "jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
 "jarvis/pilot.py":"9f36c0d420620c9ff4ff3a883047d98063b44ff0",
 "jarvis/dashboard.py":"6e94dd4620dd80697ead93c5fe604c7777a07981",
 "jarvis/hermes_document.py":"c23e7d688a330862a7617a2e52765e6b1a83c19a"
}
def blob(b):
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
for p,h in pins.items(): assert blob((root/p).read_bytes())==h,p
print("WITNESS",blob(pathlib.Path(__file__).read_bytes()),"PINS_BEFORE",len(pins),"PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,"PID",os.getpid(),flush=True)
assert os.environ.get("GIT_ALLOW_PROTOCOL")=="file"
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
sys.path.insert(0,str(root))
from jarvis.core import Store,digest
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot,render
from jarvis.hermes_document import document_result,_checked_projection
def git(repo,*args):
    return subprocess.check_output(["git","-c","user.name=Fixture","-c","user.email=fixture@local.invalid","-c","core.hooksPath=/dev/null",*args],cwd=repo,text=True,timeout=10).strip()
def fixture(w,p,label):
    repo=w.repos/p;repo.mkdir()
    git(repo,"init","-q","-b","main")
    (repo/"evidence.txt").write_bytes(b"")
    spec=dict(op="line_count",name="evidence.txt",expected=0,source_sha=digest(b""),label=label,priority=20,capability="local")
    (repo/"jarvis.json").write_text(json.dumps({"project":p,"tasks":[spec]}))
    git(repo,"add","-A");git(repo,"commit","-qm","synthetic empty source")
    return GitMemory(w.repos,p,p),repo
def find(snapshot,ident):
    return next(t for t in snapshot["tasks"] if t["id"]==ident)
def article(html,label):
    xs=[a for a in re.findall(r"<article>.*?</article>",html,re.S) if "<b>"+label+"</b>" in a]
    assert len(xs)==1,(label,len(xs))
    return xs[0]
with tempfile.TemporaryDirectory(prefix="r07-zero-result-cycle-",dir=root) as td:
    base=pathlib.Path(td);home=base/"synthetic-zero-result";home.mkdir()
    (home/"repos").mkdir();(home/"cache").mkdir()
    (home/"catalog.json").write_text(json.dumps({"projects":[{"project":p,"repo":p} for p in ("synthetic-alpha","synthetic-beta")]}))
    w=Workspace(home.name,base=base)
    a,ar=fixture(w,"synthetic-alpha","ZERO_COUNT_FIXTURE")
    b,br=fixture(w,"synthetic-beta","MISSING_SENTINEL_FIXTURE")
    seen=[]
    def observer(memory,omit=False):
        def read(grant,claim):
            lease,running=claim
            assert grant.project==memory.project and running() is True
            path=grant.sources[0][0]
            args={"commit":grant.commit,"path":path,"index":0}
            row=document_result(grant,args,memory.read_document,running)
            page=json.loads(_checked_projection(grant,args,row))
            assert page["source_bytes"]==page["segment_count"]==page["index"]==page["start"]==page["end"]==0
            assert page["text"]=="" and page["source_blob"]==blob(b"")
            assert page["source_sha256"]==page["segment_sha256"]==digest(b"")
            seen.append((lease["id"],grant.project,running))
            return [] if omit else [page]
        return read
    with Store(w.db,w.cache,create=True) as store:
        good=Supervisor(store,[a]).cycle(document_observer=observer(a))
        assert good["admission"]["status"]=="ADMITTED" and good["execution"]["status"]=="DONE_VERIFIED",good
        assert good["document_observation"]["status"]=="PAGES_VERIFIED"
        aid=good["execution"]["task_id"];assert seen[0][0]==aid and seen[0][2]() is False
        state=store.status();assert len(state["receipts"])==1
        rec=state["receipts"][0];ev=json.loads(rec["evidence"])
        assert rec["task_id"]==aid and ev["op"]=="line_count"
        assert type(ev["result"]) is int and ev["result"]==ev["expected"]==ev["source_bytes"]==0
        assert ev["source_sha256"]==digest(b"")
        print("PASS 1 actual Git/M04 sentinel -> M03 independent finish -> typed zero receipt",flush=True)
        bad=Supervisor(store,[b]).cycle(document_observer=observer(b,True))
        assert bad["admission"]["status"]=="ADMITTED" and bad["execution"]["status"]=="BLOCK",bad
        assert bad["execution"]["reason"]=="PROPOSAL_MISMATCH"
        assert bad["document_observation"]=={"status":"REFUSED","reason":"DOCUMENT_COVERAGE_COUNT"},bad
        bid=bad["execution"]["task_id"];assert seen[1][0]==bid and seen[1][2]() is False
        before=store.status()
        assert len(seen)==2 and before["receipts"]==[rec] and find(before,bid)["status"]=="BLOCK"
        assert find(before,aid)["status"]=="DONE_VERIFIED"
        for ident in (aid,bid):
            assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED' AND task_id=?",(ident,)).fetchone()[0]==1
        print("PASS 2 same produced sentinel omitted -> coverage refusal and persisted BLOCK, no extra receipt",flush=True)
        snapshot,at=_read_snapshot(w);html=render(snapshot,read_at=at)
        assert snapshot["receipts"]==[rec] and store.status()==before
        assert "Statut enregistré : DONE_VERIFIED" in article(html,"ZERO_COUNT_FIXTURE")
        assert "Statut enregistré : BLOCK" in article(html,"MISSING_SENTINEL_FIXTURE")
        for label in ("Tâches vérifiées","Reçus","Blocages/PARK"):
            assert label+'<div class="num">1</div>' in html,label
        assert "Présence réelle du processus : UNKNOWN" in html
        assert git(ar,"status","--porcelain")==git(br,"status","--porcelain")==""
        print("PASS 3 M05 read-only dashboard reports 1 verified/1 receipt/1 block without mutation",flush=True)
    with Store(w.db,w.cache) as reopened:
        again=reopened.status()
        assert again==before and json.loads(again["receipts"][0]["evidence"])["result"]==0
        assert find(again,bid)["reason"]=="PROPOSAL_MISMATCH"
    print("PASS 4 reopened SQLite retains exact typed zero and distinct block",flush=True)
assert not pathlib.Path(td).exists()
for p,h in pins.items(): assert blob((root/p).read_bytes())==h,p
print("RESULT=PASS_SCOPE_R07_ZERO_RESULT_CYCLE_4_OF_4 PINS_AFTER=10 FIXTURE_CLEANED",flush=True)
