"""R07 isolated synthetic composition. No protected effect, real project, service or network."""
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
PINS = {
    "bridge_core": "8d94f837c7c40f39e9478fda6715012883c5c6fe",
    "f84936e590f625d967c75014aff4b6e45da11db9": "f84936e590f625d967c75014aff4b6e45da11db9",
    "a389aeecdaad23733a5ddaa9943ddff1d6a85b2b": "a389aeecdaad23733a5ddaa9943ddff1d6a85b2b",
    "1743b468295663196943b0d060c203e34d951845": "1743b468295663196943b0d060c203e34d951845",
    "bridge_supervisor": "1abc6f00e0433c47b7ce999c20a2a374989b14cb",
    "f62bcbd7a21a8be9183f8d1cb02586f0baa77017": "f62bcbd7a21a8be9183f8d1cb02586f0baa77017",
    "cycle_core": "6ee851cedb498dce873345b23a62550961ce6610",
    "cycle_supervisor": "a2d1f7049a74037612a70315e46b7fba0257bb63",
    "reconcile.py": "c284d502fbf73302a442cb6ccb480a7c0fc4cad1",
    "challenge.py": "1504ae4149d10570bc157768b614987b2c265ee1",
    "__init__.py": "0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51",
    "__main__.py": "2e24af83ac209bdfbdd5d7f806b087bcc80f272b",
    "daemon.py": "e96c5e6f9fbbaab1dc9305a830b77d3122fa0169",
    "memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "pilot.py": "9f36c0d420620c9ff4ff3a883047d98063b44ff0",
    "dashboard.py": "16e0a5936aa4ea11d6480c5ef1357499484be2dd",
}
CORE = "cdb44c1bc49caad04ea0dced00fd09ca143c688e"
SUP = "019d1394bb5ce0b2bfd39ee0a80a2475bdf6604d"

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

D = json.loads((ROOT / "inputs.json").read_text())
assert set(D) == set(PINS)
for name, (pin, text) in D.items():
    assert pin == PINS[name] == blob(text.encode()), name
    print("PIN", name, pin, flush=True)
print("WITNESS", blob(Path(__file__).read_bytes()), "PID", os.getpid(),
      "PYTHON", sys.version.split()[0], "SQLITE", sqlite3.sqlite_version, flush=True)

ns = {}
exec(compile(D["reconcile.py"][1], "pinned_reconcile.py", "exec"), ns)
core, sup = ns["build"]({k: D[k] for k in list(PINS)[:8]})
nodes = [n for n in ast.parse(D["challenge.py"][1]).body
         if isinstance(n, ast.FunctionDef) and n.name == "correct"]
assert len(nodes) == 1
exec(compile(ast.Module(body=nodes, type_ignores=[]), "pinned_correction.py", "exec"), ns)
sup = ns["correct"](sup)
assert blob(core.encode()) == CORE and blob(sup.encode()) == SUP
print("RECONSTRUCTED", CORE, SUP, flush=True)
pkg = ROOT / "jarvis"
pkg.mkdir()
for name in list(PINS)[10:]:
    (pkg / name).write_bytes(D[name][1].encode())
(pkg / "core.py").write_bytes(core.encode())
(pkg / "supervisor.py").write_bytes(sup.encode())
sys.path.insert(0, str(ROOT))
from jarvis.core import Store, digest
from jarvis.memory import GitMemory
from jarvis.supervisor import Supervisor, stage
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot, render

def git(repo, *args):
    return subprocess.check_output(["git", "-c", "user.name=Fixture",
        "-c", "user.email=fixture@local.invalid", "-c", "core.hooksPath=/dev/null",
        *args], cwd=repo, text=True, timeout=10).strip()

def make_fixture(workspace, project, label):
    repo = workspace.repos / project
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    data = b"synthetic alpha\nsynthetic beta\n"
    (repo / "evidence.txt").write_bytes(data)
    spec = dict(op="line_count", name="evidence.txt", expected=2,
                source_sha=digest(data), label=label, priority=20, capability="local")
    (repo / "jarvis.json").write_text(json.dumps({"project": project, "tasks": [spec]}))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "synthetic fixture")
    return GitMemory(workspace.repos, project, project), spec

def find_task(snapshot, ident):
    return next(t for t in snapshot["tasks"] if t["id"] == ident)

def article(page, label):
    result = [a for a in re.findall(r"<article>.*?</article>", page, re.S)
              if "<b>"+label+"</b>" in a]
    assert len(result) == 1, (label, len(result))
    return result[0]

with tempfile.TemporaryDirectory(prefix="r07-cycle-dashboard-fixture-", dir=ROOT) as td:
    base = Path(td)
    w = base / "synthetic-cycle-dashboard"
    w.mkdir()
    (w / "repos").mkdir()
    (w / "cache").mkdir()
    (w / "catalog.json").write_text(json.dumps({"projects": [
        {"project": "synthetic-alpha", "repo": "synthetic-alpha"},
        {"project": "synthetic-beta", "repo": "synthetic-beta"}]}))
    workspace = Workspace(w.name, base=base)
    with Store(workspace.db, workspace.cache, create=True) as store:
        beta, _ = make_fixture(workspace, "synthetic-beta", "BETA_VERIFIED_FIXTURE")
        success = Supervisor(store, [beta]).cycle()
        assert success["execution"]["status"] == "DONE_VERIFIED", success
        bid = success["execution"]["task_id"]
        prior = store.status()["receipts"]
        assert len(prior) == 1
        print("PASS 1 real independent beta verification and one receipt", flush=True)

        alpha, spec = make_fixture(workspace, "synthetic-alpha", "ALPHA_UNPERSISTED_FIXTURE")
        spec["name"] = stage(workspace.cache, alpha.snapshot().tasks[0])
        aid = store.submit("synthetic-alpha", **spec)["task_id"]
        assert store.provenance(aid) is None
        observer = Mock(side_effect=AssertionError("observer must not run"))
        with patch.object(store, "claim", wraps=store.claim) as claims, \
             patch.object(store, "finish", side_effect=AssertionError("finish must not run")) as finish, \
             patch.object(store, "_terminal", side_effect=sqlite3.OperationalError("synthetic persistence failure")) as terminal:
            try:
                Supervisor(store, [alpha, beta]).cycle(document_observer=observer)
            except sqlite3.OperationalError as exc:
                assert str(exc) == "synthetic persistence failure"
            else:
                raise AssertionError("failed persistence was swallowed")
            assert claims.call_count == 1 and terminal.call_count == 1
            assert terminal.call_args.args[1:] == ("BLOCK", "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
            observer.assert_not_called()
            finish.assert_not_called()
        before = store.status()
        a = find_task(before, aid)
        assert a["status"] == "LEASED" and a["generation"] == 1, a
        assert find_task(before, bid)["status"] == "DONE_VERIFIED"
        assert before["receipts"] == prior
        print("PASS 2 exact cycle propagates persistence failure; alpha still LEASED; beta receipt preserved", flush=True)

        for _ in range(2):
            snapshot, read_at = _read_snapshot(workspace)
            assert snapshot["receipts"] == prior
            assert find_task(snapshot, aid)["status"] == "LEASED"
            assert find_task(snapshot, bid)["status"] == "DONE_VERIFIED"
            assert snapshot["origins"][aid] is None
            page = render(snapshot, read_at=read_at)
            aa = article(page, "ALPHA_UNPERSISTED_FIXTURE")
            bb = article(page, "BETA_VERIFIED_FIXTURE")
            assert "Statut enregistré : LEASED" in aa and "Génération 1" in aa
            assert "Statut enregistré : DONE_VERIFIED" in bb
            assert "Motif enregistré" not in aa and "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED" not in aa
            assert 'Tâches vérifiées<div class="num">1</div>' in page
            assert 'Reçus<div class="num">1</div>' in page
            assert 'Blocages/PARK<div class="num">0</div>' in page
            assert "Présence réelle du processus : UNKNOWN" in page
        assert store.status() == before
        for ident in (aid, bid):
            assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED' AND task_id=?",
                                    (ident,)).fetchone()[0] == 1
        print("PASS 3 two real consultation reads preserve distinct statuses; no fabricated terminal or extra claim", flush=True)
assert not Path(td).exists()
print("RESULT 3/3 CHECKPOINTS; ONE COMPOSED SCENARIO; FIXTURE CLEANED", flush=True)
