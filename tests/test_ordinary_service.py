"""Independent processes over disposable file-backed state; no system unit is started."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

DEPLOY = Path(__file__).resolve().parents[1] / "deploy" / "ordinary"
spec = importlib.util.spec_from_file_location("builder", DEPLOY / "build_package.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
PYTHON = sys.executable


class OrdinaryServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="ordinary-test-")
        self.addCleanup(self.temp.cleanup)
        home = Path(self.temp.name).resolve()
        staging = home / "package"
        builder.stage(staging)
        self.release = staging / builder.DATA_NAME
        self.entry = self.release / "ordinary.py"
        self.state = home / "state"
        self.state.mkdir(mode=0o700)
        self.first = self.runcli("init")
        self.assertEqual(self.first["status"], "INITIALIZED")
        self.assertEqual(self.runcli("wake")["status"], "DONE_VERIFIED")
        self.assertEqual(self.runcli("receipt", self.first["installation_check_id"])["status"], "DONE_VERIFIED")

    def cmd(self, *args):
        return [PYTHON, "-IBS", str(self.entry), "--state", str(self.state), *args]

    def runcli(self, *args, exitcode=0):
        proc = subprocess.run(self.cmd(*args), capture_output=True, check=False, text=True, timeout=18)
        self.assertEqual(proc.returncode, exitcode, (args, proc.stdout, proc.stderr))
        return json.loads(proc.stdout)

    def inputs(self, name, data):
        p = self.state / "inputs" / name
        p.write_bytes(data)
        p.chmod(0o600)
        return hashlib.sha256(data).hexdigest()

    def queue(self, name, data=b"a\nb\n", n="2"):
        sha = self.inputs(name, data)
        return self.runcli("submit", "line_count", name, sha, n)["task_id"], sha

    def raw(self, payload, *params):
        return subprocess.run([PYTHON, "-IBS", "-c", payload, str(self.release), str(self.state), *params],
                              check=True, text=True, capture_output=True, timeout=14)

    def test_from_disconnected_producer_to_new_worker_and_consumer(self):
        sha = self.inputs("objective.txt", b"first actionable line\nsecond result\n")
        producer = subprocess.Popen(self.cmd("submit", "line_count", "objective.txt", sha, "2"),
                                    start_new_session=True, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True)
        a, b = producer.communicate(timeout=10)
        self.assertEqual(producer.returncode, 0, (a, b))
        ident = json.loads(a)["task_id"]
        self.assertEqual(self.runcli("wake")["task_id"], ident)
        verified = self.runcli("receipt", ident)
        self.assertEqual((verified["status"], verified["receipt"]["result"], verified["receipt"]["source_sha256"]),
                         ("DONE_VERIFIED", 2, sha))
        self.assertEqual(self.runcli("wake")["status"], "IDLE")
        self.assertEqual(self.runcli("submit", "line_count", "objective.txt", sha, "2")["status"], "NO_CHANGE_REQUIRED")
        stable = ("status", "task_id", "generation", "receipt", "reason")
        again = self.runcli("receipt", ident)
        self.assertEqual({k: again[k] for k in stable}, {k: verified[k] for k in stable})
        self.assertEqual(self.runcli("status")["counts"]["DONE_VERIFIED"], 2)

    def test_after_process_kill_wait_for_lease_then_one_receipt(self):
        ident, _ = self.queue("interrupted.txt")
        fault = """
import json,sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from core import Store
p=Path(sys.argv[2])
with Store(p/'queue.sqlite',p/'inputs') as q:
    lease=q.claim('isolated-fault', seconds=2, available=('local',), allowed_projects=('jarvis-ordinary-local',))
print(json.dumps(lease),flush=True)
time.sleep(20)
"""
        proc = subprocess.Popen([PYTHON, "-IBS", "-c", fault, str(self.release), str(self.state)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        try:
            lease = json.loads(proc.stdout.readline())
            self.assertEqual(lease["id"], ident)
            proc.send_signal(signal.SIGKILL)
            self.assertEqual(proc.wait(timeout=5), -signal.SIGKILL)
            self.assertEqual(self.runcli("wake")["status"], "LEASE_WAIT")
            self.assertIsNone(self.runcli("receipt", ident)["receipt"])
            time.sleep(max(0, lease["lease_until"] - time.time()) + 0.06)
            result = self.runcli("wake")
            self.assertEqual((result["status"], result["task_id"], result["attempt"]), ("DONE_VERIFIED", ident, 2))
            self.assertEqual(self.runcli("wake")["status"], "IDLE")
            self.assertEqual(self.runcli("receipt", ident)["generation"], lease["generation"] + 1)
            self.assertEqual(self.runcli("status")["counts"]["DONE_VERIFIED"], 2)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
            proc.stdout.close()
            proc.stderr.close()

    def test_durable_stop_survives_worker_replacement_and_reinstall_check(self):
        ident, sha = self.queue("stopped.txt")
        self.assertEqual(self.runcli("stop")["status"], "STOP")
        self.assertEqual(self.runcli("init")["status"], "INITIALIZED_ALREADY")
        self.assertEqual(self.runcli("wake")["status"], "STOP")
        self.assertTrue(self.runcli("status")["global_stop"])
        self.assertEqual(self.runcli("submit", "line_count", "stopped.txt", sha, "2", exitcode=2)["reason"], "GLOBAL_STOP")
        before = self.runcli("receipt", ident)
        self.assertEqual((before["status"], before["generation"], before["receipt"]), ("PENDING", 0, None))
        self.assertEqual(self.runcli("resume")["status"], "RESUME")
        self.assertEqual(self.runcli("wake")["task_id"], ident)

    def test_stop_fences_the_old_generation_even_after_resume(self):
        ident, _ = self.queue("midflight.txt")
        take = """
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from core import Store
p=Path(sys.argv[2])
with Store(p/'queue.sqlite',p/'inputs') as q:
 print(json.dumps(q.claim('old-worker', seconds=35, available=('local',), allowed_projects=('jarvis-ordinary-local',))))
"""
        lease = json.loads(self.raw(take).stdout)
        self.assertEqual(lease["id"], ident)
        self.runcli("stop")
        self.runcli("resume")
        attempt = """
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from core import Store, observe, Refusal
p=Path(sys.argv[2])
lease=json.loads(sys.argv[3])
with Store(p/'queue.sqlite',p/'inputs') as q:
 try:q.finish(lease,observe(p/'inputs',lease['op'],lease['input']))
 except Refusal as e: print(e)
"""
        self.assertEqual(self.raw(attempt, json.dumps(lease)).stdout.strip(), "STALE_OR_STOPPED_LEASE")
        self.assertEqual(self.runcli("receipt", ident)["status"], "PENDING")
        self.assertGreater(self.runcli("wake")["generation"], lease["generation"])

    def test_simultaneous_ticks_never_publish_two_receipts(self):
        ident, _ = self.queue("concurrent.txt")
        workers = [subprocess.Popen(self.cmd("wake"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                   for _ in range(3)]
        outcomes = []
        for worker in workers:
            stdout, stderr = worker.communicate(timeout=18)
            self.assertEqual(worker.returncode, 0, (stdout, stderr))
            outcomes.append(json.loads(stdout)["status"])
        self.assertEqual(outcomes.count("DONE_VERIFIED"), 1)
        self.assertEqual(self.runcli("receipt", ident)["status"], "DONE_VERIFIED")
        self.assertEqual(self.runcli("status")["counts"]["DONE_VERIFIED"], 2)

    def test_replacement_source_or_wrong_expectation_cannot_pass(self):
        i, _ = self.queue("changed.txt")
        self.inputs("changed.txt", b"replacement\n")
        self.assertEqual(self.runcli("wake", exitcode=2)["reason"], "SOURCE_HASH_MISMATCH")
        self.assertIsNone(self.runcli("receipt", i)["receipt"])
        j, _ = self.queue("bad-expectation.txt", n="3")
        self.assertEqual(self.runcli("wake", exitcode=2)["reason"], "EXPECTED_RESULT_MISMATCH")
        self.assertIsNone(self.runcli("receipt", j)["receipt"])

    def test_unadmitted_symlink_permissions_and_capability_are_closed(self):
        ident, sha = self.queue("formerly-private.txt")
        (self.state / "inputs" / "formerly-private.txt").chmod(0o644)
        self.assertEqual(self.runcli("wake", exitcode=2)["reason"], "INPUT_NOT_ADMITTED")
        self.assertIsNone(self.runcli("receipt", ident)["receipt"])
        (self.state / "inputs" / "link.txt").symlink_to(self.state / "inputs" / "formerly-private.txt")
        self.assertEqual(self.runcli("submit", "line_count", "link.txt", sha, "2", exitcode=2)["reason"],
                         "INPUT_NOT_PRIVATE_REGULAR")
        self.assertEqual(self.runcli("submit", "line_count", "../../outside", sha, "2", exitcode=2)["reason"], "INVALID_INPUT")
        cmd = subprocess.run(self.cmd("submit", "shell", "formerly-private.txt", sha, "2"), capture_output=True, text=True)
        self.assertEqual(cmd.returncode, 2)
        self.assertNotIn("LEASED", cmd.stdout)
        self.assertFalse(self.runcli("status")["counts"]["LEASED"])

    def test_missing_database_does_not_create_new_unstopped_state(self):
        self.runcli("stop")
        old = self.state / "queue.sqlite"
        moved = self.state / "held.sqlite"
        old.rename(moved)
        self.assertEqual(self.runcli("wake", exitcode=2)["reason"], "STATE_NOT_INITIALIZED")
        self.assertEqual(self.runcli("init", exitcode=2)["reason"], "STATE_NOT_INITIALIZED")
        self.assertFalse(old.exists())
        moved.rename(old)
        self.assertEqual(self.runcli("wake")["status"], "STOP")

    def test_foreign_queue_is_rejected_without_processing(self):
        raw = """
import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from core import Store,digest
p=Path(sys.argv[2])
with Store(p/'queue.sqlite',p/'inputs') as q:
 q.submit('other-project','sha256','foreign.txt',digest(b'x'),digest(b'x'))
"""
        self.raw(raw)
        self.assertEqual(self.runcli("wake", exitcode=2)["reason"], "FOREIGN_QUEUE")

    def test_rollback_simulation_removes_code_without_losing_state_or_stop(self):
        ident, _ = self.queue("kept.txt")
        self.assertEqual(self.runcli("wake")["task_id"], ident)
        self.runcli("stop")
        db = self.state / "queue.sqlite"
        before = db.read_bytes()
        archive = self.release.with_name("disabled-release")
        self.release.rename(archive)
        self.assertTrue(db.is_file())
        self.assertEqual(before, db.read_bytes())
        archive.rename(self.release)
        self.assertEqual(self.runcli("wake")["status"], "STOP")
        self.assertEqual(self.runcli("receipt", ident)["status"], "DONE_VERIFIED")


class UnitArtifactTests(unittest.TestCase):
    def test_payload_and_owners_are_deterministic_without_installing(self):
        with tempfile.TemporaryDirectory(prefix="ordinary-build-test-") as tmp:
            a = Path(tmp) / "a"
            b = Path(tmp) / "b"
            a.mkdir()
            b.mkdir()
            aa, bb = a / builder.PACKAGE, b / builder.PACKAGE
            self.assertEqual(builder.build(aa), builder.build(bb))
            self.assertEqual(aa.read_bytes(), bb.read_bytes())
            with self.assertRaises(ValueError):
                builder.build(aa)
            rows = subprocess.run(["/usr/bin/dpkg-deb", "--contents", aa], text=True, capture_output=True, check=True).stdout
            self.assertIn("./usr/lib/systemd/system/jarvis-ordinary.timer", rows)
            self.assertIn("./usr/lib/jarvis-ordinary/core.py", rows)
            self.assertTrue(all("root/root" in line for line in rows.splitlines()))
            self.assertNotIn("sudoers", rows)
            self.assertNotIn("quant", rows.lower())

    def test_no_dependency_on_ssh_quant_or_diagnostic(self):
        d = DEPLOY / "systemd"
        for name in ("jarvis-ordinary.service", "jarvis-ordinary-init.service"):
            unit = (d / name).read_text()
            self.assertIn("User=jarvis-ordinary", unit)
            self.assertIn("NoNewPrivileges=yes", unit)
            self.assertIn("PrivateNetwork=yes", unit)
            self.assertNotIn("Requires=", unit)
            self.assertNotRegex(unit.lower(), r"quant|hermes|qwen|desktop.commander|(^|[^a-z])ssh")
        timer = (d / "jarvis-ordinary.timer").read_text()
        self.assertIn("OnBootSec=", timer)
        self.assertIn("Unit=jarvis-ordinary.service", timer)
        self.assertNotIn("init", timer)
        for hook in ("preinst", "postinst", "prerm", "postrm"):
            subprocess.run(["/bin/dash", "-n", str(DEPLOY / "debian" / hook)], check=True)
        rm = (DEPLOY / "debian" / "prerm").read_text() + (DEPLOY / "debian" / "postrm").read_text()
        self.assertNotRegex(rm, r"rm -|/var/lib/|userdel")


    def test_package_activation_hooks_against_a_simulated_manager(self):
        with tempfile.TemporaryDirectory(prefix="ordinary-hook-test-") as temp:
            path = Path(temp)
            binpath = path / "bin"
            binpath.mkdir()
            marker = path / "manager-ready"
            marker.mkdir()
            source = (DEPLOY / "debian" / "postinst").read_text()
            # Change only command binding and the two absolute fixture paths.
            source = source.replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", "PATH=" + str(binpath))
            source = source.replace("-d /run/systemd/system", "-d " + str(marker))
            source = source.replace("-L /var/lib/jarvis-ordinary", "-L " + str(path / "state"))
            test_hook = path / "staging-postinst"
            test_hook.write_text(source)
            journal = path / "commands"
            harness = "#!" + PYTHON + "\n" + """
import json,os,sys
from pathlib import Path
action=Path(sys.argv[0]).name
case=os.environ["HOOK_CASE"]
args=sys.argv[1:]
with open(os.environ["HOOK_LOG"],"a") as log: print(json.dumps([action,*args]),file=log)
if action=="systemctl" and args[0]=="show":
  field=args[1][11:]
  if field=="FragmentPath":
    print(("/etc/systemd/system/" if case=="wrong-origin" else "/usr/lib/systemd/system/")+args[-1])
  elif field=="DropInPaths":
    print("/etc/fixture.conf" if case=="dropin" else "")
  elif field=="LoadState":
    print("masked" if case=="masked" else "loaded")
  else:raise SystemExit(29)
if action=="getent":
  if args[0]=="passwd":
    suffix="/bin/bash" if case=="login" else "/usr/sbin/nologin"
    print("jarvis-ordinary:x:"+("0" if case=="uid-zero" else "954")+":954:Fixture:/var/lib/jarvis-ordinary:"+suffix)
  elif args[0]=="group":print("jarvis-ordinary:x:"+("955" if case=="gid-mismatch" else "954")+":")
if action=="id":
  print("jarvis-ordinary"+(" wheel" if args[0]=="-Gn" and case=="extra-group" else ""))
if action=="systemctl" and args == ["start","jarvis-ordinary.service"] and case=="smoke-failed":
  raise SystemExit(17)
"""
            for program in ("systemctl", "systemd-sysusers", "getent", "id", "journalctl"):
                f = binpath / program
                f.write_text(harness)
                f.chmod(0o700)
            for case in ("normal", "wrong-origin", "dropin", "masked", "uid-zero", "gid-mismatch", "login",
                         "extra-group", "smoke-failed", "foreign-root", "state-symlink"):
                if journal.exists():
                    journal.unlink()
                if case == "state-symlink":
                    (path / "state").symlink_to(marker)
                env = {**os.environ, "HOOK_CASE": case, "HOOK_LOG": str(journal), "PYTHONDONTWRITEBYTECODE": "1"}
                env["DPKG_ROOT"] = str(path) if case == "foreign-root" else ""
                run = subprocess.run(["/bin/dash", str(test_hook), "configure"], env=env,
                                     text=True, capture_output=True, timeout=15)
                observed = [json.loads(l) for l in journal.read_text().splitlines()] if journal.exists() else []
                enabling = ["systemctl", "enable", "--now", "jarvis-ordinary.timer"]
                own_starts = [cmd for cmd in observed if cmd[:2] == ["systemctl", "start"]]
                if case == "normal":
                    self.assertEqual(run.returncode, 0, (case, run.stderr))
                    self.assertEqual(own_starts, [["systemctl", "start", "jarvis-ordinary-init.service"],
                                                  ["systemctl", "start", "jarvis-ordinary.service"]])
                    self.assertIn(enabling, observed)
                    self.assertEqual(observed[-1], ["journalctl", "--boot", "--unit=jarvis-ordinary.service",
                                                    "--no-pager", "-n", "8", "-o", "cat"])
                else:
                    self.assertNotEqual(run.returncode, 0, (case, observed))
                    self.assertNotIn(enabling, observed)
                    if case != "smoke-failed":
                        self.assertEqual(own_starts, [], (case, observed))
