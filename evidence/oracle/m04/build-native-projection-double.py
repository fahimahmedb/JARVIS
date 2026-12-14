"""M04 DEV: build the projected AIAgent HTTP-double witness, never execute it here.
Reuse the exact existing M04 builder and M02 envelope; no real secret or model.
"""
from __future__ import annotations
import argparse, ast, hashlib, json
from pathlib import Path

PRIOR="evidence/oracle/m04/build-native-document-double.py"
PRIOR_BLOB="26aead148e0d5186dea75fe1de13393ed94675d2"
PROJECTED_BLOB="4857a3b005410efa0966114c4c3d4b968278a6fc"
MARKER="PASS_SCOPE_M04_NATIVE_PROJECTED_HTTP_DOUBLE_ONLY"
CONTROLLER=r'''
import os,sys,json,hashlib,secrets,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from jarvis.memory import GitMemory,DocumentGrant
from jarvis.hermes_document import document_result
from jarvis.model import strict_json
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
workspace=Path("/scratch/m04-fixture")
repo=workspace/"synthetic"
path="docs/etat.md"
oracle=Path("/scratch/m04-wire-fixture.json")
git_env={"PATH":"/usr/bin:/bin","HOME":"/scratch","LANG":"C","GIT_CONFIG_NOSYSTEM":"1",
         "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1"}
def git(*args):
    return subprocess.check_output(["/usr/bin/git","-c","protocol.allow=never",
           "-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c",
           "user.email=fixture@local.invalid",*args],cwd=repo,env=git_env,timeout=10).decode().strip()
mode=sys.argv[1:]
if mode==["--prepare"]:
    workspace.mkdir(mode=0o700);repo.mkdir(mode=0o700)
    dest=repo/path;dest.parent.mkdir()
    nonce=secrets.token_hex(16)
    first="BLOCK_LATE:"+nonce
    second="STOP:scoped"
    raw=b"x"*52000+b"\n"+first.encode()+b"\n"+second.encode()+b"\n"
    dest.write_bytes(raw)
    git("init","-q","-b","main");git("add","-A");git("commit","-qm","fixture")
    commit=git("rev-parse","HEAD");blob=git("rev-parse","HEAD:"+path)
    need(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==blob,"FIXTURE_BLOB")
    expected={"args":{"path":path,"commit":commit,"find_many":["BLOCK_LATE","STOP"]},
              "blob":blob,"sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),
              "nonce":nonce,"excerpt":first,"second":second,"second_start":52002+len(first.encode())}
    with oracle.open("x",encoding="utf-8") as f:json.dump(expected,f)
    print("CONTROLLER_PREPARED")
elif mode in (["--read"],["--check"]):
    e=json.loads(oracle.read_bytes())
    commit=e["args"]["commit"];blob=e["blob"]
    grant=DocumentGrant("synthetic-p",commit,((path,blob),))
    memory=GitMemory(workspace,"synthetic",grant.project)
    need(git("status","--porcelain")=="" and memory.head()==commit,"FIXTURE_MUTATION")
    if mode==["--read"]:
        raw=sys.stdin.buffer.read(8193);need(0<len(raw)<=8192,"REQUEST_LIMIT")
        req=strict_json(raw);need(req==e["args"],"CONTROLLER_REQUEST_SCOPE")
        result=document_result(grant,req,memory.read_document,lambda:True)
        need(result["source_blob"]==blob and result["source_sha256"]==e["sha256"]
             and result["source_bytes"]==e["bytes"],"CONTROLLER_SOURCE")
        print(json.dumps(result,ensure_ascii=True,separators=(",",":")))
    else:print("FIXTURE_CLEAN")
else:raise RuntimeError("CONTROLLER_MODE")
'''
def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def replace(s,a,b):
    if s.count(a)!=1:raise ValueError("ANCHOR:"+a[:80])
    return s.replace(a,b,1)
def splice(s,start,end,new):
    if s.count(start)!=1 or s.count(end)!=1:raise ValueError("SPLICE_ANCHOR")
    a=s.index(start);b=s.index(end)
    if a>=b:raise ValueError("SPLICE_ORDER")
    return s[:a]+new+s[b:]
def build(root):
    root=Path(root)
    raw=(root/PRIOR).read_bytes()
    if blob(raw)!=PRIOR_BLOB:raise ValueError("PRIOR_BUILDER_DRIFT")
    ns={"__name__":"m04_prior_builder"}
    exec(compile(raw,PRIOR,"exec"),ns)
    pins=dict(ns["PINS"]);pins["jarvis/hermes_document.py"]=PROJECTED_BLOB
    ns["PINS"]=pins
    prepare=r'''
controller_path=code/"controller.py"
with controller_path.open("x",encoding="utf-8") as f:f.write(M04_CONTROLLER_SOURCE)
def controller(mode,request=None):
    child=subprocess.run([sys.executable,"-I","-B",str(controller_path),mode],
        input=b"" if request is None else json.dumps(request).encode(),
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=12,cwd="/scratch")
    need(child.returncode==0 and not child.stderr and len(child.stdout)<=16384,"CONTROLLER_CHILD")
    return child.stdout
need(controller("--prepare").strip()==b"CONTROLLER_PREPARED","CONTROLLER_PREPARE")
expected=json.loads(Path("/scratch/m04-wire-fixture.json").read_bytes())
args_expected=expected["args"];path=args_expected["path"];commit=args_expected["commit"]
blob=expected["blob"];nonce=expected["nonce"]
grant=DocumentGrant("synthetic-p",commit,((path,blob),))
'''
    read=r'''
def read(g,req):
    need(g==grant and req==args_expected and not calls and running(),"M04_CONTROLLER_SCOPE")
    row=json.loads(controller("--read",req))
    need(row.get("model_coverage")=="EXCERPTS_ONLY" and row.get("controller_coverage")=="COMPLETE_VERIFIED"
         and row.get("source_blob")==blob and "text" not in row,"M04_PROJECTED_RESULT")
    calls.append(path)
    print("M04_NATIVE_PROJECTED_CONTROLLER",row["source_blob"],row["source_bytes"],
          len(json.dumps(row,ensure_ascii=True).encode()),flush=True)
    return row
'''
    dev=ns["DEV_TAIL"]
    dev=splice(dev,'workspace=Path("/scratch/m04-fixture")','calls=[];callbacks=[];wire=[];attempts=[];agent_box=[None]',"M04_CONTROLLER_SOURCE = "+repr(CONTROLLER)+"\n"+prepare)
    dev=splice(dev,"def read(g,p):","def running():",read)
    dev=replace(dev,"grant=grant,reader=read,is_running=running","grant=grant,result_reader=read,is_running=running")
    dev=replace(dev,'need(git("status","--porcelain")=="" and memory.head()==commit,"M04_FIXTURE_MUTATION")','need(controller("--check").strip()==b"FIXTURE_CLEAN","M04_FIXTURE_MUTATION")')
    dev=replace(dev,"PASS_SCOPE_M04_NATIVE_DOCUMENT_SYNTHETIC_HTTP_DOUBLE_ONLY",MARKER)
    ns["DEV_TAIL"]=dev
    server=ns["SERVER"]
    server=replace(server,'search=got["search"]','searches=got["searches"];need(len(searches)==2 and "text" not in got,"TWO_PROJECTIONS");search=searches[0]')
    anchor='                    msg={"role":"assistant","content":"EVIDENCE:"+e["nonce"]};finish="stop"'
    second=r'''                    search2=searches[1]
                    need(search2["query"]=="STOP" and search2["matching_lines"]==1 and search2["shown"]==1
                         and search2["omitted"]==0 and len(search2["matches"])==1,"SECOND_MATCH")
                    hit2=search2["matches"][0]
                    need(hit2["line"]==3 and hit2["column"]==1 and hit2["excerpt"]==e["second"]
                         and hit2["pages"]==[3] and hit2["start_byte"]==e["second_start"]
                         and hit2["end_byte"]==e["second_start"]+len(e["second"].encode()),"EXACT_SECOND_EVIDENCE")
'''
    server=replace(server,anchor,second+anchor)
    ns["SERVER"]=server
    candidate=ns["build"](root)
    # The historical M04 builder left the M02 outer success gate unchanged.
    # Fix only that expected marker, never the fail-closed check itself.
    candidate=replace(candidate,'if rc==0 and "PASS_SCOPE_M02_NATIVE_REFERENCE_SYNTHETIC_HTTP_DOUBLE_ONLY" not in captured.splitlines():',
                      'if rc==0 and "'+MARKER+'" not in captured.splitlines():')
    base=(root/ns["BASE_PATH"]).read_text(encoding="utf-8")
    a=base.splitlines();b=candidate.splitlines()
    if len(a)!=len(b):raise ValueError("OUTER_LINE_COUNT")
    changed=[i+1 for i,(x,y) in enumerate(zip(a,b)) if x!=y]
    if changed!=[11,15,153,196]:raise ValueError("UNEXPECTED_OUTER_DIFF:"+str(changed))
    compile(CONTROLLER,"controller.py","exec")
    compile(candidate,"m04-projected-native-double.py","exec")
    embedded={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(candidate).body
              if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
              and n.targets[0].id in {"DEV_SCRIPT","MODEL_SCRIPT","INSIDE_SCRIPT"}}
    if set(embedded)!={"DEV_SCRIPT","MODEL_SCRIPT","INSIDE_SCRIPT"}:raise ValueError("EMBEDDED_MISSING")
    for name,value in embedded.items():compile(value,name,"exec")
    print("PASS_OUTER_DIFF_ONLY",changed,"PINS",len(pins),flush=True)
    return candidate
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-root",required=True);p.add_argument("--output",required=True);a=p.parse_args()
    candidate=build(a.source_root);raw=candidate.encode()
    with Path(a.output).open("xb") as f:f.write(raw)
    print("PASS_SCOPE_M04_PROJECTED_NATIVE_DOUBLE_COMPILE_ONLY",len(raw),blob(raw),hashlib.sha256(raw).hexdigest(),flush=True)
if __name__=="__main__":main()
