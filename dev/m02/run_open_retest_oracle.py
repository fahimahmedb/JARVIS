"""Disposable corrected open-case bootstrap, based on the proven AMARRE envelope.

--preflight reads only the staged public pins and fictional input, no inference.
--execute is for one separately admitted open retest, not an approval mechanism.
"""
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


def fixture_input(fixture):
    source = fixture / "open-retest-input.synthetic.json"
    ensure(source.is_file() and not source.is_symlink() and 0 < source.stat().st_size <= 8192,
           "unexpected synthetic input file")
    return source.read_bytes()


def fixture_pins(fixture):
    from open_retest_decision import public_pins
    file = fixture / "open-retest-public-pins.json"
    ensure(file.is_file() and not file.is_symlink() and 0 < file.stat().st_size <= 2048,
           "unexpected public pin file")
    return public_pins(file.read_bytes())


def preflight(fixture, *, input_bytes=None, pins=None):
    from open_retest_decision import frozen_open
    from sable_decision import WATCHDOG_SECONDS, WIRE_SECONDS, HERMES_BUDGET_SECONDS, SUPERVISOR_SECONDS, MAX_OUTPUT_TOKENS
    raw = fixture_input(fixture) if input_bytes is None else input_bytes
    pins = fixture_pins(fixture) if pins is None else pins
    prompt, facts = frozen_open(raw, pins)
    ensure((WATCHDOG_SECONDS, WIRE_SECONDS, HERMES_BUDGET_SECONDS, SUPERVISOR_SECONDS, MAX_OUTPUT_TOKENS)
           == (295, 195, 660, 760, 192), "runtime envelope changed")
    print("OPEN_RETEST_PREFLIGHT " + json.dumps({
        "input_sha256": hashlib.sha256(raw).hexdigest(),
        "composed_prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
        "packet_sha256": hashlib.sha256(facts.encode("utf-8")).hexdigest(),
        "packet_chars": len(facts),
        "watchdog_seconds": WATCHDOG_SECONDS, "wire_socket_seconds": WIRE_SECONDS,
        "episode_seconds": HERMES_BUDGET_SECONDS, "supervisor_seconds": SUPERVISOR_SECONDS,
        "max_output_tokens": MAX_OUTPUT_TOKENS, "model_requests_in_preflight": 0,
        "preflight_confers_no_admission": True
    }, sort_keys=True), flush=True)
    return 0


def main(argv):
    fixture = Path(__file__).resolve().parent
    if argv == ["--preflight"]:
        return preflight(fixture)
    ensure(len(argv) == 2 and argv[0] == "--execute", "use --preflight or an independently admitted --execute MODEL")
    bench = fixture.parent
    runtime = bench / "runtime/llama-b11742/llama-server"
    model = Path(argv[1]).resolve(strict=True)
    app = bench / "app"
    home = fixture / "home"
    endpoint = fixture / "qwen.sock"
    hermes_home = home / ".hermes"
    ensure(os.geteuid()!=0 and
           stat.S_IMODE(bench.stat().st_mode)==stat.S_IMODE(fixture.stat().st_mode)==0o700 and
           bench.stat().st_uid==os.geteuid() and fixture.stat().st_uid==os.geteuid(), "non-admin private fixture required")
    ensure(not endpoint.exists(), "socket already exists")
    # Only the pre-staged pinned fictional fixture is loaded by the supervisor.
    # The registered tool itself reads no file.
    input_bytes = fixture_input(fixture)
    pins = fixture_pins(fixture)
    preflight(fixture, input_bytes=input_bytes, pins=pins)
    for resource, expected in (
        (runtime, "db0065415c8070162481907f9dee78add499556a1c8caa04054cffa040ed1b61"),
        (model, "217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14"),
    ):
        ensure(resource.is_file() and not resource.is_symlink(), "resource is not a pinned regular file")
        with resource.open("rb") as file:
            ensure(hashlib.file_digest(file, "sha256").hexdigest() == expected, "model or runtime pin changed")
    capture_path = fixture / "open-retest-capture.json"
    ensure(not capture_path.exists() and not capture_path.is_symlink(), "capture output already exists")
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
                       "HF_HUB_DISABLE_TELEMETRY":"1","DO_NOT_TRACK":"1","HERMES_API_CALL_STALE_TIMEOUT":"295"})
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
    from open_retest_decision import _NAME as NAME, _TOOLSET as TOOLSET, capture_open_retest
    from server_identity import LiveIdentity
    from run_agent import AIAgent
    from tools.registry import registry

    # Do not reuse any earlier server. Only this process is supervised and stopped.
    log_path=fixture/"server.open-retest.log"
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
            evidence=capture_open_retest(p,identity,AIAgent,registry,log_path,input_bytes,pins)
            output_bytes = (json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")
            with capture_path.open("xb") as captured:
                captured.write(output_bytes)
                captured.flush()
                os.fsync(captured.fileno())
            print("OPEN_RETEST_CAPTURE_FROZEN " + hashlib.sha256(output_bytes).hexdigest(), flush=True)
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
        successful_capture = evidence.get("outcome") == "ATTESTED_OUTPUT_NOT_SCORED"
        print("OPEN_RETEST_TERMINAL " + json.dumps({
            "observation": evidence.get("outcome"), "process_terminated": True, "socket_removed": True,
            "non_admin": True, "external_ip_sockets_blocked": True, "score": None, "authority_granted": False
        }, sort_keys=True), flush=True)
        return 0 if successful_capture else 65
    return 66


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
