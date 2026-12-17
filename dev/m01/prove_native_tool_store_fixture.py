"""DEV only: task lease -> main Hermes loop on MockTransport -> bounded queue result.

No model process or socket endpoint; only one registered pure fixture function.
The receipt pertains only to a synthetic ticket on a fresh isolated Store.
"""
from __future__ import annotations

import ctypes as C
import errno
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

from jarvis.core import Store, Refusal, canonical, digest, observe
from jarvis.daemon import serve

BASE_DIR = Path(__file__).resolve().parent
PROJECT = "DevNativeToolQueue"
INPUT_NAME = "native-fixture-ticket.json"
MARKER = "JARVIS-M01-NATIVE-MOCK-QUEUE/1"
INPUT_BYTES = canonical({"scope": "local DEV custody", "model": False, "native_provider_mock": True}).encode()
EXPECTED = hashlib.sha256(INPUT_BYTES).hexdigest()

def require(ok, msg):
    if not ok: raise RuntimeError(msg)

def checked(root):
    require(root.resolve() == root and root.parent == BASE_DIR
            and root.name.startswith("m01-native-queue-") and root.stat().st_uid == os.geteuid()
            and root.stat().st_mode & 0o077 == 0, "disposable private fixture required")
    require((root/"marker").read_text(encoding="ascii") == MARKER, "unexpected fixture marker")
    db, files = root/"proof.sqlite", root/"inputs"
    require(db.is_file() and not db.is_symlink() and files.is_dir() and not files.is_symlink(),
            "fixture store unavailable")
    return db, files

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
    require(bool(ctx), "could not initialize local socket policy")
    rc = 0x00050000 | errno.EPERM
    try:
        for name in (b"socket", b"socketpair"):
            sc = lib.seccomp_syscall_resolve_name(name)
            require(sc >= 0, "unknown socket syscall")
            condition = ArgCmp(0, 1, socket.AF_UNIX, 0)
            require(lib.seccomp_rule_add_array(ctx, rc, sc, 1, C.byref(condition)) == 0,
                    "could not forbid non-Unix sockets")
        sc = lib.seccomp_syscall_resolve_name(b"io_uring_setup")
        require(sc >= 0 and lib.seccomp_rule_add_array(ctx, rc, sc, 0, None) == 0,
                "could not forbid io_uring")
        require(lib.seccomp_load(ctx) == 0, "could not apply local socket policy")
    finally:
        lib.seccomp_release(ctx)
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    except PermissionError:
        pass
    else:
        sock.close()
        raise RuntimeError("IP socket restriction did not take")


def native_mock(case):
    import httpx
    from client_witness import MODEL, WitnessError
    from hermes_tool_turn import run_tool_fixture
    from run_agent import AIAgent
    from tool_witness import NAME, TOOLSET, REFERENCE, ToolTurnWitness
    from tools.registry import registry
    wire = 0
    forged_sent = False
    def backend(req):
        nonlocal wire, forged_sent
        wire += 1
        messages = json.loads(req.read())["messages"]
        if wire == 1:
            msg = {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call_dev_queue_mock", "type": "function",
                 "function": {"name": NAME, "arguments": json.dumps({"reference": REFERENCE})}}]}
        elif wire == 2:
            message = messages[-1]
            require(message["role"] == "tool" and message["tool_call_id"] == "call_dev_queue_mock",
                    "unexpected post-tool message")
            final = json.loads(message["content"])["content"]
            if case == "forged":
                final = "VERIFIE=3 TEMOIN=00000000000000000000000000000000"
                forged_sent = True
            msg = {"role": "assistant", "content": final}
        else:
            raise WitnessError("unexpected round")
        return httpx.Response(200, json={"id": "local-mock-dev-proof", "object": "chat.completion",
            "created": 0, "model": MODEL, "choices": [{"index": 0, "message": msg,
                "finish_reason": "tool_calls" if wire == 1 else "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})
    witness = ToolTurnWitness(httpx.MockTransport(backend), count=8)
    try:
        try:
            proof = run_tool_fixture(AIAgent, registry, witness)
        except WitnessError:
            require(case == "forged" and forged_sent and wire == 2, "native contract failed before the negative control")
            return {"status": "REFUSED_FORGED_TOOL_RESULT", "native_wire_calls": wire, "native_tool_calls": witness.calls}
        require(case in ("green", "midstop") and not forged_sent and wire == 2, "unexpected native proof")
        return {"status": "SYNTHETIC_CAUSAL_EXCHANGE", **proof}
    finally:
        require(registry.get_entry(NAME) is None and not registry.get_tool_names_for_toolset(TOOLSET),
                "fixture registration was not removed")

def producer(root):
    db, inputs = checked(root)
    with Store(db, inputs) as store:
        expected = store.submit(PROJECT, op="sha256", name=INPUT_NAME, expected=EXPECTED,
                    source_sha=EXPECTED, label="synthetic mock Hermes custody ticket", priority=1, capability="local")
    print(canonical(expected))

def worker(root, case, task, *, probe=None):
    db, files = checked(root)
    require(case in ("green", "forged", "stop", "midstop"), "unexpected case")
    require(os.geteuid() != 0, "test requires a non-root worker")
    home = root/"home"
    home.mkdir(mode=0o700)
    profile = home/".hermes"
    profile.mkdir(mode=0o700)
    (profile/"config.yaml").write_text('model:\n  streaming: false\ntools:\n  tool_search:\n    enabled: "off"\n', encoding="utf-8")
    os.umask(0o077)
    os.chdir(home)
    os.environ.clear()
    os.environ.update({"PATH": "/usr/bin:/bin", "HOME": str(home), "HERMES_HOME": str(profile),
                       "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1",
                       "HF_HUB_DISABLE_TELEMETRY": "1", "DO_NOT_TRACK": "1"})
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(BASE_DIR/"app"))
    deny_non_local_sockets()
    attempts = []
    def prepare(lease):
        require((lease["project"], lease["id"], lease["input"]) == (PROJECT, task, INPUT_NAME),
                "wrong lease reached the fixture")
        def callback():
            evidence = native_mock(case) if probe is None else probe(case, lease, home)
            attempts.append({"task_id": lease["id"], "generation": lease["generation"], **evidence})
            if evidence["status"] != "SYNTHETIC_CAUSAL_EXCHANGE":
                raise Refusal("NATIVE_TOOL_MOCK_EVIDENCE_REFUSED")
            if case == "midstop":
                # Separate database writer: STOP is committed after the pure fixture receipt,
                # before this attempt may finish. This is not a claim of cancellation mid-call.
                with Store(db, files) as operator:
                    operator.stop()
            return observe(files, lease["op"], lease["input"])
        return callback
    def step(store):
        outcome = store.run_once(owner="native-mock-dev-worker", _allowed_projects=(PROJECT,),
                                 _required_task_id=task, _prepare_claim=prepare)
        return {"execution": outcome, "admission": {"status": "DEV_SYNTHETIC"}}
    w = serve(db, files, 0.1, 1, 1, step=step)
    print(canonical({"worker": w, "native": attempts, "separate_session": os.getpid() == os.getsid(0)}))

def prove(case, *, entry=None):
    entry = __file__ if entry is None else str(Path(entry).resolve(strict=True))
    with tempfile.TemporaryDirectory(prefix="m01-native-queue-", dir=BASE_DIR) as name:
        d=Path(name).resolve()
        (d/"marker").write_text(MARKER, encoding="ascii")
        files=d/"inputs";files.mkdir(mode=0o700)
        (files/INPUT_NAME).write_bytes(INPUT_BYTES)
        db=d/"proof.sqlite"
        with Store(db,files,create=True):
            pass
        start = subprocess.run([sys.executable,"-B",entry,"--producer",str(d)], check=True,
                               capture_output=True,text=True,timeout=8)
        admitted=json.loads(start.stdout)
        require(admitted["status"]=="PENDING","fixture not queued")
        with Store(db,files) as s:
            if case=="stop": s.stop()
            require(not s.status()["receipts"], "fixture began before its producer exited")
        run = subprocess.run([sys.executable,"-B",entry,"--worker",str(d),case,admitted["task_id"]],
                             capture_output=True,text=True,timeout=24,stdin=subprocess.DEVNULL,start_new_session=True)
        if run.returncode:
            raise RuntimeError(run.stdout[-3500:] + run.stderr[-2500:])
        trace=json.loads(run.stdout.strip().splitlines()[-1])
        require(trace["separate_session"],"worker not detached")
        with Store(db,files) as s:
            final=s.status()
        row, = final["tasks"]
        receipts=final["receipts"]
        require(row["id"]==admitted["task_id"],"wrong final row")
        expected={"green":"DONE_VERIFIED","stop":"STOP","forged":"BLOCK","midstop":"STOP"}[case]
        require(trace["worker"]["last_result"]==expected,"unexpected service result")
        if case=="green":
            r,=receipts
            n,=trace["native"]
            require(n["task_id"]==r["task_id"]==row["id"] and n["generation"]==r["generation"]==row["generation"]
                    and r["generation"]==1 and json.loads(r["evidence"])["result"]==EXPECTED
                    and n["wire_calls"]==2 and n["tool_calls"]==1 and n["final_equals_tool_result"],
                    "result is not attached to the same lease and exact synthetic input")
        elif case=="stop":
            require(not receipts and not trace["native"] and row["attempts"]==0 and final["global_stop"],
                    "STOP failed to protect pre-effect state")
        elif case=="midstop":
            n,=trace["native"]
            require(not receipts and n["status"]=="SYNTHETIC_CAUSAL_EXCHANGE" and n["tool_calls"]==1
                    and row["attempts"]==1 and final["global_stop"] and row["status"]=="BLOCK"
                    and row["reason"]=="STOP_EFFECT_OUTCOME_UNKNOWN" and row["generation"]>n["generation"],
                    "result escaped after the in-flight STOP fence")
        else:
            n,=trace["native"]
            require(not receipts and n["status"]=="REFUSED_FORGED_TOOL_RESULT" and n["native_wire_calls"]==2
                    and n["native_tool_calls"]==1 and row["attempts"]==1, "forged result was not rejected cleanly")
        return {"case":case,"fixture_store_id":digest(d.name.encode()),"queue_task_id":row["id"],"worker_result":expected,"queue_attempts":row["attempts"],"final_row_status":row["status"],"final_row_reason":row["reason"],
                "receipts":len(receipts),"native":trace["native"],"producer_closed_before_worker":True,
                "separate_process_session":True,"model_used":False,"network_model_endpoint":False}

if __name__ == "__main__":
    if len(sys.argv)==1:
        res={"scope":"DEV actual Store, scheduler and Hermes; simulated provider only",
             "exact_ticket_sha256":EXPECTED,"results":[prove(s) for s in ("green","stop","midstop","forged")],
             "oracle_used":False, "service_installed":False,"real_mission":False}
        print(canonical(res))
    elif len(sys.argv)==3 and sys.argv[1]=="--producer":
        producer(Path(sys.argv[2]))
    elif len(sys.argv)==5 and sys.argv[1]=="--worker":
        worker(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    else:
        raise SystemExit("use without arguments for the DEV proof")
