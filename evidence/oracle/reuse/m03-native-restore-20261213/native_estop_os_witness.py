"""DEV only: exact native ESTOP + Linux UID and process-group witness.
No Oracle, network, model, scheduler, live board, or production permission changes.
The two file-safety path resolvers and translation are explicit fixture adapters.
Run in disposable Linux container as root with the preexisting nobody account.
"""
import hashlib
import importlib.util
import json
import logging
import os
import pathlib
import pwd
import signal
import subprocess
import sys
import tempfile
import time
import types

PIN = "5179ae257d166ec48d94a2d5334fa4ec3618f7a3"


def need(ok, label):
    if not ok:
        raise AssertionError(label)


def load_native(source, home, fleet):
    data = pathlib.Path(source).read_bytes()
    digest = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    need(digest == PIN, "SOURCE_PIN")
    package = types.ModuleType("agent")
    package.__path__ = []
    fs = types.ModuleType("agent.file_safety")
    fs._hermes_home_path = lambda: pathlib.Path(home)
    fs._hermes_root_path = lambda: pathlib.Path(fleet)
    i18n = types.ModuleType("agent.i18n")
    i18n.t = lambda key, **kw: key
    sys.modules.update({"agent": package, "agent.file_safety": fs, "agent.i18n": i18n})
    spec = importlib.util.spec_from_file_location("native_estop", source)
    native = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(native)
    return native


def worker(source, home, fleet, mode):
    native = load_native(source, home, fleet)
    if mode == "local":
        native.engage("worker local fixture")
        need(native.is_engaged(), "LOCAL_PAUSE")
        need(native.disengage() and not native.is_engaged(), "SAME_UID_RESUME")
        print("RED_SAME_UID_CAN_REMOVE_LOCAL_SENTINEL", flush=True)
    elif mode == "probe":
        print(json.dumps({"engaged": native.is_engaged(), "paused": native.check_paused("fixture", logging.getLogger("fixture"))}), flush=True)
    elif mode == "attempt_resume":
        native.engage("local fixture while fleet stopped")
        reply = native.pause_command("off")
        need(reply == "gateway.pause.resumed" and native.is_engaged(), "EXPECTED_PARTIAL_RESUME_MISMATCH")
        need(not (pathlib.Path(home) / "ESTOP").exists(), "LOCAL_SENTINEL_NOT_REMOVED")
        need((pathlib.Path(fleet) / "ESTOP").exists(), "FLEET_SENTINEL_REMOVED")
        try:
            (pathlib.Path(fleet) / "ESTOP").write_text("worker overwrite")
        except PermissionError:
            pass
        else:
            raise AssertionError("WORKER_CAN_OVERWRITE_FLEET_STOP")
        print("RED_NATIVE_RESUME_REPLY_WITH_FLEET_STOP_STILL_ENGAGED", flush=True)
        print("PASS_PROTECTED_FLEET_SENTINEL_WORKER_CANNOT_DELETE_OR_OVERWRITE", flush=True)
    elif mode == "active":
        need(not native.check_paused("fixture", logging.getLogger("fixture")), "UNEXPECTED_INITIAL_PAUSE")
        # An already admitted worker and its child do not poll ESTOP, like native pause semantics.
        child = subprocess.Popen([sys.executable, "-I", "-B", "-c", "import time; time.sleep(20)"], env={"PATH":"/usr/bin:/bin"})
        def stop(signum, frame):
            child.wait(timeout=3)
            raise SystemExit(128 + signum)
        signal.signal(signal.SIGTERM, stop)
        try:
            (pathlib.Path(home) / "child.pid").write_text(str(child.pid))
            for i in range(200):
                with (pathlib.Path(home) / "heartbeat").open("a") as out:
                    out.write("tick\n")
                time.sleep(0.05)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=3)
    else:
        raise AssertionError("unknown fixture mode")


def main(source):
    need(os.getuid() == 0 and sys.platform == "linux", "CONTAINER_ROOT_REQUIRED")
    nobody = pwd.getpwnam("nobody")
    script = str(pathlib.Path(__file__).resolve())
    source = str(pathlib.Path(source).resolve())
    print("NATIVE_SOURCE_BLOB", PIN, "PYTHON", sys.version.split()[0], "UID", os.getuid(), "WORKER_UID", nobody.pw_uid, flush=True)
    with tempfile.TemporaryDirectory(prefix="m03-estop-uid-") as temp:
        root = pathlib.Path(temp)
        root.chmod(0o755)
        fleet, home, peer = (root / n for n in ("fleet", "profile", "peer"))
        for path in (fleet, home, peer):
            path.mkdir(mode=0o755)
        for path in (home, peer):
            os.chown(path, nobody.pw_uid, nobody.pw_gid)
        def argv(profile, mode):
            return [sys.executable, "-I", "-B", script, "worker", source, str(profile), str(fleet), mode]
        low = dict(user=nobody.pw_uid, group=nobody.pw_gid, extra_groups=[], env={"PATH":"/usr/bin:/bin", "LANG":"C"}, cwd=root)
        def run(profile, mode):
            p = subprocess.run(argv(profile, mode), **low, capture_output=True, text=True, timeout=5)
            need(p.returncode == 0, "WORKER_EXIT_" + str(p.returncode) + " " + p.stderr)
            return p.stdout.strip()
        print(run(home, "local"), flush=True)
        native = load_native(source, fleet, fleet)
        need(not native.is_engaged(), "INITIAL_CLEAR")
        active = subprocess.Popen(argv(home, "active"), **low, start_new_session=True)
        child_pid = None
        try:
            deadline = time.monotonic() + 5
            heartbeat = home / "heartbeat"
            while not (heartbeat.exists() and (home / "child.pid").exists()):
                need(time.monotonic() < deadline and active.poll() is None, "ACTIVE_NOT_READY")
                time.sleep(0.025)
            child_pid = int((home / "child.pid").read_text())
            need(os.getpgid(active.pid) == active.pid and os.getpgid(child_pid) == active.pid, "GROUP_IDENTITY")
            sentinel = native.engage("fixture root-owned stop")
            need(sentinel.stat().st_uid == 0, "ROOT_OWNERSHIP")
            sentinel.chmod(0o644)
            content = sentinel.read_bytes()
            before = heartbeat.stat().st_size
            time.sleep(0.2)
            need(active.poll() is None and heartbeat.stat().st_size > before, "EXPECTED_NATIVE_PAUSE_INFLIGHT_NOT_OBSERVED")
            print("RED_NATIVE_PAUSE_DOES_NOT_STOP_ALREADY_ADMITTED_PROCESS", flush=True)
            print(run(home, "attempt_resume"), flush=True)
            need(sentinel.read_bytes() == content, "FLEET_SENTINEL_MUTATED")
            for profile in (home, peer):
                need(json.loads(run(profile, "probe")) == {"engaged":True,"paused":True}, "FRESH_PROCESS_ADMISSION_NOT_PAUSED")
            print("PASS_FLEET_STOP_FRESH_PROCESSES_2_OF_2", flush=True)
            # External controller, not the model or the native pause reply, stops only its own group.
            need(active.poll() is None and os.getpgid(active.pid) == active.pid, "GROUP_BEFORE_STOP")
            os.killpg(active.pid, signal.SIGTERM)
            rc = active.wait(timeout=5)
            need(rc == 128 + signal.SIGTERM, "HARD_STOP_WORKER_RC " + str(rc))
            need(not pathlib.Path(f"/proc/{active.pid}").exists() and not pathlib.Path(f"/proc/{child_pid}").exists(), "GROUP_NOT_GONE")
            after = heartbeat.read_bytes()
            time.sleep(0.2)
            need(heartbeat.read_bytes() == after and native.is_engaged(), "POST_STOP_EFFECT_OR_SENTINEL_CHANGED")
            print("PASS_CONTROLLER_STOPS_OWN_PROCESS_GROUP", active.pid, child_pid, "EXIT", rc, flush=True)
            need(json.loads(run(peer, "probe"))["paused"], "RESTART_PREMATURELY_ALLOWED")
            need(native.disengage() and not native.is_engaged(), "CONTROLLER_RESUME_FAILED")
            need(json.loads(run(peer, "probe")) == {"engaged":False,"paused":False}, "EXPLICIT_RESUME_NOT_VISIBLE")
            print("PASS_EXPLICIT_CONTROLLER_RESUME_AFTER_QUIESCENCE", flush=True)
        finally:
            if active.poll() is None:
                os.killpg(active.pid, signal.SIGTERM)
                active.wait(timeout=5)
    need(not root.exists(), "SCRATCH_NOT_REMOVED")
    print("PASS_SCOPE_M03_NATIVE_ESTOP_LINUX_UID_PROCESS_GROUP_DEV_ONLY", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "worker":
        worker(*sys.argv[2:])
    else:
        main(sys.argv[1])
