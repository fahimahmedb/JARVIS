"""M04 DEV: actual candidate FIND_MANY wire -> current M06 receipt verifier.
Reuse prior fixture scaffolding only; do not replay its 24+4 search cases.
"""
import pathlib, hashlib
ROOT=pathlib.Path(__file__).resolve().parent
def git_blob(data): return hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()
prior=(ROOT/"witness.py").read_bytes()
assert git_blob(prior)=="ef775322f5e39fb38d3be4e8e4c375b959392e3a"
# All preceding definitions, pins and audit guard, no previous fixture execution.
prefix,marker,tail=prior.decode().partition('f=GitHubReaderTests("test_exact_membership_and_pagination")')
assert marker and "BATCH_PERMUTATIONS=24/24" in tail and "BATCH_PERMUTATIONS=24/24" not in prefix
exec(compile(prefix,"witness-scaffolding","exec"),globals())
m06pins={
"tools/m06_l10_native_find_dev.py":"b378c99e4814f1982f9f681756fd27730f98653a",
"tools/m06_l10_transferred_receipt_dev.py":"e494599e204e6dbd5f1a30ae8210a467f2412a6a",
"tools/m06_l10_receipt_dev.py":"c6dad37397d7aa2853b3b05822baff6bb5d619f8",
"tools/recovered_skill_guards.py":"33bf7ffaeac5e7147f5584022d64919c3bed4c21",
"deploy/hermes/upstream-reference/MANIFEST.json":"f74b68036915ae1d359068860e4eebada03d9fe6",
"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py":"e824ef56bb7b4092e82c80af9cac0c957abd2caf",
"deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/_hermes_home.py":"072f4680c4fdf8059ca68c7930f303023ee92411"}
for p,h in m06pins.items():
    d=(ROOT/p).read_bytes()
    assert blob(d)==h,(p,blob(d),h)
    print("PIN",p,h,len(d),flush=True)
from jarvis.core import Refusal
from tools.m06_l10_native_find_dev import verify_find_many_receipt
f=GitHubReaderTests("test_exact_membership_and_pagination")
try:
    f.setUp()
    lines=["padding "*2047,"alpha BOUND-ALPHA unique","beta BOUND-BETA unique",
           "alpha beta SHARED-WITNESS","gamma BOUND-GAMMA unique","tail"]
    raw=("\n".join(lines)+"\n").encode()
    (f.repo/f.path).write_bytes(raw)
    f.git("add","-A"); f.git("commit","-qm","find-many receipt fixture")
    commit=f.git("rev-parse","HEAD").decode().strip()
    oid=f.git("rev-parse","HEAD:"+f.path).decode().strip()
    grant=DocumentGrant("synthetic-p",commit,((f.path,oid),))
    queries=["alpha","beta","gamma","absent"]
    selected=[("alpha","alpha BOUND-ALPHA unique",2),("beta","beta BOUND-BETA unique",3),
              ("gamma","gamma BOUND-GAMMA unique",5),("beta","alpha beta SHARED-WITNESS",4)]
    class LocalGet:
        def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout,is_running):
            assert repo=="fixture/project" and token=="fixture-not-a-credential" and max_calls==16
            self.running=is_running
        def __call__(self,endpoint):
            assert self.running() is True and len(f.calls)<16
            return f.get(endpoint)
    native=NativeDouble()
    args={"path":f.path,"commit":commit}
    with patch("jarvis.m04_controller.GhReadOnlyGet",LocalGet):
        with guarded_native_document_controller(native,repo="fixture/project",grant=grant,
                    gh="/synthetic/unused",home=str(f.root),token="fixture-not-a-credential",
                    max_calls=16,wall_seconds=60,is_running=lambda:True) as (name,running):
            handler=native.registry.get_entry(name).handler
            wire=handler(dict(args,find_many=queries))
            row=json.loads(wire)
            assert row["searches"]==[oracle(raw.decode(),q) for q in queries]
            assert row["segment_count"]==2 and len(f.calls)==7
            pages=[json.loads(handler(dict(args,index=i))) for i in range(2)]
            assert len(f.calls)==11
            assert "".join(p["text"] for p in pages).encode()==raw
            # Real local fixture HEAD plus synthetic in-process guard; not native authority.
            def current(g,p):
                return g==grant and p==f.path and running() is True and f.git("rev-parse","HEAD").decode().strip()==commit
            receipts=[]
            for query,quote,n in selected:
                rec=verify_find_many_receipt(grant,f.path,queries,query,quote,pages,row,current)
                assert rec["scope"]=="BOUND_TEXT_ONLY" and rec["claim_status"]=="UNKNOWN" and rec["authority_granted"] is False
                assert rec["quote"]==quote and rec["line"]==n and rec["context"]==lines[n-1]
                assert rec["verified_search_query"]==query and rec["verified_batch_query_count"]==4
                assert rec["model_coverage"]=="EXCERPTS_ONLY" and rec["controller_coverage"]=="COMPLETE_VERIFIED"
                assert rec["blob"]==oid and rec["text_sha256"]==hashlib.sha256(raw).hexdigest()
                receipts.append(rec)
                print("QUOTE_PASS",query,quote,n,flush=True)
            assert len(f.calls)==11
            # Ordinary functional challenge: a real quote from alpha must not be
            # attributed to the absent query in this unchanged batch.
            try:
                verify_find_many_receipt(grant,f.path,queries,"absent","alpha BOUND-ALPHA unique",pages,row,current)
            except Refusal as exc:
                assert str(exc)=="QUOTE_NOT_IN_RETURNED_EXCERPTS",str(exc)
                print("ABSENT_QUERY_QUOTE_REFUSED",flush=True)
            else: raise AssertionError("incorrect quote attribution")
            bundle={"fixture":{"project":grant.project,"commit":commit,"path":f.path,"blob":oid,"source_sha256":hashlib.sha256(raw).hexdigest()},
                    "queries":queries,"wire":wire,"page_meta":[{k:v for k,v in p.items() if k!="text"} for p in pages],"receipts":receipts}
            print("BUNDLE_JSON="+json.dumps(bundle,ensure_ascii=False,separators=(",",":")),flush=True)
            print("GET_TOTAL=11 BLOB_GET="+str(sum("/blobs/" in x for x in f.calls))+" BUDGET=16",flush=True)
            assert sum("/blobs/" in x for x in f.calls)==1
        assert not native.registry.entries
    assert counts["blocked"]==0
    print("CLEANUP=PASS",counts,flush=True)
finally: f.doCleanups()
print("RESULT=PASS_SCOPE_M04_FIND_MANY_WIRE_TO_M06_4_QUOTES_1_REFUSAL",flush=True)
