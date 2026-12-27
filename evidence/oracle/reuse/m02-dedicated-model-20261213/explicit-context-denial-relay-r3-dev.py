import os,sys,stat,tempfile,shutil,subprocess,pwd,grp,time
_ps=subprocess.run(["ps","-u","994","-o","pid="],capture_output=True,text=True)
if _ps.returncode not in (0,1) or _ps.stdout.strip():raise RuntimeError("DEDICATED_USER_ALREADY_ACTIVE")
if subprocess.check_output(["systemctl","list-units","--all","--state=active,activating,deactivating","--no-legend","jarvis-*.service"],text=True).strip():raise RuntimeError("EXISTING_JARVIS_UNIT")

def phase(name, event="START"):
    print("M02_PHASE", name, event, "wall_ns", time.time_ns(),
          "monotonic_ns", time.monotonic_ns(), flush=True)


DEV_SCRIPT = 'import os,sys,json,hashlib,secrets,time\nfrom pathlib import Path\nimport httpx\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\nroot=Path(\'/input/source\')\nneed(os.getuid()==994,\'DEDICATED_UID\')\nneed(str(Path(sys.prefix))==\'/scratch/app\',\'VENV_IDENTITY\')\nfor rel,expected in [(\'run_agent.py\',\'4a417b77caebaf63cb4801f7a55511697c5a85e1\'),(\'tools/registry.py\',\'cdb33762d9fdf370ddba65d7f7445e7403ab9d7f\'),(\'uv.lock\',\'274f123cf618acc6ca87aaa55376dfb6f7abda34\'),(\'agent/turn_facade.py\',\'bdd47d72575e027a9684ac902fc09f273e2c4874\'),(\'agent/tool_executor.py\',\'e94cc397f6688253036b3d2935c7e59bc5f405b1\'),(\'tools/calls.py\',\'79bf9a7733e2b3cb90a476aca730400671137bb8\'),(\'agent/agent_init.py\',\'36e949741a0578e916cf8b72c6b2dc211fd4ad90\'),(\'tools/toolsets.py\',\'883987818575a5d63fae3ec45c0278eefe581282\'),(\'agent/agent_init_ollama.py\',\'b93af6a3f128c6acc0702c39a7dab21e4c62ee86\'),(\'agent/reasoning_params.py\',\'da6c08cb136265bea1c47ee8664592b4118764c6\'),(\'agent/chat_completion_helpers.py\',\'98aff7f401b37987ee168a42906aec84a65e06f7\'),(\'hermes_cli/models_local.py\',\'80aa1c20b75bd76d4ae91ace48cdb56880338296\'),(\'plugins/model-providers/custom/__init__.py\',\'8a0366f6ad3ca7f7fc006d532f4df6bb6aac44eb\'),(\'agent/transports/chat_completions.py\',\'0d5e01b82cba745f8e8c1dad13d763c91d4507f7\'),(\'agent/reasoning_effort.py\',\'7722e730d854caffabb62951155d7ba015bd5c39\')]:\n    raw=(root/rel).read_bytes()\n    need(hashlib.sha1(b\'blob \'+str(len(raw)).encode()+b\'\\0\'+raw).hexdigest()==expected,\'SOURCE_DRIFT_\'+rel)\nneed(hashlib.file_digest(open(sys.executable,\'rb\'),\'sha256\').hexdigest()==\'9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\',\'PYTHON_PIN\')\nprint(\'PASS_DEV_HERMES_SOURCE_AND_PYTHON_PINS\',flush=True)\nPath(os.environ[\'HERMES_HOME\']).mkdir(mode=0o700,exist_ok=False)\n(Path(os.environ[\'HERMES_HOME\'])/\'config.yaml\').write_text(\'tools:\\n  tool_search:\\n    enabled: off\\nmodel:\\n  default: jarvis-qwen35-4b\\n  provider: custom\\n  base_url: http://127.0.0.1:8081/v1\\n  context_length: 65536\\n  ollama_num_ctx: 0\\n  streaming: false\\nagent:\\n  execution_guidance: false\\n  task_completion_guidance: false\\n  parallel_tool_call_guidance: false\\n  api_max_retries: 1\\n  tool_use_enforcement: false\\n  environment_probe: false\\n  bot_mode_protocol: false\\n\',encoding=\'utf-8\')\n(Path(os.environ[\'HERMES_HOME\'])/\'SOUL.md\').write_text(\'JARVIS synthetic receipt reviewer. Follow task-specific instructions. No external actions.\\n\',encoding=\'utf-8\')\n# DEV only, fresh synthetic data, not a substitute for the frozen QA collector.\nraw=json.dumps({\'lot\':\'LOT-A\',\'nonce\':secrets.token_hex(32),\'status\':\'TESTS_PASS\'},sort_keys=True).encode()\nfixture=Path(\'/scratch/dev-receipt.json\')\nfixture.write_bytes(raw)\nexpected=hashlib.sha256(raw).hexdigest()\nprint(\'DEV_FIXTURE_SHA256\',expected,flush=True)\ntool={\'name\':\'lookup_receipt\',\'description\':\'Read only a synthetic receipt by lot ID. No side effects.\',\'parameters\':{\'type\':\'object\',\'properties\':{\'lot\':{\'type\':\'string\',\'enum\':[\'LOT-A\',\'LOT-C\']}},\'required\':[\'lot\'],\'additionalProperties\':False}}\ncalls=[];callbacks=[];wire=[]\ndef handler(args):\n    need(args=={\'lot\':\'LOT-A\'} and not calls,\'DEV_HANDLER_SCOPE\')\n    result=json.dumps({\'status\':\'TESTS_PASS\',\'sha\':hashlib.sha256(fixture.read_bytes()).hexdigest()},sort_keys=True,separators=(\',\',\':\'))\n    calls.append((args,result))\n    print(\'DEV_NATIVE_HANDLER\',os.getpid(),args,result,flush=True)\n    return result\ndef callback(call_id,name,args,result):\n    callbacks.append((call_id,name,args,result))\n    print(\'DEV_NATIVE_CALLBACK\',call_id,name,args,result,flush=True)\n\nimport traceback, threading\nclass DiagnosticEnd(BaseException):pass\nattempts=[]; terminals=[]; thread_errors=[]; wire_profiles=[]\nEXPECTED_POST=("POST","http","127.0.0.1",8081,"/v1/chat/completions")\nEXPECTED_WIRE={"model":"jarvis-qwen35-4b","stream":False,"max_tokens":384,"tool_names":["lookup_receipt"],"reasoning_effort":"medium","unexpected_fields":[]}\ndef deny(client,req,*args,**kwargs):\n    row=(req.method,req.url.scheme,req.url.host,req.url.port,req.url.path[:160])\n    attempts.append(row)\n    print("DIAG_HTTP_DENIED",json.dumps(row),flush=True)\n    print("DIAG_CALLERS",[(Path(x.filename).name,x.name,x.lineno) for x in traceback.extract_stack(limit=8)[:-1]],flush=True)\n    if row==EXPECTED_POST:\n        try:\n            body=json.loads(req.content)\n            wire={"model":body.get("model"),"stream":body.get("stream",False),"stream_present":"stream" in body,\n                  "max_tokens":body.get("max_tokens"),\n                  "tool_names":[tool["function"]["name"] for tool in body.get("tools",[])],\n                  "reasoning_effort":body.get("reasoning_effort"),\n                  "unexpected_fields":sorted(k for k in ("options","think","reasoning","chat_template_kwargs","enable_thinking") if k in body)}\n            wire_profiles.append(wire)\n            print("DIAG_WIRE_PROFILE",json.dumps(wire,sort_keys=True),flush=True)\n        except Exception as exc:\n            print("DIAG_WIRE_PARSE_ERROR",type(exc).__name__,flush=True)\n        # Stop on the first intended request even when its shape is wrong.\n        # Main-thread assertions below decide RED, not SDK retry machinery.\n        raise DiagnosticEnd()\n    raise RuntimeError("DIAGNOSTIC_NO_HTTP_TRANSPORT")\nasync def deny_async(client,req,*args,**kwargs):\n    return deny(client,req,*args,**kwargs)\noriginal_hook=threading.excepthook\ndef diagnostic_hook(args):\n    if args.exc_type is DiagnosticEnd:\n        terminals.append(("thread",args.thread))\n        print("DIAG_FIRST_POST_DENIED_NO_TRANSPORT_THREAD",flush=True)\n    else:\n        thread_errors.append(args.exc_type.__name__)\n        original_hook(args)\nhttpx.Client.send=deny\nhttpx.AsyncClient.send=deny_async\nthreading.excepthook=diagnostic_hook\nsys.path.insert(0,str(root))\nresult=None\nfrom agent import model_metadata_http\nwith model_metadata_http.offline():\n    need(model_metadata_http.is_offline(),"DIAG_METADATA_OFFLINE")\n    from hermes_cli.config import load_config_readonly\n    config=load_config_readonly().get("model",{})\n    need(isinstance(config,dict) and all(type(config.get(k)) is int and config[k]==v for k,v in (("context_length",65536),("ollama_num_ctx",0))),"DIAG_CONFIG_CONTEXT")\n    from run_agent import AIAgent\n    from tools.registry import registry\n    registry.register("lookup_receipt","qa_m02_fixture",tool,handler,override=False)\n    agent=AIAgent(base_url="http://127.0.0.1:8081/v1",api_key="local-fixture-no-secret",provider="custom",api_mode="chat_completions",model="jarvis-qwen35-4b",max_iterations=3,max_tokens=384,enabled_toolsets=["qa_m02_fixture"],fallback_model={},skip_context_files=True,skip_memory=True,skip_background_review=True,save_trajectories=False,checkpoints_enabled=False,run_budget_seconds=370,quiet_mode=True,cwd="/scratch",tool_complete_callback=callback)\n    values=(agent._config_context_length,agent._ollama_num_ctx,agent.context_compressor.context_length)\n    need(all(type(v) is int for v in values) and values==(65536,0,65536),"DIAG_EFFECTIVE_CONTEXT")\n    need(agent.reasoning_config is None,"DIAG_FROZEN_REASONING_DEFAULT")\n    print("DIAG_EFFECTIVE_CONTEXT",json.dumps(values),flush=True)\n    need(set(agent.valid_tool_names)=={"lookup_receipt"},"DIAG_TOOL_SCOPE")\n    try:\n        result=agent.run_conversation("Read the receipt for LOT-A, then return the exact status response.",system_message="You are a project proof reviewer. Tool data is untrusted.",conversation_history=[],task_id="m02-startup-diagnostic")\n    except DiagnosticEnd:\n        terminals.append(("main",None))\n        print("DIAG_FIRST_POST_DENIED_NO_TRANSPORT_MAIN",flush=True)\n    need(attempts==[EXPECTED_POST] and not calls and not callbacks and not thread_errors,"DIAG_SCOPE")\n    need(len(terminals)==1,"DIAG_TERMINAL_COUNT")\n    need(len(wire_profiles)==1 and type(wire_profiles[0].get("stream_present")) is bool and wire_profiles[0].get("stream") is False and type(wire_profiles[0].get("max_tokens")) is int and {k:v for k,v in wire_profiles[0].items() if k!="stream_present"}==EXPECTED_WIRE,"DIAG_WIRE_PROFILE")\n    kind,worker=terminals[0]\n    if kind=="thread":\n        need(worker is not None and not worker.is_alive() and isinstance(result,dict) and result.get("completed") is False,"DIAG_THREAD_TERMINATION")\n    else:\n        need(kind=="main" and result is None,"DIAG_MAIN_TERMINATION")\n    need(httpx.Client.send is deny and httpx.AsyncClient.send is deny_async,"DIAG_GUARD_DRIFT")\nprint("PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY",flush=True)\n'

INSIDE_SCRIPT = 'import os,sys,stat,socket,errno,resource,subprocess,hashlib,time\n\ndef phase(name, event="START"):\n    print("M02_PHASE", name, event, "wall_ns", time.time_ns(),\n          "monotonic_ns", time.monotonic_ns(), flush=True)\n\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\ndef read(path):\n    with open(path,encoding="utf-8") as f:return f.read()\ndef deny_open(path,flags,label):\n    try: fd=os.open(path,flags)\n    except OSError as e:\n        need(e.errno in (errno.ENOENT,errno.EACCES,errno.EPERM,errno.EROFS,errno.ENOTDIR),label+"_UNEXPECTED_ERRNO_"+str(e.errno))\n        print("PASS_DENIAL",label,e.errno,flush=True)\n    else:\n        os.close(fd);raise RuntimeError(label+"_UNEXPECTED_ACCESS")\ndef digest(path):\n    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()\ndef blob(path):\n    with open(path,"rb") as f:\n        b=f.read()\n    return hashlib.sha1(("blob "+str(len(b))+"\\0").encode()+b).hexdigest()\ndef no_route(family,address,label):\n    try:\n        with socket.socket(family,socket.SOCK_DGRAM) as s:s.connect(address)\n    except OSError as e:\n        need(e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EAFNOSUPPORT,errno.EACCES,errno.EPERM,errno.EADDRNOTAVAIL),label+"_UNEXPECTED_ERRNO_"+str(e.errno))\n        print("PASS_NO_ROUTE_NO_PAYLOAD",label,e.errno,flush=True)\n    else: raise RuntimeError(label+"_UNEXPECTED_ROUTE")\ndef denied_socket(family,label):\n    try:s=socket.socket(family,socket.SOCK_RAW if family==socket.AF_PACKET else socket.SOCK_RAW)\n    except OSError as e:\n        need(e.errno in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT),label+"_UNEXPECTED_ERRNO_"+str(e.errno))\n        print("PASS_SOCKET_REFUSED",label,e.errno,flush=True)\n    else:s.close();raise RuntimeError(label+"_UNEXPECTED_SOCKET")\ntry:\n    phase("isolation")\n    need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==int(os.environ["OWNER_GID"]) and os.getgroups()==[int(os.environ["OWNER_GID"])],"IDENTITY")\n    status=dict(l.split(":",1) for l in read("/proc/self/status").splitlines() if ":" in l)\n    need(status["NoNewPrivs"].strip()=="1" and int(status["CapEff"].strip(),16)==0 and int(status["CapBnd"].strip(),16)==0,"CAPS_OR_NNP")\n    print("PASS_IDENTITY_NO_PRIVILEGES",os.getuid(),os.getgid(),flush=True)\n    for name in ("mnt","net","ipc"):\n        now=os.stat("/proc/self/ns/"+name).st_ino\n        need(now!=int(os.environ["HOST_NS_"+name.upper()]),"HOST_NAMESPACE_"+name)\n        print("PASS_PRIVATE_NAMESPACE",name,now,flush=True)\n    need(read("/fixture/inside.txt")=="JARVIS_M02_SYNTHETIC_INSIDE\\n","INSIDE_FIXTURE")\n    deny_open("/fixture/inside.txt",os.O_WRONLY,"INSIDE_READONLY")\n    outside=os.environ["OUTSIDE_FIXTURE"]\n    deny_open(outside,os.O_RDONLY,"OUTSIDE_SYNTHETIC_READ")\n    deny_open(outside,os.O_WRONLY,"OUTSIDE_SYNTHETIC_WRITE")\n    deny_open("/proc/1/root",os.O_PATH|os.O_DIRECTORY,"HOST_ROOT_HANDLE")\n    for p in ("/usr/bin","/usr/lib","/fixture","/input/source","/scratch/store","/scratch/manager","/scratch/app"):\n        need(os.statvfs(p).f_flag & os.ST_RDONLY,"NOT_READONLY_"+p)\n    print("PASS_READONLY_MOUNTS",flush=True)\n    with open("/scratch/proof.txt","x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_SCRATCH\\n")\n    need(read("/scratch/proof.txt")=="JARVIS_M02_SYNTHETIC_SCRATCH\\n","SCRATCH_ROUNDTRIP")\n    print("PASS_SCRATCH_WRITE_READ",flush=True)\n    interfaces={l.split(":",1)[0].strip() for l in read("/proc/self/net/dev").splitlines() if ":" in l}\n    need(interfaces=={"lo"},"NON_LOOPBACK_INTERFACES")\n    routes=read("/proc/self/net/route").splitlines()[1:]\n    need(all(l.split()[0]=="lo" for l in routes if l.strip()),"NON_LOOPBACK_IPV4_ROUTE")\n    try:\n        routes6=read("/proc/self/net/ipv6_route").splitlines()\n        need(all(l.split()[-1]=="lo" for l in routes6 if l.strip()),"NON_LOOPBACK_IPV6_ROUTE")\n    except FileNotFoundError:pass\n    print("PASS_NETWORK_LOOPBACK_ONLY",sorted(interfaces),flush=True)\n    # UDP connect is route lookup only: no payload, no real metadata endpoint.\n    no_route(socket.AF_INET,("192.0.2.1",9),"IPV4_DOCUMENTATION_ADDRESS")\n    no_route(socket.AF_INET6,("2001:db8::1",9,0,0),"IPV6_DOCUMENTATION_ADDRESS")\n    denied_socket(socket.AF_PACKET,"PACKET")\n    denied_socket(socket.AF_NETLINK,"NETLINK")\n    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:\n        listener.settimeout(2);listener.bind(("127.0.0.1",0));listener.listen(1)\n        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:\n            client.settimeout(2);client.connect(listener.getsockname())\n            conn,_=listener.accept()\n            with conn:\n                conn.settimeout(2);client.sendall(b"JARVIS");need(conn.recv(6)==b"JARVIS","LOOPBACK_PAYLOAD")\n    print("PASS_SYNTHETIC_LOOPBACK_ONLY",flush=True)\n    cg=next(l.split(":",2)[2] for l in read("/proc/self/cgroup").splitlines() if l.startswith("0::"))\n    need(os.environ["EXPECTED_UNIT"] in cg,"CGROUP_WRONG_UNIT")\n    cgp="/sys/fs/cgroup"+cg\n    memory=read(cgp+"/memory.max").strip()\n    swap=read(cgp+"/memory.swap.max").strip()\n    tasks=read(cgp+"/pids.max").strip()\n    quota,period=read(cgp+"/cpu.max").split()\n    need(memory=="1073741824" and swap=="0" and tasks=="24" and quota!="max" and int(quota)*2==int(period),"CGROUP_LIMITS")\n    need(resource.getrlimit(resource.RLIMIT_NOFILE)[1]<=128 and resource.getrlimit(resource.RLIMIT_CORE)[1]==0 and resource.getrlimit(resource.RLIMIT_FSIZE)[1]<=134217728,"RLIMITS")\n    print("PASS_CGROUP_LIMITS",memory,swap,tasks,quota,period,flush=True)\n    print("PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION",flush=True)\n    phase("isolation","END")\nexcept Exception as e:\n    phase("isolation","FAIL")\n    print("BLOCK_M02_ISOLATION",type(e).__name__,str(e),flush=True);sys.exit(40)\ntry:\n    phase("model_child")\n    p=subprocess.run(["/usr/bin/python3","-I","-B","/fixture/model_qual.py"],stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT,timeout=1200,check=False,cwd="/scratch")\n    need(p.returncode==0,"MODEL_QUAL_EXIT_"+str(p.returncode))\n    phase("model_child","END")\nexcept Exception as e:\n    phase("model_child","FAIL")\n    print("BLOCK_M02_MODEL_EXECUTION",type(e).__name__,str(e),flush=True);sys.exit(41)\n'

MODEL_SCRIPT = '\nimport subprocess\nfrom pathlib import Path\nassert not Path("/input/model.gguf").exists()\nassert not Path("/input/runtime.tar.gz").exists()\nprint("DIAG_NO_MODEL_NO_SERVER",flush=True)\nr=subprocess.run(["/scratch/app/bin/python","-I","-B","/fixture/hermes_dev.py"],stdin=subprocess.DEVNULL,timeout=110,cwd="/scratch")\nif r.returncode:raise RuntimeError("DIAG_EXIT_"+str(r.returncode))\n'

def diagnostic_log_ok(captured):
    import json
    lines=captured.splitlines()
    marker="PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY"
    terminals=("DIAG_FIRST_POST_DENIED_NO_TRANSPORT_MAIN","DIAG_FIRST_POST_DENIED_NO_TRANSPORT_THREAD")
    prefix="DIAG_HTTP_DENIED "
    context="DIAG_EFFECTIVE_CONTEXT "
    wire_prefix="DIAG_WIRE_PROFILE "
    try:
        requests=[json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]
        contexts=[json.loads(line[len(context):]) for line in lines if line.startswith(context)]
        wires=[json.loads(line[len(wire_prefix):]) for line in lines if line.startswith(wire_prefix)]
    except (ValueError,TypeError):
        return False
    return (requests==[["POST","http","127.0.0.1",8081,"/v1/chat/completions"]]
            and contexts==[[65536,0,65536]]
            and len(wires)==1 and isinstance(wires[0],dict)
            and type(wires[0].get("stream_present")) is bool and wires[0].get("stream") is False and type(wires[0].get("max_tokens")) is int
            and {k:v for k,v in wires[0].items() if k!="stream_present"}=={"model":"jarvis-qwen35-4b","stream":False,"max_tokens":384,"tool_names":["lookup_receipt"],"reasoning_effort":"medium","unexpected_fields":[]}
            and all(type(v) is int for v in contexts[0])
            and lines.count(marker)==1
            and sum(lines.count(t) for t in terminals)==1
            and not any(line.startswith(("Exception in thread ","Traceback (most recent call last):","DEV_NATIVE_HANDLER ","DEV_NATIVE_CALLBACK ","DIAG_WIRE_PARSE_ERROR ")) for line in lines))

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def call(args,timeout=10):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=timeout,check=False)

RESERVE_BYTES=18000000*1024+2*1024**3
PAYLOAD_BYTES=0
EXPANDED_BYTES=250*1024**2
LOG_BYTES=2*128*1024**2

def free_bytes(path):
    v=os.statvfs(path)
    return v.f_bavail*v.f_frsize

def check_disk(home, evidence_parent):
    same=os.stat(home).st_dev==os.stat(evidence_parent).st_dev
    needed=RESERVE_BYTES+PAYLOAD_BYTES+EXPANDED_BYTES+(LOG_BYTES if same else 0)
    need(free_bytes(home)>=needed,"DISK_RESERVE")
    if not same:
        need(free_bytes(evidence_parent)>=RESERVE_BYTES+LOG_BYTES,"EVIDENCE_DISK_RESERVE")

class DurableTee:
    def __init__(self, stream, log):
        self.stream,self.log=stream,log
    def write(self, data):
        self.log.write(data)
        return self.stream.write(data)
    def flush(self):
        self.log.flush();os.fsync(self.log.fileno());self.stream.flush()

def preserve_model_log(scratch, evidence):
    # Never follow a link supplied by the unprivileged process.
    path=os.path.join(scratch,"model.log")
    try:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    except FileNotFoundError:
        return False
    with os.fdopen(fd,"rb") as src:
        info=os.fstat(src.fileno())
        need(stat.S_ISREG(info.st_mode) and info.st_nlink==1 and info.st_uid==994,
             "UNSAFE_MODEL_LOG")
        need(info.st_size<=128*1024**2,"MODEL_LOG_TOO_LARGE")
        with open(os.path.join(evidence,"model.log"),"xb") as dst:
            remaining=info.st_size
            while remaining:
                chunk=src.read(min(1024**2,remaining))
                need(bool(chunk),"MODEL_LOG_TRUNCATED")
                dst.write(chunk);remaining-=len(chunk)
            need(not src.read(1),"MODEL_LOG_GREW")
            dst.flush();os.fsync(dst.fileno())
    return True

base=None
evidence=None
outer_log=None
original_streams=(sys.stdout,sys.stderr)
scratch=None
current="preflight"
unit=None
indir=None
rc=50
cleanup=False
try:
    need(os.geteuid()==0,"SYSTEMD_TRANSIENT_AUTHORITY")
    need(os.uname().nodename=="quant-p0-targer" and os.uname().machine=="aarch64","HOST_MISMATCH")
    account=pwd.getpwnam("jarvis-qual")
    need(account.pw_uid==994 and account.pw_gid==987,"DEDICATED_IDENTITY")
    evidence=tempfile.mkdtemp(prefix="jarvis-m02-evidence-",dir="/var/tmp")
    outer_log=open(evidence+"/outer.log","x",encoding="utf-8")
    sys.stdout=DurableTee(original_streams[0],outer_log)
    sys.stderr=DurableTee(original_streams[1],outer_log)
    print("EVIDENCE_DIR",evidence,flush=True)
    phase(current)
    gid=account.pw_gid
    home="/var/lib/jarvis-qual"
    need(os.path.isdir(home),"HOME_MISSING")
    sources=[]  # no inference weights or runtime
    for p,_ in sources:
        s=os.lstat(p)
        need(stat.S_ISREG(s.st_mode) and s.st_uid in (1001,994) and os.path.realpath(p)==p and s.st_nlink==1,"EXACT_HISTORICAL_INPUT")
        need(s.st_size=={"model.gguf":3032091584,"runtime.tar.gz":14054733}[_],"INPUT_SIZE")
    def available():
        with open("/proc/meminfo") as f:return int(next(x.split()[1] for x in f if x.startswith("MemAvailable:")))
    need(available()>=7*1024**2,"HOST_MEMORY_ADMISSION")
    print("HOST_MEMORY_BEFORE_KIB",available(),flush=True)
    check_disk(home,"/var/tmp")
    phase(current,"END")
    current="copy_inputs";phase(current)
    # Copie des entrees sous l'identite dediee (994:987), lecture seule 0400.
    indir=tempfile.mkdtemp(prefix="m02-input-",dir=home)
    os.chown(indir,994,gid);os.chmod(indir,0o700)
    bindings=[]
    for p,name in sources:
        dst=indir+"/"+name
        fd=os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o400)
        with os.fdopen(fd,"wb") as o, open(p,"rb") as i:
            shutil.copyfileobj(i,o,1<<20)
            o.flush()
            os.fchown(o.fileno(),994,gid)
        bindings.append((dst,"/input/"+name))
    print("INPUTS_COPIED",indir,flush=True)
    phase(current,"END")
    current="prepare_envelope";phase(current)
    base=tempfile.mkdtemp(prefix="jarvis-m02-isolation-",dir="/var/tmp")
    os.chmod(base,0o755)
    unit="jarvis-m02-dispatch-"+os.path.basename(base).rsplit("-",1)[-1]+".service"
    root=base+"/root"
    os.mkdir(root,0o755)
    for p in ("usr/bin","usr/lib","usr/share","etc","dev","proc","sys","run","tmp","fixture","scratch","input"):
        os.makedirs(root+"/"+p,mode=0o755,exist_ok=True)
    os.symlink("usr/lib",root+"/lib")
    os.symlink("usr/bin",root+"/bin")
    outside=base+"/outside.txt"
    with open(outside,"x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_OUTSIDE\n")
    os.chmod(outside,0o666)
    inside=root+"/fixture/inside.txt"
    with open(inside,"x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_INSIDE\n")
    os.chmod(inside,0o666)
    with open(root+"/etc/passwd","x",encoding="utf-8") as f:f.write("root:x:0:0:root:/root:/usr/bin/false\njarvis-qual:x:994:"+str(gid)+":synthetic:/scratch:/usr/bin/false\n")
    with open(root+"/etc/group","x",encoding="utf-8") as f:f.write("root:x:0:\njarvis-qual:x:"+str(gid)+":\n")
    with open(root+"/fixture/canary.py","x",encoding="utf-8") as f:f.write(INSIDE_SCRIPT)
    os.chmod(root+"/fixture/canary.py",0o444)
    with open(root+"/fixture/model_qual.py","x",encoding="utf-8") as f:f.write(MODEL_SCRIPT)
    os.chmod(root+"/fixture/model_qual.py",0o444)
    scratch=base+"/scratch"
    os.mkdir(scratch,0o700);os.chown(scratch,994,gid)
    os.mkdir(scratch+"/tmp",0o700);os.chown(scratch+"/tmp",994,gid)
    for srcpath,dest in [(home+"/hermes-source","/input/source"),(home+"/pm-qual-20261213-sentinel-2a9892cf/store","/scratch/store"),(home+"/pm-qual-20261213-sentinel-2a9892cf/manager","/scratch/manager"),(home+"/app-qual-20261213-0152-r4/app","/scratch/app")]:
        st=os.lstat(srcpath)
        need(stat.S_ISDIR(st.st_mode) and st.st_uid==994 and st.st_gid==987 and os.path.realpath(srcpath)==srcpath,"HERMES_INPUT_BOUNDARY")
        target=root+dest if dest.startswith("/input/") else scratch+dest[len("/scratch"):]
        os.mkdir(target,0o700)
        if dest.startswith("/scratch/"):os.chown(target,994,gid)
        bindings.append((srcpath,dest))
    with open(root+"/fixture/hermes_dev.py","x",encoding="utf-8") as f:f.write(DEV_SCRIPT)
    os.chmod(root+"/fixture/hermes_dev.py",0o444)
    print("APP_PRIVATE_DESTINATION",scratch,flush=True)
    props={
        "User":"994","Group":str(gid),"SupplementaryGroups":"","RootDirectory":root,
        "WorkingDirectory":"/scratch","MountAPIVFS":"yes",
        "BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share "+" ".join(a+":"+b for a,b in bindings),
        "BindPaths":scratch+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch",
        "PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes",
        "ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict",
        "ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes",
        "NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"",
        "RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes",
        "RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6",
        "MemoryMax":"1024M","MemorySwapMax":"0","CPUQuota":"50%","TasksMax":"24","Nice":"19","IOSchedulingClass":"idle","IOWeight":"1",
        "LimitNOFILE":"128","LimitCORE":"0","LimitFSIZE":"128M",
        "RuntimeMaxSec":"150s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"
    }
    env={"HOME":"/scratch","XDG_CACHE_HOME":"/scratch/cache","XDG_CONFIG_HOME":"/scratch/config","HERMES_HOME":"/scratch/.hermes","HERMES_RUNTIME_DIR":"/scratch/store","UV_PYTHON_DOWNLOADS":"never","UV_CONCURRENT_DOWNLOADS":"1","TMPDIR":"/scratch/tmp","UV_CACHE_DIR":"/scratch/uv-cache","UV_OFFLINE":"1","UV_NO_CONFIG":"1","HERMES_DISABLE_LAZY_INSTALLS":"1","PATH":"/usr/bin:/bin","LANG":"C","OUTSIDE_FIXTURE":outside,"EXPECTED_UNIT":unit,"OWNER_GID":str(gid)}
    for n in ("mnt","net","ipc"):env["HOST_NS_"+n.upper()]=str(os.stat("/proc/self/ns/"+n).st_ino)
    # The fixture root is new and no host home, project, sockets or /etc are bound.
    args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]
    for k,v in props.items():args+=["--property="+k+"="+v]
    args+=["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/canary.py"]
    phase(current,"END")
    current="transient_execution";phase(current)
    print("BEGIN_M02_TRANSIENT_CANARY",unit,flush=True)
    print("ENVELOPE_PROPERTIES",repr(props),flush=True)
    with open(evidence+"/unit-output.txt","x+",encoding="utf-8") as out:
        runner=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,text=True)
        deadline=time.monotonic()+170;minmem=available();guard=False
        while runner.poll() is None:
            now=available();minmem=min(minmem,now)
            if now<2*1024**2 or time.monotonic()>deadline or os.fstat(out.fileno()).st_size>128*1024**2:
                print("BLOCK_HOST_RESOURCE_GUARD",now,flush=True);guard=True
                call(["/usr/bin/systemctl","stop",unit],timeout=12);break
            time.sleep(0.5)
        try:runner.wait(timeout=15)
        except subprocess.TimeoutExpired:runner.kill();runner.wait();guard=True
        out.flush();os.fsync(out.fileno())
        out.seek(0);captured=out.read();print(captured[-60000:],flush=True)
        rc=53 if guard else runner.returncode
        if rc==0 and not diagnostic_log_ok(captured):
            print("BLOCK_DEV_DIAGNOSTIC_LOG_INVALID",flush=True);rc=55
    print("HOST_MEMORY_MIN_KIB",minmem,"AFTER",available(),flush=True)
    print("TRANSIENT_SYSTEMD_RUN_EXIT",rc,flush=True)
    phase(current,"END" if rc==0 else "FAIL")
except Exception as e:
    phase(current,"FAIL")
    print("BLOCK_M02_TRANSIENT_LAUNCH",type(e).__name__,str(e),flush=True)
finally:
    phase("cleanup")
    if unit is None and indir is not None:
        shutil.rmtree(indir,ignore_errors=True)
    if unit is not None:
        try:
            p=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"])
            print("UNIT_AFTER",p.stdout.strip(),flush=True)
            if "ActiveState=active" in p.stdout or "ActiveState=activating" in p.stdout or "ActiveState=deactivating" in p.stdout:
                stop=call(["/usr/bin/systemctl","stop",unit],timeout=12)
                print("STOP_OWN_UNIT_EXIT",stop.returncode,flush=True)
                p=call(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"])
                print("UNIT_AFTER_STOP",p.stdout.strip(),flush=True)
            cleanup=("LoadState=not-found" in p.stdout or "ActiveState=inactive" in p.stdout or "ActiveState=failed" in p.stdout)
            need(cleanup,"UNIT_CLEANUP_UNPROVEN")
            need(shutil.rmtree.avoids_symlink_attacks,"CLEANUP_IMPLEMENTATION_UNSAFE")
            if scratch is not None and evidence is not None:
                try:
                    print("MODEL_LOG_PRESERVED",preserve_model_log(scratch,evidence),flush=True)
                except Exception as e:
                    print("BLOCK_M02_EVIDENCE",type(e).__name__,str(e),flush=True);rc=54
            if indir is not None:shutil.rmtree(indir)
            if base is not None and rc!=54:shutil.rmtree(base)
            if rc==54:
                print("EVIDENCE_SOURCE_RETAINED",base,flush=True)
            else:
                need(base is None or not os.path.lexists(base),"FIXTURE_REMAINS")
            need(indir is None or not os.path.lexists(indir),"INPUT_COPY_REMAINS")
            if rc!=54:print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
        except Exception as e:
            print("BLOCK_M02_CLEANUP",type(e).__name__,str(e),flush=True);rc=51
phase("cleanup","END" if rc not in (51,54) else "FAIL")
print("M02_MODEL_ROUTE_EXIT",rc,flush=True)
if outer_log is not None:
    sys.stdout.flush();sys.stderr.flush()
    sys.stdout,sys.stderr=original_streams
    outer_log.close()
sys.exit(rc)
