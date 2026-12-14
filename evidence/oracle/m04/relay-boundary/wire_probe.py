"""M04 DEV: exact embedded controller and HTTP oracle, not AIAgent or Oracle admission."""
import ast,copy,hashlib,json,os,pathlib,re,selectors,subprocess,sys,time,urllib.request,urllib.error
root=pathlib.Path(__file__).resolve().parent
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
raw=(root/"candidate.py").read_bytes()
need(blob(raw)=="8add6b9109ba995d5487100a63ce292823e0f35f","candidate drift")
# Only extract literal script values; the host envelope is never executed here.
def literals(src,names):
    return {n.targets[0].id:ast.literal_eval(n.value) for n in ast.parse(src).body
            if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
            and n.targets[0].id in names}
emb=literals(raw,{"DEV_SCRIPT","MODEL_SCRIPT"})
controller=literals(emb["DEV_SCRIPT"],{"M04_CONTROLLER_SOURCE"})["M04_CONTROLLER_SOURCE"]
server=emb["MODEL_SCRIPT"].split('if len(sys.argv)>1 and sys.argv[1]=="--serve":',1)[0]
need(server.count('HTTPServer(("127.0.0.1",8081),Handler)')==1,"server anchor")
sim=root/"wire-probe";sim.mkdir(mode=0o700)
controller=controller.replace("/scratch",str(sim))
server=server.replace("/scratch",str(sim)).replace('HTTPServer(("127.0.0.1",8081),Handler)','HTTPServer(("127.0.0.1",0),Handler)')
marker='print("SYNTHETIC_HTTP_DOUBLE_NO_MODEL",flush=True)'
need(server.count(marker)==1,"port marker")
server=server.replace(marker,'print("SYNTHETIC_HTTP_DOUBLE_NO_MODEL",server.server_port,flush=True)')
controller_path=root/"wire-probe-controller.py";server_path=root/"wire-probe-server.py"
for p,s in ((controller_path,controller),(server_path,server+"\nserve()\n")):
    with p.open("x",encoding="utf-8") as f:f.write(s)
    compile(s,str(p),"exec")
env={"PATH":"/usr/bin:/bin","HOME":str(sim),"LANG":"C","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"}
def child(mode,arg=None):
    p=subprocess.run([sys.executable,"-I","-B",str(controller_path),mode],
        input=b"" if arg is None else json.dumps(arg).encode(),capture_output=True,env=env,timeout=12)
    return p
p=child("--prepare");need(p.returncode==0 and p.stdout.strip()==b"CONTROLLER_PREPARED" and not p.stderr,"prepare")
e=json.loads((sim/"m04-wire-fixture.json").read_bytes())
bad=child("--read",dict(e["args"],path="other.md"))
need(bad.returncode!=0 and not bad.stdout,"controller scope escaped")
print("PASS_CONTROLLER_EXACT_REQUEST_AND_FOREIGN_PATH_REFUSED",flush=True)
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def transaction(alter=False):
    p=subprocess.Popen([sys.executable,"-I","-B",str(server_path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,text=True)
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            need(bool(sel.select(5)),"server ready timeout")
        line=p.stdout.readline().strip().split();need(len(line)==2 and line[0]=="SYNTHETIC_HTTP_DOUBLE_NO_MODEL","server ready")
        port=int(line[1]);need(0<port<=65535,"port")
        url="http://127.0.0.1:"+str(port)+"/v1/chat/completions"
        def post(body):
            req=urllib.request.Request(url,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"},method="POST")
            with opener.open(req,timeout=5) as r:need(r.status==200,"HTTP");return json.load(r)
        msgs=[{"role":"system","content":"Only synthetic fixtures."},{"role":"user","content":"Find BLOCK_LATE and STOP: "+json.dumps(e["args"])}]
        body={"model":"jarvis-qwen35-4b","stream":False,"tools":[{"type":"function","function":{"name":"jarvis_document_page"}}],"messages":msgs}
        first=post(body)["choices"][0];need(first["finish_reason"]=="tool_calls","first turn")
        tc=first["message"]["tool_calls"][0];request=json.loads(tc["function"]["arguments"]);need(request==e["args"],"request")
        result=child("--read",request);need(result.returncode==0 and not result.stderr and len(result.stdout)<=16384,"read")
        row=json.loads(result.stdout);need("text" not in row and len(row["searches"])==2,"projection")
        if alter:row["searches"][1]["matches"][0]["excerpt"]="STOP:forged"
        body["messages"]=msgs+[first["message"],{"role":"tool","tool_call_id":tc["id"],"content":json.dumps(row)}]
        if alter:
            try:post(body)
            except urllib.error.HTTPError as ex:need(ex.code==400,"wrong refusal")
            else:raise RuntimeError("oracle accepted forged second evidence")
            print("PASS_HTTP_ORACLE_REJECTS_FORGED_SECOND_EVIDENCE",flush=True)
        else:
            second=post(body)["choices"][0]
            need(second["finish_reason"]=="stop" and second["message"]["content"]=="EVIDENCE:"+e["nonce"],"final evidence")
            print("PASS_TWO_HTTP_TURNS_CONTROLLER_PROJECTION",e["bytes"],len(result.stdout),flush=True)
    finally:
        if p.poll() is None:p.terminate()
        try:p.wait(timeout=5)
        except subprocess.TimeoutExpired:p.kill();p.wait(timeout=3)
        p.stdout.close();p.stderr.close()
start=time.monotonic()
transaction();transaction(True)
check=child("--check");need(check.returncode==0 and check.stdout.strip()==b"FIXTURE_CLEAN" and not check.stderr,"fixture changed")
print("PASS_FIXTURE_GIT_UNCHANGED",flush=True)
print("WIRE_PROBE_SECONDS",round(time.monotonic()-start,6),flush=True)
print("PASS_SCOPE_M04_EMBEDDED_CONTROLLER_HTTP_ORACLE_DEV_ONLY",flush=True)
