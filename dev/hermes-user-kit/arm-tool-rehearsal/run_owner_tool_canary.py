"""Independent owner-approved Oracle tool canary, isolated pure memory handler only."""
import ctypes as C
import errno
import hashlib
import json
import os
from pathlib import Path
import signal
import socket
import stat
import subprocess
import sys
import time

def ensure(ok, text):
    if not ok: raise RuntimeError(text)

bench = Path(__file__).resolve().parent.parent
fixture = Path(__file__).resolve().parent
runtime = bench / "runtime/llama-b11742/llama-server"
model = Path(sys.argv[1]).resolve(strict=True)
app = bench / "app"
home = fixture / "home"
endpoint = fixture / "qwen.sock"
hermes_home = home / ".hermes"
ensure(len(sys.argv)==2 and os.geteuid()!=0 and
       stat.S_IMODE(bench.stat().st_mode)==stat.S_IMODE(fixture.stat().st_mode)==0o700 and
       bench.stat().st_uid==os.geteuid() and fixture.stat().st_uid==os.geteuid(), "non-admin private fixture required")
ensure(not endpoint.exists(), "socket already exists")
with (bench/"runtime.tar.gz").open("rb") as file:
    ensure(hashlib.file_digest(file,"sha256").hexdigest() ==
           "263700393b5a0f3547ca313ef6040c25482b569dc6aa387bf5a8ecb9949b159e","runtime archive changed")
home.mkdir(mode=0o700)
hermes_home.mkdir(mode=0o700)
(hermes_home/"config.yaml").write_text('model:\n  streaming: false\ntools:\n  tool_search:\n    enabled: "off"\nagent:\n  task_completion_guidance: false\n  parallel_tool_call_guidance: false\n  environment_probe: false\n', encoding="utf-8")
os.chdir(fixture)
os.umask(0o077)
os.nice(10)
os.environ.clear()
os.environ.update({"PATH":"/usr/bin:/bin","HOME":str(home),"HERMES_HOME":str(hermes_home),
                   "LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","HF_HUB_OFFLINE":"1",
                   "HF_HUB_DISABLE_TELEMETRY":"1","DO_NOT_TRACK":"1","HERMES_API_CALL_STALE_TIMEOUT":"185"})
sys.dont_write_bytecode=True

class ArgCmp(C.Structure):
    _fields_ = [("arg", C.c_uint), ("op", C.c_int),
                ("datum_a", C.c_uint64), ("datum_b", C.c_uint64)]

def deny_non_local_sockets():
    # An additive restriction inherited by the server, not a way to relax the host.
    lib = C.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [C.c_uint32]
    lib.seccomp_init.restype = C.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes = [C.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = C.c_int
    lib.seccomp_rule_add_array.argtypes = [C.c_void_p, C.c_uint32, C.c_int, C.c_uint, C.POINTER(ArgCmp)]
    lib.seccomp_load.argtypes = [C.c_void_p]
    lib.seccomp_release.argtypes = [C.c_void_p]
    ctx = lib.seccomp_init(0x7fff0000)
    ensure(bool(ctx), "could not initialize local socket policy")
    rc = 0x00050000 | errno.EPERM
    try:
        for name in (b"socket", b"socketpair"):
            sc = lib.seccomp_syscall_resolve_name(name)
            ensure(sc >= 0, "unknown socket syscall")
            condition = ArgCmp(0, 1, socket.AF_UNIX, 0)
            ensure(lib.seccomp_rule_add_array(ctx, rc, sc, 1, C.byref(condition)) == 0,
                   "could not forbid non-Unix sockets")
        sc = lib.seccomp_syscall_resolve_name(b"io_uring_setup")
        ensure(sc >= 0 and lib.seccomp_rule_add_array(ctx, rc, sc, 0, None) == 0, "could not forbid io_uring")
        ensure(lib.seccomp_load(ctx) == 0, "could not apply local socket policy")
    finally:
        lib.seccomp_release(ctx)
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except PermissionError:
        pass
    else:
        sock.close()
        raise RuntimeError("IP socket restriction did not take")


def terminated(_sig,_frame):
    raise TimeoutError("canary interrupted")

signal.signal(signal.SIGTERM,terminated)
deny_non_local_sockets()
sys.path.insert(0,str(app))
sys.path.insert(0,str(fixture))
import httpx
from client_witness import BASE, KEY, MODEL, uds_transport
from native_tool_evidence import observe_admitted_tool_cycle
from server_identity import LiveIdentity
from run_agent import AIAgent
from tools.registry import registry
from tool_witness import NAME, TOOLSET

# Do not reuse any earlier server. Only this process is supervised and stopped.
log_path=fixture/"server.tool.log"
with log_path.open("xb") as log:
    p=subprocess.Popen([str(runtime),"--model",str(model),"--host",str(endpoint),"--api-key",KEY,
                        "--offline","--alias",MODEL,"--jinja","--no-webui","--no-ui-mcp-proxy",
                        "--reasoning","off","--reasoning-budget","0","--ctx-size","4096","--threads","2",
                        "--threads-batch","2","--parallel","1","--n-gpu-layers","0","--no-warmup","--temp","0"],
                       stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,close_fds=True)
    evidence=None
    try:
        until=time.monotonic()+85
        while True:
            ensure(p.poll() is None,"pinned model server exited early")
            ensure(time.monotonic()<until,"pinned model never ready")
            if endpoint.exists():
                with httpx.Client(transport=uds_transport(endpoint),trust_env=False,timeout=1,headers={"Authorization":"Bearer "+KEY}) as conn:
                    try:
                        if conn.get(BASE.removesuffix("/v1")+"/health").status_code==200:
                            break
                    except httpx.TimeoutException:
                        pass
            time.sleep(0.5)
        identity=LiveIdentity.from_running(p,runtime,model,endpoint)
        print("PINNED MODEL READY: server associated with its private Unix socket, binary and model",flush=True)
        evidence=observe_admitted_tool_cycle(p,identity,AIAgent,registry,log_path)
        ensure(registry.get_entry(NAME) is None and not registry.get_tool_names_for_toolset(TOOLSET),
               "native registry was not cleaned")
    finally:
        if p.poll() is None:
            p.terminate()
            try: p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=5)
        if endpoint.is_socket():
            endpoint.unlink()
        ensure(p.poll() is not None and not endpoint.exists(),"fixture did not stop cleanly")
        print("OWN FIXTURE STOPPED",flush=True)
if evidence is not None:
    print(json.dumps({"tool_canary":"PASS","native_actual_hermes":True,"model_used":True,"non_admin":True,
                      "external_ip_sockets_blocked":True,"process_terminated":True,"socket_removed":True,
                      "restoration_or_production_validated":False,"proof":evidence},sort_keys=True),flush=True)
