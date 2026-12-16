"""R07 selected composition; synthetic DEV only, one nominal and one distinct
citation-refusal control. Exact M03 selected runtime, M04 selected controller,
native registry slice, M06 verifier, M05 parser/presentation. No real service,
model, network, credential, project, STOP, deployment or authority changes.
M03's 81 tests and M04/M06/M05 historical witnesses are not replayed.
"""
import base64, hashlib, json, os, pathlib, stat, subprocess, sys, types
from unittest.mock import patch

ROOT=pathlib.Path(__file__).resolve().parent
PINS={
  "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
  "jarvis/core.py": "b9b480dbcf5847aefcf73803223a67473f65b57d",
  "jarvis/supervisor.py": "4be0ec9cee0976e6d5ea779a7c73b6a48155864f",
  "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
  "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
  "jarvis/model_transport.py": "5f983cca66650e0220566db8828c92eacc3e0a54",
  "jarvis/daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
  "jarvis/worker.py": "faae855751db9840e679b4903907d3e3837439d1",
  "jarvis/__main__.py": "2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
  "tests/test_core.py": "2ed196168e2d2e905e7a651cfa4942d1ed564b64",
  "tests/test_supervisor_baseline.py": "37583190fb482d00ae8ef444d3c5fddec15e03ca",
  "tests/test_supervisor.py": "5113c36aaec67afd23169413f7a253ce60b92566",
  "tests/test_daemon.py": "25332a4771cedabe52c616ff0f85a013097915fb",
  "tests/test_worker.py": "1c537b622be520621c0d10fd073dd10464c26426",
  "jarvis/hermes_document.py": "0fb21b03a364f84774ef4c25f3697fefb11547b9",
  "jarvis/m04_controller.py": "e889241d713dd20ecf318f9bae331b2a0afd3cd5",
  "jarvis/github_document.py": "2f217d42895268b0c5db85541fe0c1342349d387",
  "tools/m06_l10_native_find_dev.py": "b378c99e4814f1982f9f681756fd27730f98653a",
  "tools/m06_l10_transferred_receipt_dev.py": "e494599e204e6dbd5f1a30ae8210a467f2412a6a",
  "tools/m06_l10_receipt_dev.py": "c6dad37397d7aa2853b3b05822baff6bb5d619f8",
  "tools/recovered_skill_guards.py": "33bf7ffaeac5e7147f5584022d64919c3bed4c21",
  "deploy/hermes/upstream-reference/MANIFEST.json": "f74b68036915ae1d359068860e4eebada03d9fe6",
  "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py": "e824ef56bb7b4092e82c80af9cac0c957abd2caf",
  "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py": "072f4680c4fdf8059ca68c7930f303023ee92411",
  "tools/registry.py": "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
  "tools/arg_validation.py": "d1084f91c1c7c5f24e129d0b8a407d164aa27288",
  "m05-consultation-summary.ts": "920e255b6fe025a6c6880050775bdf6d9957e330",
  "m05-consultation-core.ts": "b98e569f635597d8f5cf5a63660de4f85ee58592"
}
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def rehash():
    for path,sha in PINS.items():
        assert blob((ROOT/path).read_bytes())==sha,path
    return len(PINS)
assert sys.flags.isolated and __debug__
print("PINS_BEFORE",rehash(),"PYTHON",sys.version.split()[0],flush=True)
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts"))
# Minimal existing registry import shims, not full Hermes boot.
tools_pkg=types.ModuleType("tools")
tools_pkg.__path__=[str(ROOT/"tools")]
sys.modules["tools"]=tools_pkg
hermes_home=ROOT/"hermes-home"
hermes_home.mkdir(mode=0o700)
os.environ["HERMES_HOME"]=str(hermes_home)
def home_key(path=None):
    return os.path.normcase(str(pathlib.Path(path if path is not None else hermes_home).expanduser().resolve()))
constants=types.ModuleType("hermes_constants")
constants.hermes_home_key=home_key
constants.normalize_scope=lambda scope:home_key(scope) if scope is not None else None
sys.modules["hermes_constants"]=constants
context=types.ModuleType("tools.context")
context.hosted_tool_refusal=lambda name:None
context.run_async=lambda awaitable:None
sys.modules["tools.context"]=context
from jarvis.core import Store,Refusal,digest
from jarvis.memory import GitMemory,verify_document_pages,document_page
from jarvis.supervisor import Supervisor,origin_for,task_id
from jarvis import m04_controller
from tools import registry as native
from tools.m06_l10_native_find_dev import verify_find_many_receipt

PATH="evidence.txt"
QUERIES=["alpha","delta"]
QUOTES=["alpha beta gamma","delta epsilon zeta"]
RAW=b"first alpha beta gamma\n"+b"x"*17000+b"\nsecond delta epsilon zeta\n"
EXPECTED_SHA=digest(RAW)
def git(repo,*args):
    return subprocess.check_output(["git","-c","user.name=R07 fixture","-c","user.email=fixture@local.invalid",
        "-c","core.hooksPath=/dev/null","-c","protocol.allow=never",*args],cwd=repo,timeout=5).decode().strip()

def scenario(project,negative):
    root=ROOT/project;root.mkdir(mode=0o700)
    repos=root/"repos";repos.mkdir()
    repo=repos/project;repo.mkdir()
    git(repo,"init","-q","-b","main")
    (repo/PATH).write_bytes(RAW)
    manifest={"project":project,"tasks":[dict(op="sha256",name=PATH,expected=EXPECTED_SHA,
        source_sha=EXPECTED_SHA,label="R07 synthetic document",priority=20,capability="local")]}
    (repo/"jarvis.json").write_text(json.dumps(manifest),encoding="utf-8")
    git(repo,"add","-A");git(repo,"commit","-qm","fixture")
    memory=GitMemory(repos,project,project)
    snap=memory.snapshot()
    commit=git(repo,"rev-parse","HEAD")
    source_oid=git(repo,"rev-parse","HEAD:"+PATH)
    manifest_oid=git(repo,"rev-parse","HEAD:jarvis.json")
    tree=git(repo,"rev-parse","HEAD^{tree}")
    assert (snap.commit,snap.manifest_blob,snap.tasks[0].blob)==(commit,manifest_oid,source_oid)
    assert blob(RAW)==source_oid
    assert blob((repo/"jarvis.json").read_bytes())==manifest_oid
    # In-process Git Data GET double backed by the local synthetic object's bytes.
    fixture_repo="fixture-owner/fixture-repo"
    prefix="repos/"+fixture_repo+"/git/"
    objects={
        prefix+"ref/heads/main":{"ref":"refs/heads/main","object":{"type":"commit","sha":commit}},
        prefix+"commits/"+commit:{"sha":commit,"tree":{"sha":tree}},
        prefix+"trees/"+tree:{"sha":tree,"truncated":False,"tree":[
            {"path":PATH,"mode":"100644","type":"blob","sha":source_oid,"size":len(RAW)},
            {"path":"jarvis.json","mode":"100644","type":"blob","sha":manifest_oid,"size":(repo/"jarvis.json").stat().st_size}]},
        prefix+"blobs/"+source_oid:{"sha":source_oid,"size":len(RAW),"encoding":"base64",
            "content":base64.b64encode(RAW).decode("ascii")}
    }
    calls=[]
    def transport(repo_arg,gh,home,token,**kwargs):
        assert repo_arg==fixture_repo and kwargs["max_calls"]==128
        running=kwargs["is_running"]
        def get(endpoint):
            if running() is not True:raise Refusal("FIXTURE_REVOKED")
            if endpoint not in objects or len(calls)>=128:raise Refusal("FIXTURE_GET_REFUSED")
            calls.append(endpoint)
            return objects[endpoint]
        return get
    fixtures=root/"cache";fixtures.mkdir()
    store=Store(root/"state.sqlite",fixtures,create=True)
    supervisor=Supervisor(store,[memory])
    trace=[]; held=[]; citation_receipts=[]; wire_out=[]
    def observer(grant,claim):
        lease,running=claim
        held.append(dict(lease)); trace.append("OBSERVER")
        assert running() is True and grant.project==project
        assert grant.commit==commit and grant.sources==((PATH,source_oid),)
        origin=store.provenance(lease["id"])
        assert origin==origin_for(snap,snap.tasks[0])
        assert lease["id"]==task_id(project,snap.tasks[0].spec)
        assert origin["commit"]==commit and origin["source_blob"]==source_oid
        assert origin["manifest_blob"]==manifest_oid and origin["source_sha"]==EXPECTED_SHA
        assert store.status()["receipts"]==[]
        trace.append("ORIGIN_AND_EXISTING_LEASE")
        with m04_controller.guarded_native_document_controller_from_claim(
            supervisor,native,repo=fixture_repo,grant=grant,claim=claim,
            gh="fixture-no-process",home=str(hermes_home),token="fixture-placeholder",
            max_calls=128,wall_seconds=20) as (tool,guard):
            scope=native.current_session_tool_scope()
            assert stat.S_IMODE(os.stat(scope).st_mode)==0o700
            def dispatch(**args):
                v=json.loads(native.registry.dispatch(tool,{"path":PATH,"commit":commit,**args}))
                assert "error" not in v,v
                return v
            # Mandatory ordered full coverage before optional search.
            first=dispatch(index=0)
            assert first["segment_count"]==2
            pages=[first,dispatch(index=1)]
            verified=verify_document_pages(grant,PATH,pages)
            assert verified.sha256==EXPECTED_SHA
            assert b"".join(s.text.encode("utf-8") for s in verified.segments)==RAW
            # Independent local Git object read, not a reconstruction from search.
            local=memory.read_document(grant,PATH)
            assert pages==[document_page(local,i) for i in range(len(local.segments))]
            trace.append("COMPLETE_ORDERED_PAGES")
            wire=dispatch(find_many=list(QUERIES))
            assert [x["query"] for x in wire["searches"]]==QUERIES
            assert wire["source_blob"]==source_oid and wire["source_sha256"]==EXPECTED_SHA
            assert wire["controller_coverage"]=="COMPLETE_VERIFIED"
            assert wire["model_coverage"]=="EXCERPTS_ONLY"
            assert all((s["matching_lines"],s["shown"],s["omitted"])==(1,1,0) for s in wire["searches"])
            trace.append("LITERAL_BATCH")
            def current(g,p):
                return g==grant and p==PATH and memory.head()==commit and running() is True and guard() is True
            if negative:
                try:
                    verify_find_many_receipt(grant,PATH,QUERIES,QUERIES[1],QUOTES[0],pages,wire,current)
                except Refusal as exc:
                    assert str(exc)=="QUOTE_NOT_IN_RETURNED_EXCERPTS",str(exc)
                    trace.append("CITATION_REFUSED")
                    raise
                raise AssertionError("incorrect citation accepted")
            for q,quote in zip(QUERIES,QUOTES):
                r=verify_find_many_receipt(grant,PATH,QUERIES,q,quote,pages,wire,current)
                assert r["verified_search_query"]==q and r["verified_batch_query_count"]==2
                assert r["scope"]=="BOUND_TEXT_ONLY" and r["claim_status"]=="UNKNOWN" and r["authority_granted"] is False
                assert r["blob"]==source_oid and r["commit"]==commit
                citation_receipts.append(r)
            assert running() is True and store.status()["receipts"]==[]
            trace.append("CITATIONS_BEFORE_FINISH")
            wire_out.append(wire)
        assert native.registry.snapshot_registration(tool,scope=scope) is None
        assert not pathlib.Path(scope).exists()
        return pages
    real_finish=store.finish
    def finish(lease,proposal):
        assert len(held)==1 and lease==held[0]
        if negative:
            assert trace[-1]=="CITATION_REFUSED" and proposal is None and not citation_receipts
        else:
            assert trace[-1]=="CITATIONS_BEFORE_FINISH" and len(citation_receipts)==2
            assert proposal=={"result":EXPECTED_SHA,"source_sha256":EXPECTED_SHA,"source_bytes":len(RAW)}
        trace.append("FINISH")
        return real_finish(lease,proposal)
    try:
        with patch.object(m04_controller,"GhReadOnlyGet",transport), \
             patch.object(store,"claim",wraps=store.claim) as claim_spy, \
             patch.object(store,"finish",side_effect=finish) as finish_spy:
            result=supervisor.cycle(document_observer=observer)
        state=store.status()
        leased=store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]
        assert claim_spy.call_count==1 and finish_spy.call_count==1 and leased==1
        assert len(held)==1 and len(calls)<=128 and len(calls)>0
        if negative:
            assert result["execution"]["status"]=="BLOCK" and result["execution"]["reason"]=="PROPOSAL_MISMATCH"
            assert result["document_observation"]=={"status":"REFUSED","reason":"QUOTE_NOT_IN_RETURNED_EXCERPTS"}
            assert state["receipts"]==[]
        else:
            assert result["execution"]["status"]=="DONE_VERIFIED"
            assert result["document_observation"]["status"]=="PAGES_VERIFIED"
            assert len(state["receipts"])==1
            assert state["tasks"][0]["id"]==held[0]["id"]
        evidence={"scenario":project,"negative":negative,"result":result,"trace":trace,
          "claim_calls":claim_spy.call_count,"finish_calls":finish_spy.call_count,"leased_events":leased,
          "durable_receipt_count":len(state["receipts"]),"fixture_gets":len(calls),
          "commit":commit,"source_blob":source_oid,"manifest_blob":manifest_oid,"source_sha256":EXPECTED_SHA,
          "task_id":held[0]["id"],"lease_generation":held[0]["generation"],
          "citations":citation_receipts}
        print("SCENARIO",json.dumps(evidence,ensure_ascii=False),flush=True)
        return evidence,wire_out
    finally:
        store.close()

nominal,wire=scenario("r07nominal",False)
negative,_=scenario("r07negative",True)
assert len(wire)==1
# Exact selected M05 consumer reads the actual projection after durable finish.
# Its enclosing status is deliberately synthetic/UNKNOWN, not an actual Hermes status.
(ROOT/"wire.json").write_text(json.dumps(wire[0],ensure_ascii=False),encoding="utf-8")
(ROOT/"consumer.mjs").write_text(r"""
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {summarizeProjection,canDiscloseProjection,receiveConsultation,toggleProof,isProofOpen} from './m05-consultation-summary.ts'
import {parseConsultation} from './m05-consultation-core.ts'
const raw=readFileSync('wire.json','utf8'), d=JSON.parse(raw), sha=v=>createHash('sha256').update(v).digest('hex')
const s=summarizeProjection(d)
assert.equal(s.kind,'reported')
assert.deepEqual(s.searches.map(q=>q.query),['alpha','delta'])
assert.deepEqual(s.searches.map(q=>[q.matchingLines,q.shown,q.omitted]),[[1,1,0],[1,1,0]])
assert.deepEqual([s.modelReceipt,s.ownerReading,s.businessVerdict],['UNKNOWN','UNKNOWN','UNKNOWN'])
assert.equal(s.sourceBlob,d.source_blob)
assert.equal(canDiscloseProjection(d),true)
const scope=['fixture-fleet','r07nominal','fixture-profile']
const snap=parseConsultation({scope,status:{source:'PINNED_CLOSED_DEV',scope,source_sha256:'b'.repeat(64),captured_at:1,observed_at:2,freshness:'UNKNOWN',fleet_sentinel:'PRESENT_OBSERVED',profile_sentinel:'PRESENT_OBSERVED',raw_tasks:[],execution:'UNKNOWN',stop_barrier:'UNKNOWN',quiescence:'UNKNOWN',verified_completion:'UNKNOWN'},document:d,document_sha256:sha(raw),environment:'SYNTHETIC_DEV_ONLY',execution:'UNKNOWN',verified_completion:'UNKNOWN'})
assert.ok(snap)
const view={kind:'ready',snapshot:snap,documentFingerprint:sha(JSON.stringify(d))}
const p=receiveConsultation({view:{kind:'loading'},openKey:null},view)
assert.equal(isProofOpen(p),false)
assert.equal(isProofOpen(toggleProof(p,view)),true)
console.log('PASS_M05_ACTUAL_JOINT_WIRE_READBACK',process.version,'UNKNOWN_MODEL_OWNER_BUSINESS')
""",encoding="utf-8")
subprocess.run(["/usr/local/bin/node","--experimental-strip-types","consumer.mjs"],cwd=ROOT,check=True,timeout=15)
print("PINS_AFTER",rehash(),flush=True)
print("PASS_SCOPE_R07_SELECTED_SYNTHETIC_CYCLE_WITH_M06_BEFORE_FINISH_AND_M05_READBACK",flush=True)
