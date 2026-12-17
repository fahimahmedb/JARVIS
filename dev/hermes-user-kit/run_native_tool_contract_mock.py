import ctypes as C
import errno
import json
import os
from pathlib import Path
import socket
import sys
import tempfile

bench = Path(__file__).resolve().parent.parent
proof = Path(__file__).resolve().parent
assert os.geteuid() and os.stat(bench).st_mode & 0o077 == 0
home = Path(tempfile.mkdtemp(prefix="trace.", dir=proof))
profile = home / ".hermes"
profile.mkdir(mode=0o700)
(profile / "config.yaml").write_text("model:\n  streaming: false\ntools:\n  tool_search:\n    enabled: \"off\"\n", encoding="utf-8")
os.chdir(home)
os.umask(0o077)
os.environ.clear()
os.environ.update({"PATH": "/usr/bin:/bin", "HOME": str(home), "HERMES_HOME": str(profile),
                   "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1",
                   "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"})
sys.dont_write_bytecode = True
sys.path.insert(0, str(bench/"app"))
sys.path.insert(0, str(proof))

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
    assert ctx
    rc = 0x00050000 | errno.EPERM
    try:
        for name in (b"socket", b"socketpair"):
            sc = lib.seccomp_syscall_resolve_name(name)
            assert sc >= 0
            condition = ArgCmp(0, 1, socket.AF_UNIX, 0)
            assert lib.seccomp_rule_add_array(ctx, rc, sc, 1, C.byref(condition)) == 0
        sc = lib.seccomp_syscall_resolve_name(b"io_uring_setup")
        assert sc >= 0 and lib.seccomp_rule_add_array(ctx, rc, sc, 0, None) == 0
        assert lib.seccomp_load(ctx) == 0
    finally:
        lib.seccomp_release(ctx)
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except PermissionError:
        pass
    else:
        sock.close()
        raise RuntimeError("IP socket restriction did not take")


deny_non_local_sockets()
import httpx
from client_witness import BASE, MODEL, WitnessError
from hermes_tool_turn import run_tool_fixture
from run_agent import AIAgent
from tool_witness import NAME, TOOLSET, REFERENCE, ToolTurnWitness
from tools.registry import registry

def observed_real_hermes(mock_count, alternate_answer=None):
    calls = []
    def simulated_model(req):
        calls.append(json.loads(req.read()))
        final_content = None
        if len(calls) == 2:
            message = calls[-1]["messages"][-1]
            assert message["role"] == "tool" and message["tool_call_id"] == "call_local_fixture"
            final_content = json.loads(message["content"])["content"]
            if alternate_answer is not None:
                final_content = alternate_answer
        msg = {"role": "assistant", "content": final_content}
        if len(calls)==1:
            msg["tool_calls"] = [{"id":"call_local_fixture", "type":"function",
                                  "function":{"name":NAME, "arguments":json.dumps({"reference":REFERENCE})}}]
        return httpx.Response(200, json={"id":"its-a-test-double", "object":"chat.completion", "created":0,
            "model": MODEL, "choices":[{"index":0, "finish_reason":"tool_calls" if len(calls)==1 else "stop",
            "message":msg}], "usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}})
    witness = ToolTurnWitness(httpx.MockTransport(simulated_model), count=mock_count)
    answer = run_tool_fixture(AIAgent, registry, witness)
    assert registry.get_entry(NAME) is None and not registry.get_tool_names_for_toolset(TOOLSET)
    return dict(answer, mock_count=mock_count, fixture_registry_removed=True,
                mock_reply_derived_from_received_tool_message=True)
for x in (3, 8):
    result = observed_real_hermes(x)
    print(json.dumps({"actual_pinned_hermes": True, "mock_provider": True, "model_executed": False, "result":result}),flush=True)

try:
    observed_real_hermes(8, alternate_answer="VERIFIE=3 TEMOIN=00000000000000000000000000000000")
except WitnessError:
    assert registry.get_entry(NAME) is None and not registry.get_tool_names_for_toolset(TOOLSET)
    print(json.dumps({"actual_pinned_hermes": True, "mock_provider": True, "model_executed": False,
                      "prior_or_forged_result_rejected": True, "fixture_registry_removed": True}), flush=True)
else:
    raise RuntimeError("The negative control was incorrectly accepted")
