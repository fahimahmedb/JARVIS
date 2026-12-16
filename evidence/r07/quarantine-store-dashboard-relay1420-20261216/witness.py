"""R07 composition witness: only synthetic scratch; no server or network."""
import hashlib
import pathlib
import sys
import sqlite3
import tempfile
import json
from pathlib import Path

PINS = {
    "__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "__main__.py": "2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
    "core.py": "4d34003bc6218bf993a6ebe2a93743733f6a1cf5",
    "daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
    "memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "supervisor.py": "d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea",
    "pilot.py": "9f36c0d420620c9ff4ff3a883047d98063b44ff0",
    "dashboard.py": "16e0a5936aa4ea11d6480c5ef1357499484be2dd",
}
def git_blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

root = Path(__file__).resolve().parent
print("WITNESS", git_blob(Path(__file__).read_bytes()), flush=True)
print("PYTHON", sys.version.split()[0], "SQLITE", sqlite3.sqlite_version, flush=True)
for name, expected in PINS.items():
    actual = git_blob((root/"jarvis"/name).read_bytes())
    assert actual == expected, (name, actual, expected)
    print("PIN", name, actual, flush=True)
sys.path.insert(0, str(root))
from jarvis.core import Store, Refusal, digest, observe
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot, render

def task(snap, ident):
    return next(t for t in snap["tasks"] if t["id"] == ident)

def tile(label, count):
    return f'{label}<div class="num">{count}</div>'

def snapshot(workspace):
    s, read_at = _read_snapshot(workspace)
    assert read_at > 0
    return s, render(s, read_at=read_at)

with tempfile.TemporaryDirectory(prefix="r07-quarantine-fixture-", dir=root) as scratch:
    base = Path(scratch)
    w = base/"synthetic-quarantine"
    w.mkdir()
    (w/"repos").mkdir()
    (w/"cache").mkdir()
    (w/"catalog.json").write_text(json.dumps({"projects":[{"project":"synthetic-a","repo":"synthetic-repo-a"},{"project":"synthetic-b","repo":"synthetic-repo-b"}]}))
    payload = b"synthetic fixture only\n"
    (w/"cache"/"fixture.txt").write_bytes(payload)
    workspace = Workspace(w.name, base=base)
    with Store(workspace.db, workspace.cache, create=True) as store:
        a = store.submit("synthetic-a","sha256","fixture.txt",digest(payload),digest(payload),label="A",priority=10)["task_id"]
        b = store.submit("synthetic-b","sha256","fixture.txt",digest(payload),digest(payload),label="B")["task_id"]
        lease = store.claim("worker-a",allowed_projects=("synthetic-a",))
        assert lease["id"] == a
        initial, html = snapshot(workspace)
        assert task(initial,a)["status"] == "LEASED" and not initial["receipts"]
        assert tile("Tâches vérifiées",0) in html and "Statut enregistré : LEASED" in html
        print("PASS 1 real persisted lease -> workspace -> dashboard", flush=True)

        store.stop("synthetic-a",True)
        stopped, html = snapshot(workspace)
        row = task(stopped,a)
        assert row["status"] == "BLOCK" and row["reason"] == "STOP_EFFECT_OUTCOME_UNKNOWN"
        assert row["generation"] == lease["generation"]+1 and row["owner"] is None
        assert not stopped["receipts"] and task(stopped,b)["status"] == "PENDING"
        assert "STOP projet" in html and "STOP_EFFECT_OUTCOME_UNKNOWN" in html
        assert tile("Blocages/PARK",1) in html and tile("Tâches vérifiées",0) in html
        print("PASS 2 committed synthetic project STOP -> quarantine label and zero success", flush=True)

        store.stop("synthetic-a",False)
        resumed, html = snapshot(workspace)
        assert task(resumed,a) == row and not resumed["receipts"]
        assert "STOP projet" not in html and "STOP_EFFECT_OUTCOME_UNKNOWN" in html
        assert store.claim("worker-a",allowed_projects=("synthetic-a",)) is None
        try:
            store.finish(lease,observe(workspace.cache,"sha256","fixture.txt"))
        except Refusal as exc:
            assert str(exc) == "STALE_OR_STOPPED_LEASE"
        else:
            raise AssertionError("stale lease unexpectedly accepted")
        print("PASS 3 synthetic RESUME does not re-admit quarantined task or stale finish", flush=True)

        blease = store.claim("worker-b",allowed_projects=("synthetic-b",))
        assert blease["id"] == b
        assert store.finish(blease,observe(workspace.cache,"sha256","fixture.txt"))["status"] == "DONE_VERIFIED"
        before = store.status()
        done, html = snapshot(workspace)
        after = store.status()
        assert before == after
        assert task(done,a) == row and task(done,b)["status"] == "DONE_VERIFIED"
        assert len(done["receipts"]) == 1 and done["receipts"][0]["task_id"] == b
        assert tile("Tâches vérifiées",1) in html and tile("Reçus",1) in html and tile("Blocages/PARK",1) in html
        assert "STOP_EFFECT_OUTCOME_UNKNOWN" in html and "Statut enregistré : DONE_VERIFIED" in html
        assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED' AND task_id=?",(a,)).fetchone()[0] == 1
        print("PASS 4 independent B receipt, one A claim, no read mutation, distinct UI counts", flush=True)
assert not Path(scratch).exists()
print("RESULT 4/4 CHECKPOINTS PASS; one composed scenario; fixture cleaned", flush=True)
