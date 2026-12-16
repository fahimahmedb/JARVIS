#!/usr/bin/env python3
"""R07 source-derived M03 Store.status -> M04 controller guard witness.

Pins:
  JARVIS main 488a80de47675f3c0417a439c7649a3936df4e3b
  jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601
  M04 candidate controller blob 77450c3f3bdbb204b610fe25c7c974a6814b2a56
This is a method-slice fixture, not a package import or runtime admission.
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Event

SCHEMA = """
CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
INSERT INTO control VALUES(1,0,0);
CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
CREATE TABLE tasks(
 id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id), op TEXT NOT NULL,
 input TEXT NOT NULL, source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL, priority INTEGER NOT NULL,
 capability TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('PENDING','LEASED','DONE_VERIFIED','BLOCK','PARK','UNKNOWN')), owner TEXT, generation INTEGER NOT NULL DEFAULT 0,
 lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
);
CREATE TABLE receipts(task_id TEXT PRIMARY KEY REFERENCES tasks(id), generation INTEGER NOT NULL, evidence TEXT NOT NULL, created REAL NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL, task_id TEXT, detail TEXT NOT NULL);
CREATE TABLE quota(name TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0));
INSERT INTO quota VALUES('synthetic',2);
PRAGMA user_version=1;
"""

class Refusal(RuntimeError):
    pass

class DocumentGrant:
    def __init__(self, project):
        self.project = project

transport_constructions = []

class GhReadOnlyGet:
    def __init__(self, *args, **kwargs):
        transport_constructions.append("stub-only; no HTTP")

class GitHubDocumentReader:
    def __init__(self, *args, **kwargs):
        pass

def document_result(*args, **kwargs):
    raise AssertionError("document_result must not be reached")

class Store:
    def __init__(self):
        self.db = sqlite3.connect(":memory:", isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # Exact method body from jarvis/core.py@c5c97ad8...
    def status(self):
        self.db.execute("BEGIN")
        try:
            snapshot = self._snapshot()
            self.db.execute("COMMIT")
            return snapshot
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    # Exact method body from jarvis/core.py@c5c97ad8...
    def _snapshot(self):
        return {"global_stop": bool(self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]),
                "projects": [dict(r) for r in self.db.execute("SELECT * FROM projects ORDER BY id")],
                "tasks": [dict(r) for r in self.db.execute("SELECT * FROM tasks ORDER BY project,id")],
                "receipts": [dict(r) for r in self.db.execute("SELECT * FROM receipts ORDER BY task_id")],
                "event_count": self.db.execute("SELECT count(*) FROM events").fetchone()[0],
                "external_network": "NOT_IMPLEMENTED",
                "synthetic_quota_remaining": self.db.execute("SELECT remaining FROM quota WHERE name='synthetic'").fetchone()[0]}

# Exact guarded_document_controller body from candidate jarvis/m04_controller.py@77450c3...
@contextmanager
def guarded_document_controller(*, repo, grant, m03_scope, gh, home, token,
                                max_calls, wall_seconds, is_running, timeout=12.0):
    if type(grant) is not DocumentGrant or not callable(is_running):
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    if (type(m03_scope) not in (tuple, list) or len(m03_scope) < 2
            or type(m03_scope[1]) is not str or m03_scope[1] != grant.project):
        raise Refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE")
    revoked = Event()

    def running():
        if revoked.is_set():
            return False
        try:
            allowed = is_running() is True
        except Exception:
            allowed = False
        if not allowed:
            revoked.set()
        return not revoked.is_set()

    reader = None
    transport = None

    def result_reader(request_grant, args):
        if not running():
            raise Refusal("DOCUMENT_REVOKED")
        if type(request_grant) is not DocumentGrant or request_grant != grant:
            raise Refusal("DOCUMENT_REQUEST_SCOPE")
        active_reader = reader
        if active_reader is None:
            raise Refusal("DOCUMENT_REVOKED")
        try:
            return document_result(grant, args, active_reader.read_document, running)
        except Refusal as exc:
            if str(exc) == "CANONICAL_HEAD_DRIFT":
                revoked.set()
            raise

    try:
        if not running():
            raise Refusal("DOCUMENT_REVOKED")
        transport = GhReadOnlyGet(repo, gh, home, token, max_calls=max_calls,
                                 wall_seconds=wall_seconds, timeout=timeout,
                                 is_running=running)
        reader = GitHubDocumentReader(repo, grant.project, transport,
                                      cache_verified_trees=True)
        yield result_reader, running
    finally:
        revoked.set()
        reader = None
        transport = None

def expect_refusal(code, fn):
    try:
        fn()
    except Refusal as exc:
        assert str(exc) == code, (str(exc), code)
        return
    raise AssertionError(f"expected {code}")

store = Store()
store.db.execute("INSERT INTO projects(id,stopped,last_served) VALUES('p1',0,0)")
store.db.execute("INSERT INTO projects(id,stopped,last_served) VALUES('p2',0,0)")
grant = DocumentGrant("p2")
snapshot = store.status()

assert set(snapshot) == {
    "global_stop", "projects", "tasks", "receipts",
    "event_count", "external_network", "synthetic_quota_remaining"
}
assert [p["id"] for p in snapshot["projects"]] == ["p1", "p2"]

def m03_live():
    state = store.status()
    project = next((p for p in state["projects"] if p["id"] == "p2"), None)
    return state["global_stop"] is False and project is not None and project["stopped"] == 0

def open_context(scope):
    return guarded_document_controller(
        repo="synthetic-only", grant=grant, m03_scope=scope, gh="stub",
        home=Path("/tmp"), token=None, max_calls=1, wall_seconds=1,
        is_running=m03_live
    )

# The actual M03 status dict is not the tuple/list shape M04 currently requires.
expect_refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE",
               lambda: open_context(snapshot).__enter__())
assert transport_constructions == []

# A project mismatch is refused before transport construction.
expect_refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE",
               lambda: open_context((snapshot, "p1")).__enter__())
assert transport_constructions == []

# Test-only adapter wraps the M03 snapshot and its project id; this adapter is
# not emitted by current M03 Store.status/Supervisor APIs.
ctx = open_context((snapshot, "p2"))
read, running = ctx.__enter__()
assert running() is True
assert len(transport_constructions) == 1

# M03 project STOP is observed, then remains sticky after state is restored.
store.db.execute("UPDATE projects SET stopped=1 WHERE id='p2'")
assert running() is False
store.db.execute("UPDATE projects SET stopped=0 WHERE id='p2'")
assert running() is False
expect_refusal("DOCUMENT_REVOKED", lambda: read(grant, {}))
ctx.__exit__(None, None, None)

# The candidate validates only m03_scope[1]; it does not authenticate element 0.
ctx2 = open_context((None, "p2"))
_, running2 = ctx2.__enter__()
assert running2() is True
ctx2.__exit__(None, None, None)

# Global STOP prevents a fresh context before transport construction.
store.db.execute("UPDATE control SET stopped=1 WHERE id=1")
before = len(transport_constructions)
expect_refusal("DOCUMENT_REVOKED",
               lambda: open_context((snapshot, "p2")).__enter__())
assert len(transport_constructions) == before

print("PASS_M03_STATUS_SNAPSHOT_SHAPE=1")
print("PASS_DIRECT_M03_STATUS_TO_M04_SCOPE_REFUSED_BEFORE_TRANSPORT=1")
print("PASS_CROSS_PROJECT_SCOPE_REFUSED_BEFORE_TRANSPORT=1")
print("PASS_PROJECT_STOP_STICKY_REVOCATION=1")
print("PASS_GLOBAL_STOP_BEFORE_TRANSPORT=1")
print("LIMIT_M03_SCOPE_ADAPTER_TEST_ONLY=1")
print("LIMIT_FIRST_SCOPE_ELEMENT_NOT_AUTHENTICATED_BY_M04=1")
print("TRANSPORT_CONSTRUCTIONS=2_STUB_ONLY_NO_HTTP")

# Source-derived M03 Supervisor.admit_next slice with synthetic collaborators.
class Source:
    def __init__(self):
        self.spec = {
            "op": "sha256", "name": "source.md", "expected": {"sha256": "0"*64},
            "source_sha": "1"*64, "label": "synthetic", "priority": 1,
            "capability": "local"
        }
        self.blob = "2"*40

class Snapshot:
    project = "p2"
    commit = "3"*40
    manifest_blob = "4"*40
    tasks = [Source()]

def origin_for(snap, source):
    return {"kind":"git-synthetic","commit":snap.commit,"manifest_blob":snap.manifest_blob,
            "source_blob":source.blob,"source_name":source.spec["name"],"source_sha":source.spec["source_sha"]}

def task_id(project, spec):
    return "task-id"

def stage(cache, source):
    return "staged.fixture"

def validate_proposal(proposal, catalog):
    assert proposal["task_id"] == catalog[0]["task_id"]
    assert proposal["decision"] == "RUN"
    return proposal

class Memory:
    project = "p2"
    def snapshot(self):
        return Snapshot()
    def assert_current(self, snap):
        assert snap.project == self.project

class SupervisorStore:
    fixtures = Path("/tmp")
    def status(self):
        return store.status()
    def submit(self, project, **kwargs):
        assert project == "p2"
        assert kwargs["origin"]["kind"] == "git-synthetic"
        return {"status":"PENDING","task_id":"task-id"}

class Backend:
    def propose(self, catalog):
        return {"decision":"RUN","task_id":catalog[0]["task_id"]}

class Supervisor:
    def __init__(self):
        self.store = SupervisorStore()
        self.memories = (Memory(),)
        self.backend = Backend()

    # Exact method body from jarvis/supervisor.py@d707cdb...
    def admit_next(self):
        state=self.store.status()
        if state["global_stop"]:
            return {"status":"STOP","blocks":[]}
        projects={p["id"]:p for p in state["projects"]}
        existing={t["id"]:t for t in state["tasks"]}
        if any(t["status"] in {"PENDING","LEASED"} and not projects[t["project"]]["stopped"] for t in existing.values()):
            return {"status":"EXISTING_WORK","blocks":[]}
        candidates=[]
        blocks=[]
        for memory in self.memories:
            project=projects.get(memory.project,{"stopped":0,"last_served":0})
            if project["stopped"]:
                continue
            try:
                snap=memory.snapshot()
            except (Refusal,OSError,ValueError) as exc:
                blocks.append({"project":memory.project,"reason":str(exc)})
                continue
            for source in snap.tasks:
                spec=source.spec
                ident=task_id(snap.project,spec)
                origin=origin_for(snap,source)
                old=existing.get(ident)
                if old:
                    old_origin=self.store.provenance(ident)
                    if (old["expected"]!=canonical(spec["expected"]) or old["capability"]!=spec["capability"]
                        or old_origin is None or any(old_origin.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob"))):
                        blocks.append({"project":memory.project,"reason":"CONFLICTING_EXISTING_ADMISSION","task_id":ident})
                    continue
                rank=(project["last_served"],-spec["priority"])
                candidates.append((rank,ident,memory,snap,source))
        if not candidates:
            return {"status":"BLOCK" if blocks else "IDLE_NO_ADMISSIBLE_WORK","blocks":blocks}
        candidates.sort(key=lambda x:(x[0],x[1]))
        tier=[c for c in candidates if c[0]==candidates[0][0]][:20]
        catalog=[{"task_id":c[1],"label":c[4].spec["label"]} for c in tier]
        try:
            proposal=validate_proposal(self.backend.propose(catalog),catalog)
        except (Refusal,OSError,ValueError,TypeError) as exc:
            return {"status":"BLOCK","reason":"MODEL_PROPOSAL_REFUSED","blocks":blocks+[{"reason":str(exc)}]}
        if proposal["decision"]=="PARK":
            return {"status":"PARK","reason":"BACKEND_ABSTAINED","blocks":blocks}
        _,ident,memory,snap,source=next(c for c in tier if c[1]==proposal["task_id"])
        try:
            memory.assert_current(snap)
            name=stage(self.store.fixtures,source)
            memory.assert_current(snap)
            spec=dict(source.spec)
            spec["name"]=name
            result=self.store.submit(snap.project,**spec,origin=origin_for(snap,source),observed_event_count=state["event_count"])
        except (Refusal,OSError,ValueError) as exc:
            return {"status":"BLOCK","reason":str(exc),"blocks":blocks}
        if result["task_id"]!=ident:
            raise Refusal("TASK_ID_MISMATCH")
        return {"status":"ADMITTED" if result["status"]=="PENDING" else result["status"],"task_id":ident,"origin":origin_for(snap,source),"blocks":blocks}

store.db.execute("UPDATE control SET stopped=0 WHERE id=1")
supervisor_result = Supervisor().admit_next()
assert set(supervisor_result) == {"status","task_id","origin","blocks"}
assert "scope" not in supervisor_result and "m03_scope" not in supervisor_result
assert supervisor_result["status"] == "ADMITTED"
print("PASS_M03_SUPERVISOR_ADMISSION_OUTPUT_HAS_NO_SCOPE=1")
