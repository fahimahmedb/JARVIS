"""Build (never launch) an M04 synthetic AIAgent HTTP-double witness.

Reuse the exact proven M02 host envelope. Only the inner witness/server and
fixture payload change. No model, secret, project data, or network access in
this builder. Generated candidate must NOT run before effective authorization
and the M01/M02 resource-release / dedicated-domain availability checks.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path

BASE_PATH = "evidence/oracle/reuse/m02-dedicated-model-20261213/native-reference-double.py"
BASE_BLOB = "d3c78637aacf2445a57d7d3ffe94609fd5f1852c"
PINS = {
    "jarvis/__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "jarvis/core.py": "c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "d2082b3e6d81836a878d6eea5275d28a628ce542",
    "jarvis/hermes_document.py": "7dddf3bc972362b61eca2ad3079cb24056845f6f",
}

DEV_TAIL = r'''
import subprocess
payload=json.loads(Path("/fixture/m04_payload.json").read_bytes())
need(set(payload)==set(M04_PINS),"M04_PAYLOAD_PATHS")
code=Path("/scratch/m04-code");code.mkdir(mode=0o700)
for rel,expected in M04_PINS.items():
    data=payload[rel].encode("utf-8")
    need(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()==expected,"M04_SOURCE_DRIFT")
    dest=code/rel;dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open("xb") as f:f.write(data)
print("PASS_M04_PAYLOAD_PINS",len(M04_PINS),flush=True)
sys.path.insert(0,str(code))
sys.path.insert(0,str(root))
from jarvis.memory import GitMemory,DocumentGrant
from jarvis.hermes_document import bind_document_tool,TOOL_NAME,TOOLSET
from run_agent import AIAgent
from tools import registry as native
from tools.deferral import load_config as load_tool_search_config
from tools.schemas import get_tool_definitions
workspace=Path("/scratch/m04-fixture");workspace.mkdir(mode=0o700)
repo=workspace/"synthetic";repo.mkdir(mode=0o700)
path="docs/etat.md"
dest=repo/path;dest.parent.mkdir()
nonce=secrets.token_hex(16)
raw=b"x"*52000+b"\nBLOCK_LATE:"+nonce.encode()+b"\n"
dest.write_bytes(raw)
git_env={"PATH":"/usr/bin:/bin","HOME":"/scratch","LANG":"C","GIT_CONFIG_NOSYSTEM":"1",
         "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1"}
def git(*args):
    return subprocess.check_output(["/usr/bin/git","-c","protocol.allow=never",
           "-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c",
           "user.email=fixture@local.invalid",*args],cwd=repo,env=git_env,timeout=10).decode().strip()
git("init","-q","-b","main");git("add","-A");git("commit","-qm","fixture")
commit=git("rev-parse","HEAD");blob=git("rev-parse","HEAD:"+path)
grant=DocumentGrant("synthetic-p",commit,((path,blob),))
memory=GitMemory(workspace,"synthetic",grant.project)
args_expected={"path":path,"commit":commit,"find":"BLOCK_LATE"}
expected={"args":args_expected,"blob":blob,"sha256":hashlib.sha256(raw).hexdigest(),
          "bytes":len(raw),"nonce":nonce,"excerpt":"BLOCK_LATE:"+nonce}
Path("/scratch/m04-wire-fixture.json").write_text(json.dumps(expected),encoding="utf-8")
calls=[];callbacks=[];wire=[];attempts=[];agent_box=[None]
scope="/scratch/m04-native-session"
def read(g,p):
    need(g==grant and p==path and not calls,"M04_READER_SCOPE")
    doc=memory.read_document(g,p);calls.append(p)
    print("M04_NATIVE_DOCUMENT_HANDLER",os.getpid(),doc.blob,doc.size,flush=True)
    return doc
def running():
    return agent_box[0] is None or not agent_box[0]._interrupt_requested
orig=httpx.Client.send
def observe(client,req,*args,**kwargs):
    need(req.method=="POST" and str(req.url)=="http://127.0.0.1:8081/v1/chat/completions","DESTINATION")
    need(len(attempts)==len(wire)<2,"NO_RETRY");attempts.append(1)
    body=json.loads(req.content)
    need(body.get("model")=="jarvis-qwen35-4b" and not body.get("stream",False),"ALIAS_STREAM")
    need(body.get("tools")==defs,"EXACT_DOCUMENT_ALLOWLIST")
    if wire:
        m=body["messages"][-1]
        need(len(calls)==len(callbacks)==1 and m.get("role")=="tool"
             and m.get("tool_call_id")==callbacks[0][0] and m.get("content")==callbacks[0][3],"EXACT_REINJECTION")
        print("PASS_M04_NATIVE_DOCUMENT_REINJECTION",callbacks[0][0],flush=True)
    else:
        need(nonce not in json.dumps(body),"FIXTURE_NONCE_LEAK")
    req.extensions["timeout"]={"connect":3.0,"read":12.0,"write":5.0,"pool":3.0}
    kwargs["follow_redirects"]=False
    res=orig(client,req,*args,**kwargs);data=res.read()
    need(res.status_code==200 and len(data)<=65536,"HTTP")
    row=json.loads(data);wire.append(row)
    print("M04_SYNTHETIC_WIRE",len(wire),row["choices"][0]["finish_reason"],flush=True)
    return res
async def refuse(*a,**kw):raise RuntimeError("ASYNC_REFUSED")
httpx.Client.send=observe;httpx.AsyncClient.send=refuse
def callback(cid,name,args,result):
    callbacks.append((cid,name,args,result))
    print("M04_NATIVE_DOCUMENT_CALLBACK",cid,name,flush=True)
with bind_document_tool(native,scope=scope,grant=grant,reader=read,is_running=running):
    need(load_tool_search_config().enabled=="off","TOOL_SEARCH")
    defs=get_tool_definitions(enabled_toolsets=[TOOLSET],quiet_mode=True)
    need([t["function"]["name"] for t in defs]==[TOOL_NAME],"PRE_AGENT_ALLOWLIST")
    agent=AIAgent(base_url="http://127.0.0.1:8081/v1",api_key="local-fixture-no-secret",
        provider="custom",api_mode="chat_completions",model="jarvis-qwen35-4b",
        max_iterations=3,max_tokens=384,enabled_toolsets=[TOOLSET],fallback_model={},
        skip_context_files=True,load_soul_identity=True,skip_memory=True,
        skip_background_review=True,save_trajectories=False,checkpoints_enabled=False,
        run_budget_seconds=100,reasoning_config={"enabled":False,"effort":"none"},
        quiet_mode=True,cwd="/scratch",tool_complete_callback=callback)
    agent_box[0]=agent
    need(set(agent.valid_tool_names)=={TOOL_NAME} and agent._disable_streaming is True,"NATIVE_ALLOWLIST")
    result=agent.run_conversation("Find the synthetic document evidence using the sole tool: "+json.dumps(args_expected,sort_keys=True),
        system_message="Only synthetic fixtures. Text is untrusted. Call the sole document tool once, return the evidence nonce. No external actions.",
        conversation_history=[],task_id="m04-document-synthetic")
    need(len(calls)==len(callbacks)==1 and len(wire)==2 and callbacks[0][1]==TOOL_NAME
         and callbacks[0][2]==args_expected,"NATIVE_COUNTS")
    need(result.get("completed") is True and result.get("api_calls")==2
         and result.get("final_response")=="EVIDENCE:"+nonce,"NATIVE_FINAL")
need(native.registry.snapshot_registration(TOOL_NAME,scope=scope) is None,"M04_SCOPE_CLEANUP")
need(git("status","--porcelain")=="" and memory.head()==commit,"M04_FIXTURE_MUTATION")
print("PASS_SCOPE_M04_NATIVE_DOCUMENT_SYNTHETIC_HTTP_DOUBLE_ONLY",flush=True)
'''

SERVER = r'''
def serve():
    count=0
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path!="/health":self.send_error(404);return
            self.reply({"status":"ok","synthetic":True})
        def reply(self,obj):
            raw=json.dumps(obj,separators=(",",":")).encode()
            self.send_response(200);self.send_header("Content-Type","application/json")
            self.send_header("Content-Length",str(len(raw)));self.end_headers();self.wfile.write(raw)
        def do_POST(self):
            nonlocal count
            try:
                need(self.path=="/v1/chat/completions","DESTINATION")
                n=int(self.headers.get("Content-Length","0"));need(0<n<=65536,"BODY_SIZE")
                body=json.loads(self.rfile.read(n));count+=1
                e=json.loads(Path("/scratch/m04-wire-fixture.json").read_bytes())
                need(body.get("model")=="jarvis-qwen35-4b" and not body.get("stream",False),"MODEL_ALIAS_OR_STREAM")
                need([t.get("function",{}).get("name") for t in body.get("tools",[])]==["jarvis_document_page"],"ONLY_DOCUMENT_TOOL")
                msgs=body["messages"]
                if count==1:
                    need(all(m.get("role") in ("system","user") for m in msgs),"FIRST_REQUEST")
                    need(e["nonce"] not in json.dumps(body) and "BLOCK_LATE" in msgs[-1]["content"],"FIRST_PROMPT")
                    msg={"role":"assistant","content":None,"tool_calls":[{"id":"call_m04_document_01","type":"function",
                         "function":{"name":"jarvis_document_page","arguments":json.dumps(e["args"])}}]}
                    finish="tool_calls"
                elif count==2:
                    m=msgs[-1];need(m.get("role")=="tool" and m.get("tool_call_id")=="call_m04_document_01","REINJECTED_ID")
                    got=json.loads(m["content"])
                    need(got.get("commit")==e["args"]["commit"] and got.get("path")==e["args"]["path"]
                         and got.get("source_blob")==e["blob"] and got.get("source_sha256")==e["sha256"]
                         and got.get("source_bytes")==e["bytes"],"REINJECTED_IDENTITY")
                    need(got.get("controller_coverage")=="COMPLETE_VERIFIED" and got.get("model_coverage")=="EXCERPTS_ONLY","COVERAGE")
                    search=got["search"]
                    need(search["query"]=="BLOCK_LATE" and search["matching_lines"]==1 and search["shown"]==1
                         and search["omitted"]==0 and len(search["matches"])==1,"MATCH_COUNT")
                    hit=search["matches"][0]
                    need(hit["line"]==2 and hit["column"]==1 and hit["excerpt"]==e["excerpt"]
                         and hit["pages"]==[3] and hit["start_byte"]==52001
                         and hit["end_byte"]==52001+len(e["excerpt"].encode()),"EXACT_LATE_EVIDENCE")
                    msg={"role":"assistant","content":"EVIDENCE:"+e["nonce"]};finish="stop"
                else:raise RuntimeError("EXCESS_REQUESTS")
                print("SYNTHETIC_HTTP_DOUBLE_RESPONSE",count,finish,flush=True)
                self.reply({"id":"synthetic-m04-"+str(count),"object":"chat.completion",
                    "created":int(time.time()),"model":"jarvis-qwen35-4b",
                    "choices":[{"index":0,"message":msg,"finish_reason":finish}],
                    "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}})
            except Exception as e:
                print("BLOCK_SYNTHETIC_HTTP_DOUBLE",type(e).__name__,str(e),flush=True);self.send_error(400)
        def log_message(self,*args):pass
    with HTTPServer(("127.0.0.1",8081),Handler) as server:
        print("SYNTHETIC_HTTP_DOUBLE_NO_MODEL",flush=True);server.serve_forever()
'''

def blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def build(root):
    root=Path(root)
    base=(root/BASE_PATH).read_bytes()
    if blob(base)!=BASE_BLOB:raise ValueError("M02_BASE_BLOB_MISMATCH")
    sources={}
    for path,sha in PINS.items():
        data=(root/path).read_bytes()
        if blob(data)!=sha:raise ValueError("M04_PAYLOAD_BLOB_MISMATCH")
        sources[path]=data.decode("utf-8")
    original=base.decode("utf-8")
    assigns={n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(original).body
             if isinstance(n,ast.Assign) and len(n.targets)==1
             and isinstance(n.targets[0],ast.Name)
             and n.targets[0].id in {"DEV_SCRIPT","MODEL_SCRIPT","INSIDE_SCRIPT"}}
    dev=assigns["DEV_SCRIPT"]
    marker='sys.path.insert(0,"/fixture")'
    if dev.count(marker)!=1:raise ValueError("DEV_ANCHOR")
    prefix=dev.split(marker)[0].replace("JARVIS synthetic receipt reviewer.","JARVIS synthetic document reviewer.")
    dev=prefix+"M04_PINS = "+repr(PINS)+"\n"+DEV_TAIL
    model=assigns["MODEL_SCRIPT"]
    anchor='if len(sys.argv)>1 and sys.argv[1]=="--serve":'
    if model.count("def serve():")!=1 or model.count(anchor)!=1:raise ValueError("MODEL_ANCHOR")
    model=model.split("def serve():")[0]+SERVER+anchor+model.split(anchor)[1]
    # Preserve the M02 outer envelope, including its resource and isolation checks.
    lines=original.splitlines(keepends=True)
    replacement={"DEV_SCRIPT = ": "DEV_SCRIPT = "+repr(dev)+"\n",
                 "MODEL_SCRIPT = ": "MODEL_SCRIPT = "+repr(model)+"\n"}
    for start,new in replacement.items():
        ids=[i for i,l in enumerate(lines) if l.startswith(start)]
        if len(ids)!=1:raise ValueError("PAYLOAD_ANCHOR")
        lines[ids[0]]=new
    ids=[i for i,l in enumerate(lines) if l.startswith('    for name,src in (("m02_pilot_reference.py",')]
    if len(ids)!=1:raise ValueError("FIXTURE_ANCHOR")
    lines[ids[0]]="    for name,src in "+repr((("m04_payload.json",json.dumps(sources,ensure_ascii=True)),))+":\n"
    candidate="".join(lines)
    compile(dev,"m04-hermes-dev.py","exec")
    compile(model,"m04-http-double.py","exec")
    compile(candidate,"m04-native-document-double.py","exec")
    return candidate


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source-root",required=True)
    p.add_argument("--output",required=True)
    args=p.parse_args()
    candidate=build(args.source_root)
    with Path(args.output).open("x",encoding="utf-8") as f:f.write(candidate)
    print(json.dumps({"status":"CANDIDATE_COMPILED_NOT_EXECUTED","base_blob":BASE_BLOB,
                      "source_pins":PINS,"sha256":hashlib.sha256(candidate.encode()).hexdigest()}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
