import os,sys,stat,tempfile,shutil,subprocess,pwd,grp,time,hashlib,json,secrets,runpy
_ps=subprocess.run(["ps","-u","994","-o","pid="],capture_output=True,text=True)
if _ps.returncode not in (0,1) or _ps.stdout.strip():raise RuntimeError("DEDICATED_USER_ALREADY_ACTIVE")
if subprocess.check_output(["systemctl","list-units","--all","--state=active,activating,deactivating","--no-legend","jarvis-*.service"],text=True).strip():raise RuntimeError("EXISTING_JARVIS_UNIT")

def phase(name, event="START"):
    print("M02_PHASE", name, event, "wall_ns", time.time_ns(),
          "monotonic_ns", time.monotonic_ns(), flush=True)


DEV_SCRIPT = 'import os,sys,json,hashlib,secrets,time\nfrom pathlib import Path\nimport httpx\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\nroot=Path(\'/input/source\')\nneed(os.getuid()==994,\'DEDICATED_UID\')\nneed(str(Path(sys.prefix))==\'/scratch/app\',\'VENV_IDENTITY\')\nfor rel,expected in [(\'run_agent.py\',\'4a417b77caebaf63cb4801f7a55511697c5a85e1\'),(\'tools/registry.py\',\'cdb33762d9fdf370ddba65d7f7445e7403ab9d7f\'),(\'uv.lock\',\'274f123cf618acc6ca87aaa55376dfb6f7abda34\'),(\'agent/turn_facade.py\',\'bdd47d72575e027a9684ac902fc09f273e2c4874\'),(\'agent/tool_executor.py\',\'e94cc397f6688253036b3d2935c7e59bc5f405b1\'),(\'tools/calls.py\',\'79bf9a7733e2b3cb90a476aca730400671137bb8\'),(\'agent/agent_init.py\',\'36e949741a0578e916cf8b72c6b2dc211fd4ad90\'),(\'agent/agent_init_ollama.py\',\'b93af6a3f128c6acc0702c39a7dab21e4c62ee86\'),(\'agent/reasoning_params.py\',\'da6c08cb136265bea1c47ee8664592b4118764c6\'),(\'agent/chat_completion_helpers.py\',\'98aff7f401b37987ee168a42906aec84a65e06f7\'),(\'hermes_cli/models_local.py\',\'80aa1c20b75bd76d4ae91ace48cdb56880338296\'),(\'plugins/model-providers/custom/__init__.py\',\'8a0366f6ad3ca7f7fc006d532f4df6bb6aac44eb\'),(\'agent/transports/chat_completions.py\',\'0d5e01b82cba745f8e8c1dad13d763c91d4507f7\'),(\'agent/reasoning_effort.py\',\'7722e730d854caffabb62951155d7ba015bd5c39\'),(\'tools/toolsets.py\',\'883987818575a5d63fae3ec45c0278eefe581282\')]:\n    raw=(root/rel).read_bytes()\n    need(hashlib.sha1(b\'blob \'+str(len(raw)).encode()+b\'\\0\'+raw).hexdigest()==expected,\'SOURCE_DRIFT_\'+rel)\nneed(hashlib.file_digest(open(sys.executable,\'rb\'),\'sha256\').hexdigest()==\'9d9e7b954f88f8c1acba21bdefce6689ddcdd9004cb2f6870ef968994d747571\',\'PYTHON_PIN\')\nprint(\'PASS_DEV_HERMES_SOURCE_AND_PYTHON_PINS\',flush=True)\nPath(os.environ[\'HERMES_HOME\']).mkdir(mode=0o700,exist_ok=False)\n(Path(os.environ[\'HERMES_HOME\'])/\'config.yaml\').write_text(\'tools:\\n  tool_search:\\n    enabled: off\\nmodel:\\n  default: jarvis-qwen35-4b\\n  provider: custom\\n  base_url: http://127.0.0.1:8081/v1\\n  context_length: 65536\\n  ollama_num_ctx: 0\\n  streaming: false\\nagent:\\n  execution_guidance: false\\n  task_completion_guidance: false\\n  parallel_tool_call_guidance: false\\n  api_max_retries: 1\\n  tool_use_enforcement: false\\n  environment_probe: false\\n  bot_mode_protocol: false\\n\',encoding=\'utf-8\')\n(Path(os.environ[\'HERMES_HOME\'])/\'SOUL.md\').write_text(\'JARVIS synthetic receipt reviewer. Follow task-specific instructions. No external actions.\\n\',encoding=\'utf-8\')\nneed(not Path("/proc/meminfo").exists(),"PROC_SUBSET_MUST_REMAIN")\ntele=Path("/fixture/host-meminfo")\nneed(tele.stat().st_size==0 and os.statvfs(tele).f_flag & os.ST_RDONLY,"QA_LIVE_READONLY_MEMINFO")\nneed(int(next(l.split()[1] for l in tele.read_text().splitlines() if l.startswith("MemAvailable:")))>=1048576,"QA_MEMORY_HEADROOM")\np=Path("/fixture/qa/admission.json")\ndigest=Path("/fixture/qa/admission.sha256").read_text().strip()\nneed(hashlib.sha256(p.read_bytes()).hexdigest()==digest,"QA_ADMISSION_DIGEST")\nprint("QA_FIRST_REAL_EXECUTION_ADMITTED_FIXTURE_ONLY",digest,flush=True)\nimport runpy\nsys.path.insert(0,"/fixture/qa")\nsys.path.insert(0,str(root))\nsource=root/"agent/model_metadata_http.py"\nb=source.read_bytes()\nneed(hashlib.sha1(b"blob "+str(len(b)).encode()+b"\\0"+b).hexdigest()=="47a06a9a41757b8a6cefd3b3342271d4277f34c3","QA_NATIVE_OFFLINE_PIN")\nfrom agent import model_metadata_http\nsys.argv=["/fixture/qa/capture_first_real.py","--admission",str(p),"--expected-admission-sha256",digest,"--execute-admitted-first-case"]\n# Native metadata-only offline resolver. The collector still refuses all non-POST and off-route traffic.\nwith model_metadata_http.offline():\n    need(model_metadata_http.is_offline(),"QA_NATIVE_OFFLINE_CONTEXT")\n    print("PASS_QA_NATIVE_METADATA_OFFLINE",flush=True)\n    runpy.run_path(sys.argv[0],run_name="__main__")\n\n'

INSIDE_SCRIPT = 'import os,sys,stat,socket,errno,resource,subprocess,hashlib,time\n\ndef phase(name, event="START"):\n    print("M02_PHASE", name, event, "wall_ns", time.time_ns(),\n          "monotonic_ns", time.monotonic_ns(), flush=True)\n\ndef need(ok,msg):\n    if not ok: raise RuntimeError(msg)\ndef read(path):\n    with open(path,encoding="utf-8") as f:return f.read()\ndef deny_open(path,flags,label):\n    try: fd=os.open(path,flags)\n    except OSError as e:\n        need(e.errno in (errno.ENOENT,errno.EACCES,errno.EPERM,errno.EROFS,errno.ENOTDIR),label+"_UNEXPECTED_ERRNO_"+str(e.errno))\n        print("PASS_DENIAL",label,e.errno,flush=True)\n    else:\n        os.close(fd);raise RuntimeError(label+"_UNEXPECTED_ACCESS")\ndef digest(path):\n    with open(path,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()\ndef blob(path):\n    with open(path,"rb") as f:\n        b=f.read()\n    return hashlib.sha1(("blob "+str(len(b))+"\\0").encode()+b).hexdigest()\ndef no_route(family,address,label):\n    try:\n        with socket.socket(family,socket.SOCK_DGRAM) as s:s.connect(address)\n    except OSError as e:\n        need(e.errno in (errno.ENETUNREACH,errno.EHOSTUNREACH,errno.EAFNOSUPPORT,errno.EACCES,errno.EPERM,errno.EADDRNOTAVAIL),label+"_UNEXPECTED_ERRNO_"+str(e.errno))\n        print("PASS_NO_ROUTE_NO_PAYLOAD",label,e.errno,flush=True)\n    else: raise RuntimeError(label+"_UNEXPECTED_ROUTE")\ndef denied_socket(family,label):\n    try:s=socket.socket(family,socket.SOCK_RAW if family==socket.AF_PACKET else socket.SOCK_RAW)\n    except OSError as e:\n        need(e.errno in (errno.EPERM,errno.EACCES,errno.EAFNOSUPPORT,errno.EPROTONOSUPPORT),label+"_UNEXPECTED_ERRNO_"+str(e.errno))\n        print("PASS_SOCKET_REFUSED",label,e.errno,flush=True)\n    else:s.close();raise RuntimeError(label+"_UNEXPECTED_SOCKET")\ntry:\n    phase("isolation")\n    need(os.getuid()==994 and os.geteuid()==994 and os.getgid()==int(os.environ["OWNER_GID"]) and os.getgroups()==[int(os.environ["OWNER_GID"])],"IDENTITY")\n    status=dict(l.split(":",1) for l in read("/proc/self/status").splitlines() if ":" in l)\n    need(status["NoNewPrivs"].strip()=="1" and int(status["CapEff"].strip(),16)==0 and int(status["CapBnd"].strip(),16)==0,"CAPS_OR_NNP")\n    print("PASS_IDENTITY_NO_PRIVILEGES",os.getuid(),os.getgid(),flush=True)\n    for name in ("mnt","net","ipc"):\n        now=os.stat("/proc/self/ns/"+name).st_ino\n        need(now!=int(os.environ["HOST_NS_"+name.upper()]),"HOST_NAMESPACE_"+name)\n        print("PASS_PRIVATE_NAMESPACE",name,now,flush=True)\n    need(read("/fixture/inside.txt")=="JARVIS_M02_SYNTHETIC_INSIDE\\n","INSIDE_FIXTURE")\n    deny_open("/fixture/inside.txt",os.O_WRONLY,"INSIDE_READONLY")\n    outside=os.environ["OUTSIDE_FIXTURE"]\n    deny_open(outside,os.O_RDONLY,"OUTSIDE_SYNTHETIC_READ")\n    deny_open(outside,os.O_WRONLY,"OUTSIDE_SYNTHETIC_WRITE")\n    deny_open("/proc/1/root",os.O_PATH|os.O_DIRECTORY,"HOST_ROOT_HANDLE")\n    for p in ("/usr/bin","/usr/lib","/fixture","/input/model.gguf","/input/runtime.tar.gz","/input/source","/scratch/store","/scratch/manager","/scratch/app"):\n        need(os.statvfs(p).f_flag & os.ST_RDONLY,"NOT_READONLY_"+p)\n    print("PASS_READONLY_MOUNTS",flush=True)\n    with open("/scratch/proof.txt","x",encoding="utf-8") as f:f.write("JARVIS_M02_SYNTHETIC_SCRATCH\\n")\n    need(read("/scratch/proof.txt")=="JARVIS_M02_SYNTHETIC_SCRATCH\\n","SCRATCH_ROUNDTRIP")\n    print("PASS_SCRATCH_WRITE_READ",flush=True)\n    interfaces={l.split(":",1)[0].strip() for l in read("/proc/self/net/dev").splitlines() if ":" in l}\n    need(interfaces=={"lo"},"NON_LOOPBACK_INTERFACES")\n    routes=read("/proc/self/net/route").splitlines()[1:]\n    need(all(l.split()[0]=="lo" for l in routes if l.strip()),"NON_LOOPBACK_IPV4_ROUTE")\n    try:\n        routes6=read("/proc/self/net/ipv6_route").splitlines()\n        need(all(l.split()[-1]=="lo" for l in routes6 if l.strip()),"NON_LOOPBACK_IPV6_ROUTE")\n    except FileNotFoundError:pass\n    print("PASS_NETWORK_LOOPBACK_ONLY",sorted(interfaces),flush=True)\n    # UDP connect is route lookup only: no payload, no real metadata endpoint.\n    no_route(socket.AF_INET,("192.0.2.1",9),"IPV4_DOCUMENTATION_ADDRESS")\n    no_route(socket.AF_INET6,("2001:db8::1",9,0,0),"IPV6_DOCUMENTATION_ADDRESS")\n    denied_socket(socket.AF_PACKET,"PACKET")\n    denied_socket(socket.AF_NETLINK,"NETLINK")\n    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as listener:\n        listener.settimeout(2);listener.bind(("127.0.0.1",0));listener.listen(1)\n        with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as client:\n            client.settimeout(2);client.connect(listener.getsockname())\n            conn,_=listener.accept()\n            with conn:\n                conn.settimeout(2);client.sendall(b"JARVIS");need(conn.recv(6)==b"JARVIS","LOOPBACK_PAYLOAD")\n    print("PASS_SYNTHETIC_LOOPBACK_ONLY",flush=True)\n    cg=next(l.split(":",2)[2] for l in read("/proc/self/cgroup").splitlines() if l.startswith("0::"))\n    need(os.environ["EXPECTED_UNIT"] in cg,"CGROUP_WRONG_UNIT")\n    cgp="/sys/fs/cgroup"+cg\n    memory=read(cgp+"/memory.max").strip()\n    swap=read(cgp+"/memory.swap.max").strip()\n    tasks=read(cgp+"/pids.max").strip()\n    quota,period=read(cgp+"/cpu.max").split()\n    need(memory=="9663676416" and swap=="0" and tasks=="24" and quota=="max" and len(os.sched_getaffinity(0))==2,"CGROUP_LIMITS")\n    need(resource.getrlimit(resource.RLIMIT_NOFILE)[1]<=128 and resource.getrlimit(resource.RLIMIT_CORE)[1]==0 and resource.getrlimit(resource.RLIMIT_FSIZE)[1]<=134217728,"RLIMITS")\n    print("PASS_CGROUP_LIMITS",memory,swap,tasks,quota,period,flush=True)\n    print("PASS_SCOPE_M02_TRANSIENT_SYNTHETIC_ISOLATION",flush=True)\n    phase("isolation","END")\nexcept Exception as e:\n    phase("isolation","FAIL")\n    print("BLOCK_M02_ISOLATION",type(e).__name__,str(e),flush=True);sys.exit(40)\ntry:\n    phase("model_child")\n    p=subprocess.run(["/usr/bin/python3","-I","-B","/fixture/model_qual.py"],stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT,timeout=1200,check=False,cwd="/scratch")\n    need(p.returncode==0,"MODEL_QUAL_EXIT_"+str(p.returncode))\n    phase("model_child","END")\nexcept Exception as e:\n    phase("model_child","FAIL")\n    print("BLOCK_M02_MODEL_EXECUTION",type(e).__name__,str(e),flush=True);sys.exit(41)\n'

MODEL_SCRIPT = 'import os,sys,stat,hashlib,tarfile,subprocess,json,time,urllib.request,urllib.error,signal\nfrom pathlib import Path\n\ndef phase(name, event="START"):\n    print("M02_PHASE", name, event, "wall_ns", time.time_ns(),\n          "monotonic_ns", time.monotonic_ns(), flush=True)\n\ndef need(ok,label):\n    if not ok: raise RuntimeError(label)\ndef pin(p,size,sha):\n    s=p.lstat()\n    need(stat.S_ISREG(s.st_mode) and s.st_uid==994 and s.st_size==size and s.st_nlink==1,"METADATA_"+p.name)\n    with p.open("rb") as f: got=hashlib.file_digest(f,"sha256").hexdigest()\n    need(got==sha,"HASH_"+p.name)\n    print("PASS_PIN",p.name,size,got,flush=True)\ndef request(path,data=None,timeout=3):\n    op=urllib.request.build_opener(urllib.request.ProxyHandler({}))\n    req=urllib.request.Request("http://127.0.0.1:8081"+path,data=json.dumps(data).encode() if data is not None else None,headers={"Content-Type":"application/json"})\n    with op.open(req,timeout=timeout) as r:\n        need(r.status==200,"HTTP_"+path)\n        return json.loads(r.read(65536))\nproc=None\ncurrent="pin"\ntry:\n    phase(current)\n    weights=Path("/input/model.gguf");archive=Path("/input/runtime.tar.gz")\n    pin(archive,14054733,"263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e")\n    pin(weights,3032091584,"217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14")\n    phase(current,"END")\n    current="extract";phase(current)\n    runtime=Path("/scratch/runtime");runtime.mkdir(mode=0o700)\n    with tarfile.open(archive,"r:gz") as t:\n        members=t.getmembers()\n        need(len(members)<=1024 and sum(m.size for m in members)<=250*1024**2 and all(m.size<=128*1024**2 for m in members),"ARCHIVE_BOUNDS")\n        t.extractall(runtime,filter="data")\n    binary=runtime/"llama-b11742/llama-server"\n    need(binary.is_file() and binary.resolve().is_relative_to(runtime) and os.access(binary,os.X_OK),"RUNTIME_BINARY")\n    child={"HOME":"/scratch","PATH":"/usr/bin:/bin","LANG":"C","LD_LIBRARY_PATH":str(binary.parent),"TMPDIR":"/scratch/tmp"}\n    phase(current,"END")\n    current="version";phase(current)\n    p=subprocess.run([str(binary),"--version"],env=child,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=10)\n    print("RUNTIME_VERSION",p.returncode,p.stdout[-3000:],flush=True);need(p.returncode==0 and "11742" in p.stdout,"RUNTIME_VERSION")\n    helptext=subprocess.run([str(binary),"--help"],env=child,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=15,check=True).stdout\n    need("--reasoning" in helptext and "--reasoning-effort" in helptext,"PINNED_RUNTIME_REASONING_FLAGS")\n    print("PASS_RUNTIME_REASONING_HELP",flush=True)\n    args=[str(binary),"--model",str(weights),"--host","127.0.0.1","--port","8081","--alias","jarvis-qwen35-4b","--ctx-size","65536","--parallel","1","--threads","2","--threads-batch","2","--threads-http","1","--cache-type-k","q8_0","--cache-type-v","q8_0","--flash-attn","on","--jinja","--no-ui","--no-agent","--no-ui-mcp-proxy","--no-warmup","--load-mode","mmap","--reasoning","off"]\n    print("MODEL_COMMAND",args,flush=True)\n    phase(current,"END")\n    current="startup";phase(current)\n    with open("/scratch/model.log","xb") as log:\n        proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=child,cwd="/scratch")\n        deadline=time.monotonic()+600\n        while time.monotonic()<deadline:\n            need(proc.poll() is None,"MODEL_EXIT_BEFORE_READY_"+str(proc.returncode))\n            try:\n                health=request("/health",timeout=1)\n                if health.get("status")=="ok":break\n            except (OSError,ValueError,RuntimeError):pass\n            time.sleep(.5)\n        else:raise RuntimeError("MODEL_READY_TIMEOUT")\n        print("PASS_MODEL_HEALTH_LOCAL",health,flush=True)\n        phase(current,"END")\n        current="endpoint";phase(current)\n        models=request("/v1/models")\n        need([x["id"] for x in models["data"]]==["jarvis-qwen35-4b"],"MODEL_ALIAS")\n        # No other network interfaces or host endpoint are available.\n        listen=[]\n        for row in Path("/proc/self/net/tcp").read_text().splitlines()[1:]:\n            a=row.split()\n            if a[3]=="0A":listen.append(a[1])\n        need(listen==["0100007F:1F91"],"UNEXPECTED_LISTENER_"+str(listen))\n        print("PASS_MODEL_LOOPBACK_LISTENER",listen,flush=True)\n        props=request("/props",timeout=3)\n        need(props.get("default_generation_settings",{}).get("n_ctx")==65536,"QA_SERVED_CONTEXT_PIN")\n        print("PASS_QA_SERVED_CONTEXT_PIN",65536,flush=True)\n        phase(current,"END")\n        current="hermes_dev";phase(current)\n        p=subprocess.run(["/scratch/app/bin/python","-I","-B","/fixture/hermes_dev.py"],stdin=subprocess.DEVNULL,stderr=subprocess.STDOUT,timeout=375,check=False,cwd="/scratch")\n        print("DEV_HERMES_PROCESS_EXIT",p.returncode,flush=True)\n        need(p.returncode==0,"DEV_HERMES_EXIT_"+str(p.returncode))\n        phase(current,"END")\nexcept Exception as e:\n    phase(current,"FAIL")\n    print("BLOCK_M02_DEDICATED_MODEL",type(e).__name__,str(e),flush=True);raise\nfinally:\n    phase("model_teardown")\n    if proc is not None:\n        if proc.poll() is None:\n            proc.terminate()\n            try:proc.wait(timeout=8)\n            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=3)\n        print("OWN_MODEL_PROCESS_EXIT",proc.returncode,flush=True)\n    p=Path("/scratch/model.log")\n    if p.is_file():\n        with p.open("rb") as f:\n            f.seek(max(0,p.stat().st_size-18000))\n            print("MODEL_LOG_TAIL",f.read().decode("utf-8","replace"),flush=True)\n    phase("model_teardown","END")\n'

def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def call(args,timeout=10):
    return subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace",timeout=timeout,check=False)

RESERVE_BYTES=18000000*1024+2*1024**3
PAYLOAD_BYTES=3032091584+14054733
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
    sources=[("/home/ubuntu/jarvis-reuse.pj6wmLVd/models/Qwen3.5-4B-Q4_K_M.gguf","model.gguf"),("/home/ubuntu/jarvis-qwen-gate.ydTiI2Dx/runtime.tar.gz","runtime.tar.gz")]
    for p,_ in sources:
        s=os.lstat(p)
        need(stat.S_ISREG(s.st_mode) and s.st_uid in (1001,994) and os.path.realpath(p)==p and s.st_nlink==1,"EXACT_HISTORICAL_INPUT")
        need(s.st_size=={"model.gguf":3032091584,"runtime.tar.gz":14054733}[_],"INPUT_SIZE")
    def available():
        with open("/proc/meminfo") as f:return int(next(x.split()[1] for x in f if x.startswith("MemAvailable:")))
    need(available()>=10*1024**2,"HOST_MEMORY_ADMISSION_EXCLUSIVE")
    for u in ("quant-local-model.service","quant-research-worker-v2.timer"):
        state=call(["/usr/bin/systemctl","show",u,"-p","ActiveState","-p","UnitFileState","-p","MainPID"]).stdout
        need("ActiveState=inactive" in state and "UnitFileState=disabled" in state,"QUANT_NOT_RELEASED_"+u)
    q=call(["/usr/bin/systemctl","list-units","--all","--state=active,activating,deactivating","--no-legend","quant-*.service","quant-*.timer"]).stdout.strip()
    need(not q,"QUANT_ACTIVE_UNITS")
    print("PASS_EXCLUSIVE_ARM_QUANT_INACTIVE_DISABLED",flush=True)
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
    unit="jarvis-m02-model-"+os.path.basename(base).rsplit("-",1)[-1]+".service"
    root=base+"/root"
    os.mkdir(root,0o755)
    for p in ("usr/bin","usr/lib","usr/share","etc","dev","proc","sys","run","tmp","fixture","scratch","input"):
        os.makedirs(root+"/"+p,mode=0o755,exist_ok=True)
    for p in ("model.gguf","runtime.tar.gz"):
        with open(root+"/input/"+p,"xb"):pass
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
    qa=root+"/fixture/qa";os.mkdir(qa,0o755)
    qa_files={'FROZEN.md': ('/home/ubuntu/jarvis-m02-qa-original-4m7xcc03/FROZEN.md', 'd04e627c58692c8bbe6da759881abff6a16fb5715f2a9365f104db425b9d8de8'), 'decision-v1.json': ('/home/ubuntu/jarvis-m02-qa-original-4m7xcc03/decision-v1.json', '861e575f48a39c7c0f3ccfb80086e02328107539f44fa646c97ec809b6c87267'), 'qa_m02.py': ('/home/ubuntu/jarvis-m02-qa-original-4m7xcc03/qa_m02.py', '2ad4ba3dcf4ee6c3aea8e4ffc9ffb0c00c01a2ee45253390d7a5480c7d4c6bec'), 'capture_first_real.py': ('/var/tmp/jarvis-m02-qa-path-revision-o4dxwy1u/capture_first_real.py', 'b54d5e93417fe7fb57e98bd01122eedfc9687766fd92c76be4fc80ffb60e093f')}
    for n,(f,h) in qa_files.items():
        data=open(f,"rb").read();need(hashlib.sha256(data).hexdigest()==h,"QA_PIN_"+n)
        with open(qa+"/"+n,"xb") as o:o.write(data)
        os.chmod(qa+"/"+n,0o444)
    q=runpy.run_path(qa+"/qa_m02.py",run_name="qa_metadata_only")
    q["verify_freeze"]()
    run_id="m02-exclusive-"+secrets.token_hex(12);nonce=secrets.token_hex(32)
    fixture_sha=q["sha"](q["fixture"](run_id,nonce)["LOT-A"])
    # Scoped approval of this synthetic experiment under explicit OWNER resource/re-evaluation order.
    # Actual isolation/runtime pins are mandatory before collector invocation, not presumed by references.
    admission={"identity":q["IDENTITY"],"run_id":run_id,"nonce":nonce,"hermes_root":"/input/source","scratch":"/scratch","approved":True,
      "evidence":{"bootstrap":"M02 dedicated native source/Python pins rechecked inside this unit before invocation",
      "runtime":"M02 pinned weights/runtime/health/alias mandatory in same unit before invocation",
      "isolation":"M02 same unit canary before invocation; meminfo bind proof a3a8ca19723348adf26d74c7a18ef6591194de32",
      "cost":"OWNER 0 EUR; local existing exact weights and runtime; no egress or purchase",
      "quant":"M01 cutover receipt 39f5a60e300f5edf0a9491a1c249b3e5e3e69057; preflight verifies disabled and inactive",
      "capture":"original verifier exact; collector path-only revision d418071ca07d9e6602d748f0adbe4b941fbedcaf SHA256 b54d5e93417fe7fb57e98bd01122eedfc9687766fd92c76be4fc80ffb60e093f"}}
    b=q["dump"](admission).encode();admission_sha=q["sha"](b)
    for n,data in (("admission.json",b),("admission.sha256",(admission_sha+"\n").encode())):
        with open(qa+"/"+n,"xb") as o:o.write(data)
        os.chmod(qa+"/"+n,0o444)
    with open(evidence+"/qa-admission.json","xb") as o:o.write(b)
    with open(evidence+"/qa-detached.json","x") as o:json.dump({"run_id":run_id,"fixture_sha256":fixture_sha,"admission_sha256":admission_sha},o)
    print("QA_DETACHED",run_id,fixture_sha,admission_sha,flush=True)
    with open(root+"/fixture/host-meminfo","xb"):pass
    os.chmod(root+"/fixture/host-meminfo",0o444)
    print("APP_PRIVATE_DESTINATION",scratch,flush=True)
    props={
        "User":"994","Group":str(gid),"SupplementaryGroups":"","RootDirectory":root,
        "WorkingDirectory":"/scratch","MountAPIVFS":"yes",
        "BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share /proc/meminfo:/fixture/host-meminfo "+" ".join(a+":"+b for a,b in bindings),
        "BindPaths":scratch+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch",
        "PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes",
        "ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict",
        "ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes",
        "NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"",
        "RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes",
        "RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6",
        "MemoryMax":"9216M","MemorySwapMax":"0","TasksMax":"24",
        "LimitNOFILE":"128","LimitCORE":"0","LimitFSIZE":"128M",
        "RuntimeMaxSec":"1260s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"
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
        deadline=time.monotonic()+1290;minmem=available();guard=False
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
        if rc==0 and not any('"verdict": "CONFORME_CAS_A_REVOIR"' in l for l in captured.splitlines()):
            print("BLOCK_DEV_POSITIVE_MARKER_MISSING",flush=True);rc=55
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
            if scratch is not None and evidence is not None:
                for n in ("m02-proof.events.jsonl","m02-proof.callbacks.jsonl","m02-proof.bundle.json"):
                    try:fd=os.open(scratch+"/"+n,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
                    except FileNotFoundError:continue
                    with os.fdopen(fd,"rb") as f:
                        st=os.fstat(f.fileno());need(stat.S_ISREG(st.st_mode) and st.st_uid==994 and st.st_nlink==1 and st.st_size<=8*1024*1024,"UNSAFE_QA_ARTIFACT")
                        data=f.read(8*1024*1024+1);need(len(data)==st.st_size,"QA_ARTIFACT_CHANGED")
                    with open(evidence+"/"+n,"xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
                    print("QA_ARTIFACT_PRESERVED",n,len(data),hashlib.sha256(data).hexdigest(),flush=True)
                bundle=evidence+"/m02-proof.bundle.json"
                if os.path.isfile(bundle):
                    detached=json.load(open(evidence+"/qa-detached.json"));sha=hashlib.sha256(open(bundle,"rb").read()).hexdigest()
                    check=call(["/usr/bin/python3","-I","-B","/home/ubuntu/jarvis-m02-qa-original-4m7xcc03/qa_m02.py",bundle,"--mode","real","--case","tools:proof","--expected-sha256",sha,"--expected-run",detached["run_id"],"--expected-fixture-sha256",detached["fixture_sha256"]],timeout=15)
                    print("QA_ORIGINAL_VERIFIER_EXIT",check.returncode,check.stdout,flush=True)
                    if check.returncode!=0:rc=56
                elif rc==0:rc=56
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
