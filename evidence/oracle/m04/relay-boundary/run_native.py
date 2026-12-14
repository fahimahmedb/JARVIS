"""M04 native registry + separate controller process; synthetic data, no model/network."""
import hashlib,json,os,pathlib,re,resource,secrets,signal,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parent
PINS={
"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
"jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601",
"jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
"jarvis/memory.py":"d2082b3e6d81836a878d6eea5275d28a628ce542",
"jarvis/hermes_document.py":"4857a3b005410efa0966114c4c3d4b968278a6fc",
"hermes_constants.py":"6440f9a8d3b7b474a4adb17c48a1272b184ee1ac",
"tools/registry.py":"cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
"tools/arg_validation.py":"d1084f91c1c7c5f24e129d0b8a407d164aa27288",
"tools/__init__.py":"db946d0e2bc62d468804968c074f844b5fa0cbb3",
"tools/context.py":"c2dc13f0a12946b2cdfcc0045548dfb14aafdba4",
"hermes_scope.py":"caa32072c026e7e796c3b261ab3a150416821be0",
"utils/env.py":"5a595dc4f467c67532b225d336df34bfd91ab7af",
"terminal_backends/hosted_scope.py":"96d299f7828a08fb5baaa719e72203a8f0fa85d9"}
def need(ok,msg):
    if not ok:raise AssertionError(msg)
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def send(out,obj):
    out.write(json.dumps(obj,ensure_ascii=True,separators=(",",":"))+"\n");out.flush()
def recv(inp):
    s=inp.readline(120001);need(0<len(s)<=120000 and s.endswith("\n"),"wire length")
    return json.loads(s)
def prepare():
    rows=subprocess.check_output(["/bin/ps","-axo","pid=,ppid=,command="],text=True).splitlines()
    table={}
    for line in rows:
        a=line.strip().split(None,2)
        if len(a)==3 and a[0].isdigit() and a[1].isdigit():table[int(a[0])]=(int(a[1]),a[2])
    anc=set();p=os.getpid()
    while p in table and p not in anc:anc.add(p);p=table[p][0]
    pat=re.compile(r"jarvis[-_/]m04|m04[-_/]|native_batch_witness|boundary_witness|test_m04_|hermes_document",re.I)
    other=[p for p,(_,c) in table.items() if p not in anc and pat.search(c)]
    need(not other,"competing M04 process");print("PREFLIGHT_NO_MATCHING_M04_PROCESS",flush=True)
    data={}
    for name in ("jarvis-pinned.json","hermes-constants.json","hermes-registry.json","hermes-context.json"):
        for path,row in json.loads((ROOT/name).read_bytes()).items():
            need(path not in data and path in PINS and row["sha"]==PINS[path],"manifest mismatch")
            data[path]=row["content"].encode()
    need(set(data)==set(PINS),"missing source")
    for path,b in data.items():
        need(blob(b)==PINS[path],"source blob mismatch "+path)
        out=ROOT/path;out.parent.mkdir(parents=True,exist_ok=True)
        with out.open("xb") as f:f.write(b)
    print("SOURCE_BLOBS_VERIFIED",len(data),flush=True)
def audit(event,args):
    if event in ("socket.connect","socket.bind","socket.sendto","urllib.Request"):raise RuntimeError("NETWORK_REFUSED")
    if event=="subprocess.Popen":
        need(str(args[0])==sys.executable and list(args[1])==[sys.executable,"-I","-B",str(pathlib.Path(__file__).resolve()),"--controller"],"unexpected process")
def controller():
    from jarvis.memory import DocumentGrant,pinned_document_from_bytes
    from jarvis.hermes_document import document_result
    from jarvis.core import Refusal
    marker=("UNRELATED_"+secrets.token_hex(24)).encode()
    raw=b"irrelevant "+marker+b"\n"+(b"z"*99+b"\n")*1840+b"\nBLOCK_LATE exact evidence\nSTOP remains scoped\n"+b"PASS_SCOPE component only\n"*5
    g=DocumentGrant("fixture","a"*40,(("docs/etat.md",blob(raw)),));reads=[0]
    def reader(grant,path):
        need(grant==g and path=="docs/etat.md","controller scope");reads[0]+=1
        return pinned_document_from_bytes(g,path,dict(g.sources)[path],raw)
    send(sys.stdout,{"commit":g.commit,"path":"docs/etat.md","blob":dict(g.sources)["docs/etat.md"],"bytes":len(raw)})
    while True:
        req=recv(sys.stdin)
        if req=={"stop":True}:send(sys.stdout,{"reads":reads[0]});return
        try:row=document_result(g,req,reader,lambda:True)
        except Refusal:row={"error":"DOCUMENT_READ_REFUSED"}
        if "find" in req or "find_many" in req:need(marker not in json.dumps(row).encode(),"bulk escaped")
        send(sys.stdout,row)
def model_fixture():
    import utils
    from utils.env import env_var_enabled
    utils.env_var_enabled=env_var_enabled
    from tools import registry as native
    from tools.context import hosted_tool_refusal
    from jarvis.memory import DocumentGrant
    from jarvis.hermes_document import bind_document_tool,TOOL_NAME,TOOLSET
    need(hosted_tool_refusal(TOOL_NAME) is None,"unexpected hosted refusal")
    need(pathlib.Path(native.__file__).resolve()==ROOT/"tools/registry.py","not pinned registry")
    print("ACTUAL_NATIVE_REGISTRY_BLOB",PINS["tools/registry.py"],flush=True)
    start=time.monotonic();p=subprocess.Popen([sys.executable,"-I","-B",str(pathlib.Path(__file__).resolve()),"--controller"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=dict(os.environ))
    try:
        cfg=recv(p.stdout);g=DocumentGrant("fixture",cfg["commit"],((cfg["path"],cfg["blob"]),))
        args={"path":cfg["path"],"commit":g.commit};scope=str(ROOT/"session");other=str(ROOT/"other")
        calls=[0];running=[True];late=[False]
        def relay(grant,req):
            need(grant==g,"grant changed");calls[0]+=1;send(p.stdin,req);row=recv(p.stdout)
            if late[0]:running[0]=False
            return row
        def call(**kw):return json.loads(native.registry.dispatch(TOOL_NAME,{**args,**kw}))
        with bind_document_tool(native,scope=scope,grant=g,result_reader=relay,is_running=lambda:running[0]):
            defs=native.registry.get_definitions({TOOL_NAME})
            need([x["function"]["name"] for x in defs]==[TOOL_NAME],"tool exposure")
            need(native.registry.get_tool_names_for_toolset(TOOLSET)==[TOOL_NAME],"toolset")
            need(defs[0]["function"]["parameters"]["properties"]["find_many"]["maxItems"]==4,"schema")
            for bad in ({"find_many":["x","x"]},{"find_many":["x"],"index":0},{"find_many":["x"],"url":"outside"},{"find_many":["x"],"path":"other.md"}):need("error" in call(**bad),"bad accepted")
            need(calls[0]==0,"bad called controller")
            with native.session_tool_scope(other):need("error" in call(find="STOP"),"scope escape")
            need(calls[0]==0,"other scope called controller")
            queries=["BLOCK_LATE","STOP","ABSENT","PASS_SCOPE"];row=call(find_many=queries)
            need(row["controller_coverage"]=="COMPLETE_VERIFIED" and row["model_coverage"]=="EXCERPTS_ONLY","coverage")
            need([x["matching_lines"] for x in row["searches"]]==[1,1,0,5] and row["searches"][3]["omitted"]==2,"evidence")
            need(row["source_bytes"]==cfg["bytes"] and row["source_blob"]==cfg["blob"] and "text" not in row,"source")
            print("PASS_NATIVE_FIND_MANY_SEPARATE_CONTROLLER",cfg["bytes"],len(json.dumps(row,ensure_ascii=True).encode()),flush=True)
            need(call(find="STOP")["search"]==row["searches"][1],"legacy find")
            need(call(index=0)["index"]==0,"legacy index")
            late[0]=True;need("error" in call(find_many=queries),"late leaked");n=calls[0]
            need("error" in call(find="STOP") and calls[0]==n,"revoked read")
        need(native.registry.snapshot_registration(TOOL_NAME,scope=scope) is None,"registry leak")
        need(calls[0]==4,"unexpected calls")
        send(p.stdin,{"path":"other.md","commit":g.commit,"find":"STOP"});need("error" in recv(p.stdout),"controller grant escape")
        send(p.stdin,{"stop":True});need(recv(p.stdout)=={"reads":4},"controller read count")
        p.stdin.close();rc=p.wait(timeout=5);need(rc==0 and not p.stderr.read(),"controller exit")
        print("PASS_NATIVE_SCOPE_BAD_REQUEST_LEGACY_LATE_AND_CLEANUP",flush=True)
        print("CONTROLLER_PROCESS_EXIT",rc,"WALL_SECONDS",round(time.monotonic()-start,6),"RSS_SELF_NATIVE_UNITS",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"RSS_CHILD_NATIVE_UNITS",resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,flush=True)
    finally:
        if p.poll() is None:p.kill();p.wait(timeout=5)
        p.stdout.close();p.stderr.close()
    print("PASS_SCOPE_M04_PINNED_NATIVE_REGISTRY_SEPARATE_PROCESS_DEV_ONLY",flush=True)
if __name__=="__main__":
    signal.alarm(25)
    child=sys.argv[1:]==["--controller"]
    if not child:prepare()
    sys.path.insert(0,str(ROOT));sys.addaudithook(audit)
    controller() if child else model_fixture()
