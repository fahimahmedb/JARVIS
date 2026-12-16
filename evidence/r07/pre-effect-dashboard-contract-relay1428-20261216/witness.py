"""Synthetic composition only: exact M03 candidate helper -> PR106 Store -> M05 dashboard.
No native callsite, no server, no credential, no project access or protected effect."""
import ast
import hashlib
import html
import json
import re
import sqlite3
import sys
import tempfile
from pathlib import Path
import time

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
M03_PIN = "82040a6f8c34bf3aa9b4c88099ada47016722003"
root = Path(__file__).resolve().parent

def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()

print("WITNESS", blob(Path(__file__).read_bytes()), flush=True)
print("RUNTIME", sys.version.split()[0], sqlite3.sqlite_version, flush=True)
for path, pin in PINS.items():
    actual = blob((root / "jarvis" / path).read_bytes())
    assert actual == pin, (path, actual, pin)
    print("PIN", path, actual, flush=True)
src = (root / "m03_witness.txt").read_bytes()
assert blob(src) == M03_PIN
print("PIN M03 witness", M03_PIN, flush=True)
sys.path.insert(0, str(root))
from jarvis.core import Store, Refusal, digest
from jarvis.pilot import Workspace
from jarvis.dashboard import _read_snapshot, render

# Execute only the exact, evidence-only candidate helper, not the producer's tests.
tree = ast.parse(src.decode("utf-8"))
nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "dispose_pre_effect"]
assert len(nodes) == 1
namespace = {"time": time, "Refusal": Refusal}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "pinned_m03_helper", "exec"), namespace)
dispose_pre_effect = namespace["dispose_pre_effect"]

def task(snapshot, ident):
    return next(t for t in snapshot["tasks"] if t["id"] == ident)

def article(page, label):
    matches = [a for a in re.findall(r"<article>.*?</article>", page, re.S) if "<b>"+label+"</b>" in a]
    assert len(matches) == 1, (label, len(matches))
    return matches[0]

with tempfile.TemporaryDirectory(prefix="r07-pre-effect-dashboard-fixture-", dir=root) as scratch:
    base = Path(scratch)
    w = base / "synthetic-pre-effect"
    w.mkdir()
    (w / "repos").mkdir()
    (w / "cache").mkdir()
    (w / "catalog.json").write_text(json.dumps({"projects":[{"project":"synthetic-a","repo":"synthetic-repo-a"},{"project":"synthetic-b","repo":"synthetic-repo-b"}]}))
    payload = b"synthetic fixture only\n"
    (w / "cache" / "fixture.txt").write_bytes(payload)
    workspace = Workspace(w.name, base=base)
    with Store(workspace.db, workspace.cache, create=True) as store:
        a = store.submit("synthetic-a","sha256","fixture.txt",digest(payload),digest(payload),label="PRE_EFFECT_FIXTURE")["task_id"]
        b = store.submit("synthetic-b","sha256","fixture.txt",digest(payload),digest(payload),label="STOP_FIXTURE")["task_id"]
        la = store.claim("worker-a",allowed_projects=("synthetic-a",))
        assert la["id"] == a
        # Known synthetic premise: no effect or reader ever attempted; no claim wrapper replay.
        outcome = dispose_pre_effect(store, la)
        assert outcome == {"status":"BLOCK","task_id":a,"reason":"DOCUMENT_SCOPE_PRE_EFFECT_REFUSED"}, outcome
        lb = store.claim("worker-b",allowed_projects=("synthetic-b",))
        assert lb["id"] == b
        store.stop("synthetic-b", True) # fixture only; comparator, not a real STOP.
        before = store.status()
        snapshot, read_at = _read_snapshot(workspace)
        ra, rb = task(snapshot,a), task(snapshot,b)
        assert (ra["status"],ra["reason"],ra["owner"],ra["generation"]) == ("BLOCK","DOCUMENT_SCOPE_PRE_EFFECT_REFUSED",None,la["generation"])
        assert (rb["status"],rb["reason"],rb["owner"],rb["generation"]) == ("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN",None,lb["generation"]+1)
        assert not snapshot["receipts"] and read_at > 0
        print("PASS 1 distinct persisted terminal reasons survive Store -> Workspace snapshot", flush=True)
        page = render(snapshot, read_at=read_at)
        aa, ab = article(page,"PRE_EFFECT_FIXTURE"), article(page,"STOP_FIXTURE")
        assert "Statut enregistré : BLOCK" in aa and "Statut enregistré : BLOCK" in ab
        assert "UNKNOWN (motif absent ou non reconnu)" in aa and "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED" not in aa and "STOP_EFFECT_OUTCOME_UNKNOWN" not in aa
        assert "STOP_EFFECT_OUTCOME_UNKNOWN" in ab and "issue de l'effet non établie" in html.unescape(ab)
        assert "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED" not in page
        assert 'Blocages/PARK<div class="num">2</div>' in page
        assert 'Tâches vérifiées<div class="num">0</div>' in page and 'Reçus<div class="num">0</div>' in page
        print("PASS 2 existing M05 allowlist safely renders new pre-effect code UNKNOWN, STOP ambiguity separately", flush=True)
        assert store.status() == before
        for ident in (a,b):
            assert store.db.execute("SELECT count(*) FROM events WHERE kind='LEASED' AND task_id=?", (ident,)).fetchone()[0] == 1
        print("PASS 3 no snapshot mutation, no verified receipt, one claim per fixture task", flush=True)
assert not Path(scratch).exists()
print("RESULT 3/3 CHECKPOINTS; ONE COMPOSED SCENARIO; FIXTURE CLEANED", flush=True)
