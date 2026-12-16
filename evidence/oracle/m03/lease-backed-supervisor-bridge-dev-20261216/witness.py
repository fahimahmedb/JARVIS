import platform
import re
import sqlite3
import sys
import time
from dataclasses import dataclass
from typing import Any

SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\\Z")

class Refusal(RuntimeError):
    pass

# Exact LeaseScope source slice from core.py @ 8d94f837c7c40f39e9478fda6715012883c5c6fe.
@dataclass(frozen=True)
class LeaseScope:
    _store: Any
    task_id: str
    project: str
    _owner: str
    _generation: int

    def is_running(self) -> bool:
        try:
            row = self._store._active(
                {"id": self.task_id, "owner": self._owner, "generation": self._generation},
                time.time(),
            )
        except Refusal:
            return False
        return row["project"] == self.project

class StoreSlice:
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        CREATE TABLE control(id INTEGER PRIMARY KEY, stopped INTEGER NOT NULL);
        INSERT INTO control VALUES(1,0);
        CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL);
        INSERT INTO projects VALUES('alpha',0),('beta',0);
        CREATE TABLE tasks(id TEXT PRIMARY KEY, project TEXT NOT NULL, status TEXT NOT NULL,
                           owner TEXT, generation INTEGER NOT NULL, lease_until REAL);
        """)

    # Exact _active predicate shape from core.py @ 8d94f837c7c40f39e9478fda6715012883c5c6fe.
    def _active(self, lease, now):
        row = self.db.execute("""
            SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop
            FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c WHERE t.id=?
        """, (lease["id"],)).fetchone()
        if (row is None or row["status"] != "LEASED" or row["owner"] != lease["owner"]
                or row["generation"] != lease["generation"] or row["lease_until"] <= now
                or row["project_stop"] or row["global_stop"]):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return row

    # Exact scope_for_lease source slice from core.py @ 8d94f837c7c40f39e9478fda6715012883c5c6fe.
    def scope_for_lease(self, lease, expected_project: str) -> LeaseScope:
        if (
            type(lease) is not dict
            or not isinstance(lease.get("id"), str)
            or not re.fullmatch(r"[a-f0-9]{64}", lease["id"])
            or not isinstance(lease.get("project"), str)
            or not SAFE_NAME.fullmatch(lease["project"])
            or not isinstance(lease.get("owner"), str)
            or not SAFE_NAME.fullmatch(lease["owner"])
            or type(lease.get("generation")) is not int
            or lease["generation"] < 1
            or not isinstance(expected_project, str)
            or not SAFE_NAME.fullmatch(expected_project)
        ):
            raise Refusal("INVALID_LEASE_SCOPE")
        row = self._active(lease, time.time())
        if row["project"] != lease["project"] or row["project"] != expected_project:
            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
        return LeaseScope(self, row["id"], row["project"], row["owner"], row["generation"])

class DocumentGrant:
    def __init__(self, project):
        self.project = project

class GitMemory:
    def __init__(self, project):
        self.project = project

class SupervisorSlice:
    def __init__(self, store, memories):
        self.store = store
        self.memories = tuple(memories)

    # Exact new document_scope_callback body from supervisor.py @ 9f21c5da995ec490a2582839adeea87964bcf4be.
    def document_scope_callback(self, lease, grant):
        if type(grant) is not DocumentGrant:
            raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
        if not any(isinstance(memory, GitMemory) and memory.project == grant.project
                   for memory in self.memories):
            raise Refusal("DOCUMENT_PROJECT_NOT_ADMITTED")
        scope = self.store.scope_for_lease(lease, expected_project=grant.project)
        return scope.is_running

def insert_lease(store, task_id, project="alpha", generation=1, until=None):
    until = time.time() + 60 if until is None else until
    store.db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?)",
                     (task_id, project, "LEASED", "scope-worker", generation, until))
    store.db.commit()
    return {"id": task_id, "project": project, "owner": "scope-worker", "generation": generation}

store = StoreSlice()
supervisor = SupervisorSlice(store, [GitMemory("alpha"), GitMemory("beta")])
grant_alpha = DocumentGrant("alpha")
grant_beta = DocumentGrant("beta")

# Nominal callback, immutable lease identity, sticky project STOP through resume.
lease = insert_lease(store, "a" * 64)
callback = supervisor.document_scope_callback(lease, grant_alpha)
assert callback() is True
lease["project"] = "beta"
assert callback() is True
store.db.execute("UPDATE projects SET stopped=1 WHERE id='alpha'")
store.db.execute("UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, generation=generation+1 WHERE id=?", (lease["id"],))
store.db.commit()
assert callback() is False
store.db.execute("UPDATE projects SET stopped=0 WHERE id='alpha'")
store.db.commit()
assert callback() is False

# Registered but wrong project; unknown project; wrong grant type; unavailable memory.
lease2 = insert_lease(store, "b" * 64)
try:
    supervisor.document_scope_callback(lease2, grant_beta)
    raise AssertionError("cross-project grant unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "M03_SCOPE_GRANT_MISMATCH"
try:
    supervisor.document_scope_callback(lease2, DocumentGrant("ghost"))
    raise AssertionError("unadmitted project unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_PROJECT_NOT_ADMITTED"
try:
    supervisor.document_scope_callback(lease2, object())
    raise AssertionError("invalid grant unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_CONFIG_INVALID"
class UnavailableMemory:
    project = "alpha"
try:
    SupervisorSlice(store, [UnavailableMemory()]).document_scope_callback(lease2, grant_alpha)
    raise AssertionError("unavailable memory unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_PROJECT_NOT_ADMITTED"

# Lease expiry and global STOP close an already-issued callback.
lease3 = insert_lease(store, "c" * 64)
callback3 = supervisor.document_scope_callback(lease3, grant_alpha)
assert callback3() is True
store.db.execute("UPDATE tasks SET lease_until=? WHERE id=?", (time.time()-1, lease3["id"]))
store.db.commit()
assert callback3() is False
lease4 = insert_lease(store, "d" * 64)
callback4 = supervisor.document_scope_callback(lease4, grant_alpha)
store.db.execute("UPDATE control SET stopped=1 WHERE id=1")
store.db.commit()
assert callback4() is False

# Exact M04 fail-closed/sticky wrapper shape from m04_controller.py @ 044a820bccb84ff87db9744c21e6953feddf1538.
def m04_running(is_running, latch):
    if latch["revoked"]:
        return False
    try:
        allowed = is_running() is True
    except Exception:
        allowed = False
    if not allowed:
        latch["revoked"] = True
    return not latch["revoked"]

latch = {"revoked": False}
assert m04_running(lambda: True, latch) is True
assert m04_running(lambda: (_ for _ in ()).throw(RuntimeError("database unavailable")), latch) is False
assert m04_running(lambda: True, latch) is False

print("PASS_SCOPE_M03_SUPERVISOR_TO_M04_CALLBACK_BRIDGE_12_OF_12")
print("python=" + sys.version.split()[0])
print("platform=" + platform.platform())
print("assertions=12; nominal=2; project_stop_resume=2; cross_project=1; unknown_project=1; invalid_grant=1; unavailable_memory=1; expiry=1; global_stop=1; M04_sticky_exception=2")
