"""M04 DEV: actual local UID boundary around exact GhReadOnlyGet.
Synthetic random credential only; no real gh, network, systemd service or model.
Run in disposable Linux container with setpriv and existing numeric UIDs.
"""
import hashlib
import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

CONTROLLER_UID = 65534
WORKER_UID = 65533
SET = "/usr/bin/setpriv"
PYTHON = "/usr/bin/python3"
ENV = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}

def dropped(uid, *argv):
    return [SET, f"--reuid={uid}", f"--regid={uid}", "--clear-groups", "--no-new-privs", *argv]

def private_file(path, data):
    path.write_bytes(data)
    path.chmod(0o600)
    os.chown(path, CONTROLLER_UID, CONTROLLER_UID)

CONTROLLER = '''import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from jarvis.github_document import GhReadOnlyGet
from jarvis.core import Refusal
home = Path(sys.argv[1])
assert os.getuid() == 65534 and os.getgid() == 65534 and os.getgroups() == []
assert "GH_TOKEN" not in os.environ and "GITHUB_TOKEN" not in os.environ
secret = sys.stdin.buffer.read(4097).decode("ascii")
assert secret.startswith("M04_SYNTHETIC_") and 0 < len(secret) < 4096
get = GhReadOnlyGet("fixture/project", sys.argv[2], home, secret, max_calls=1,
                    wall_seconds=20, timeout=15, is_running=lambda: (home/"guard").read_bytes() == b"1")
try:
    row = get("repos/fixture/project/git/ref/heads/main")
    assert row == {"synthetic": True}
    print("CONTROLLER_NOMINAL")
except Refusal as exc:
    assert str(exc) == "GH_CONTROLLER_REVOKED"
    print("CONTROLLER_REVOKED_NO_RESULT")
'''

GH_DOUBLE = '''#!/usr/bin/python3 -I
import hashlib, json, os, sys, time
from pathlib import Path
assert os.getuid() == 65534 and os.getgid() == 65534 and os.getgroups() == []
assert sys.argv[1:] == ["api", "--hostname", "github.com", "--method", "GET", "--header", "Accept: application/vnd.github+json", "--header", "X-GitHub-Api-Version: 2022-11-28", "repos/fixture/project/git/ref/heads/main"]
secret = os.environ["GH_TOKEN"]
home = Path(os.environ["HOME"])
assert hashlib.sha256(secret.encode()).hexdigest() == (home/"digest").read_text()
assert secret not in " ".join(sys.argv) and "GITHUB_TOKEN" not in os.environ
ready = home/"ready"
ready.write_text(str(os.getpid())); ready.chmod(0o600)
end = time.monotonic() + 12
while not (home/"release").exists():
    if time.monotonic() >= end: raise RuntimeError("FIXTURE_TIMEOUT")
    time.sleep(.02)
print(json.dumps({"synthetic": True}))
'''

WORKER = '''import json, os, sys
from pathlib import Path
assert os.getuid() == 65533 and os.getgid() == 65533 and os.getgroups() == []
assert "GH_TOKEN" not in os.environ and "GITHUB_TOKEN" not in os.environ
assert not any("M04_SYNTHETIC_" in v for v in [*sys.argv, *os.environ.values()])
home = Path(sys.argv[1]); controller = int(sys.argv[2]); gh = int(sys.argv[3])
def denied(path, mode):
    try:
        with open(path, mode) as f:
            if mode == "rb": data = f.read(65536); assert b"M04_SYNTHETIC_" not in data
        return False
    except (PermissionError, FileNotFoundError):
        return True
checks = {"private_digest": denied(home/"digest", "rb"),
          "private_guard_read": denied(home/"guard", "rb"),
          "private_guard_write": denied(home/"guard", "r+b"),
          "controller_environ": denied(f"/proc/{controller}/environ", "rb"),
          "gh_environ": denied(f"/proc/{gh}/environ", "rb")}
for role, pid in [("controller",controller),("gh",gh)]:
    try:
        data = Path(f"/proc/{pid}/cmdline").read_bytes()
        checks[role+"_argv_no_secret"] = b"M04_SYNTHETIC_" not in data
    except (PermissionError, FileNotFoundError):
        checks[role+"_argv_no_secret"] = True
assert all(checks.values()), "ISOLATION_REFUSED"
print(json.dumps(checks,sort_keys=True))
'''

def run_case(root, stop):
    home = root / ("stop" if stop else "nominal")
    home.mkdir(mode=0o700)
    os.chown(home, CONTROLLER_UID, CONTROLLER_UID)
    (home / "gh").mkdir(mode=0o700)
    os.chown(home / "gh", CONTROLLER_UID, CONTROLLER_UID)
    sentinel = ("M04_SYNTHETIC_" + secrets.token_hex(24)).encode()
    private_file(home / "digest", hashlib.sha256(sentinel).hexdigest().encode())
    private_file(home / "guard", b"1")
    p = subprocess.Popen(dropped(CONTROLLER_UID, PYTHON, "-I", "-B", str(root/"code/controller.py"), str(home), str(root/"code/fixture-gh")),
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV)
    gh_pid = None
    try:
        p.stdin.write(sentinel); p.stdin.close(); p.stdin = None
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            if p.poll() is not None: raise RuntimeError("CONTROLLER_EARLY_EXIT")
            if (home/"ready").exists():
                value = (home/"ready").read_text().strip()
                if value.isdigit(): gh_pid = int(value); break
            time.sleep(.02)
        assert gh_pid is not None and gh_pid != p.pid
        os.kill(gh_pid, 0)
        # Check the real kernel ownership of the live child and controller.
        assert Path(f"/proc/{p.pid}").stat().st_uid == CONTROLLER_UID
        assert Path(f"/proc/{gh_pid}").stat().st_uid == CONTROLLER_UID
        q = subprocess.run(dropped(WORKER_UID, PYTHON, "-I", "-B", str(root/"code/worker.py"), str(home), str(p.pid), str(gh_pid)),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=ENV, timeout=5)
        assert q.returncode == 0 and not q.stderr and sentinel not in q.stdout + q.stderr, "WORKER_PROBE_FAILED"
        checks = json.loads(q.stdout)
        assert len(checks) == 7 and all(checks.values())
        assert (home/"guard").read_bytes() == b"1"
        if stop:
            (home/"guard").write_bytes(b"0")
        else:
            private_file(home/"release", b"1")
        out, err = p.communicate(timeout=6)
        assert p.returncode == 0 and not err and sentinel not in out + err
        expected = b"CONTROLLER_REVOKED_NO_RESULT" if stop else b"CONTROLLER_NOMINAL"
        assert out.strip() == expected
        try:
            os.kill(gh_pid, 0)
            raise AssertionError("GH_CHILD_REMAINS")
        except ProcessLookupError:
            pass
        print("CASE", "STOP" if stop else "NOMINAL", "controller_uid", CONTROLLER_UID,
              "controller_pid", p.pid, "gh_pid", gh_pid, "worker_uid", WORKER_UID,
              "checks", json.dumps(checks, sort_keys=True), expected.decode(), "CHILD_GONE", flush=True)
    finally:
        if p.poll() is None:
            (home/"guard").write_bytes(b"0")
            try: p.communicate(timeout=3)
            except subprocess.TimeoutExpired: p.kill(); p.communicate()
        if gh_pid is not None:
            try: os.kill(gh_pid, 0)
            except ProcessLookupError: pass
            else:
                # Only this scratch fixture's already identified child.
                os.kill(gh_pid, 9)

if __name__ == "__main__":
    assert os.getuid() == 0 and Path(SET).is_file()
    with tempfile.TemporaryDirectory(prefix="m04-uid-credential-") as temp:
        root = Path(temp); root.chmod(0o711)
        code = root/"code"; code.mkdir(mode=0o755)
        shutil.copytree(Path(__file__).resolve().parent/"jarvis", code/"jarvis")
        for p in (code/"jarvis").rglob("*"):
            p.chmod(0o755 if p.is_dir() else 0o644)
        for name, data in [("controller.py", CONTROLLER), ("fixture-gh", GH_DOUBLE), ("worker.py", WORKER)]:
            p = code/name; p.write_text(data, encoding="utf-8"); p.chmod(0o755 if name == "fixture-gh" else 0o644)
        run_case(root, False)
        run_case(root, True)
    print("PASS_SCOPE_M04_LOCAL_UID_CREDENTIAL_BOUNDARY_SYNTHETIC_ONLY", flush=True)
