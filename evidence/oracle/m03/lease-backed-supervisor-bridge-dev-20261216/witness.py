import hashlib
import json
import platform
import re
import sqlite3
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\\Z")
CAPS = {"local", "mac"}
MAX_ATTEMPTS = 3

def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)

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
        CREATE TABLE control(id INTEGER PRIMARY KEY CHECK(id=1), stopped INTEGER NOT NULL, seq INTEGER NOT NULL);
        INSERT INTO control VALUES(1,0,0);
        CREATE TABLE projects(id TEXT PRIMARY KEY, stopped INTEGER NOT NULL DEFAULT 0, last_served INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE tasks(
          id TEXT PRIMARY KEY, project TEXT NOT NULL, op TEXT NOT NULL, input TEXT NOT NULL,
          source_sha TEXT NOT NULL, expected TEXT NOT NULL, label TEXT NOT NULL, priority INTEGER NOT NULL,
          capability TEXT NOT NULL, status TEXT NOT NULL, owner TEXT, generation INTEGER NOT NULL DEFAULT 0,
          lease_until REAL, attempts INTEGER NOT NULL DEFAULT 0, reason TEXT
        );
        CREATE TABLE events(seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL, kind TEXT NOT NULL,
                            task_id TEXT, detail TEXT NOT NULL);
        """)
        self.claim_calls = 0

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.rollback()
            raise
        else:
            self.db.commit()

    def event(self, kind, task_id=None, **detail):
        self.db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",
                        (time.time(), kind, task_id, canonical(detail)))

    def add_task(self, project, task_id, priority):
        self.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project,))
        self.db.execute(
            "INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (task_id, project, "line_count", "fixture.txt", "0"*64, "1", "fixture", priority, "local", "PENDING"),
        )
        self.db.commit()

    def stop_project(self, project, value=True):
        with self.tx():
            self.db.execute("UPDATE projects SET stopped=? WHERE id=?", (int(value), project))
            if value:
                self.db.execute(
                    "UPDATE tasks SET status='PENDING',owner=NULL,lease_until=NULL,generation=generation+1,reason='STOP_REVOKED' "
                    "WHERE status='LEASED' AND project=?", (project,)
                )
            self.event("STOP" if value else "RESUME", project=project)

    def global_stop(self):
        with self.tx():
            self.db.execute("UPDATE control SET stopped=1 WHERE id=1")
            self.db.execute(
                "UPDATE tasks SET status='PENDING',owner=NULL,lease_until=NULL,generation=generation+1,reason='STOP_REVOKED' "
                "WHERE status='LEASED'"
            )
            self.event("STOP")

    # Exact Store.claim source body from core.py @ 8d94f837c7c40f39e9478fda6715012883c5c6fe;
    # only transaction/event collaborators and SQLite schema are reduced fixtures.
    def claim(self, owner, seconds=30.0, available=("local",), *, now=None, allowed_projects=None):
        self.claim_calls += 1
        if not SAFE_NAME.fullmatch(owner) or not 0 < seconds <= 3600 or not set(available) <= CAPS:
            raise Refusal("INVALID_LEASE")
        scoped=allowed_projects is not None
        if scoped:
            if not isinstance(allowed_projects,(tuple,list,frozenset)) or not 1<=len(allowed_projects)<=10 or not all(isinstance(p,str) and SAFE_NAME.fullmatch(p) for p in allowed_projects) or not available:
                raise Refusal("INVALID_WORKER_SCOPE")
            projects=tuple(sorted(set(allowed_projects)))
            project_where=" AND project IN ("+ ",".join("?" for _ in projects)+") AND capability IN ("+ ",".join("?" for _ in available)+")"
            selection_where=" AND t.project IN ("+ ",".join("?" for _ in projects)+") AND t.capability IN ("+ ",".join("?" for _ in available)+")"
            selection_args=projects+tuple(available)
        else:
            projects=()
            project_where=""
            selection_where=""
            selection_args=()
        with self.tx():
            now = time.time() if now is None else now
            if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                return None
            expired = self.db.execute("SELECT id,attempts FROM tasks WHERE status='LEASED' AND lease_until<=?"+project_where, (now,)+selection_args).fetchall()
            for row in expired:
                status = "BLOCK" if row["attempts"] >= MAX_ATTEMPTS else "PENDING"
                self.db.execute("UPDATE tasks SET status=?, owner=NULL, lease_until=NULL, reason='LEASE_EXPIRED' WHERE id=?", (status, row["id"]))
                self.event("LEASE_EXPIRED", row["id"], next=status)
            if not scoped:
                unavailable = self.db.execute("SELECT t.id,t.capability FROM tasks t JOIN projects p ON t.project=p.id WHERE t.status='PENDING' AND p.stopped=0").fetchall()
                for row in unavailable:
                    if row["capability"] not in available:
                        self.db.execute("UPDATE tasks SET status='PARK',reason='CAPABILITY_UNAVAILABLE' WHERE id=?", (row["id"],))
                        self.event("PARK", row["id"], reason="CAPABILITY_UNAVAILABLE")
            row = self.db.execute("""
                SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                WHERE t.status='PENDING' AND p.stopped=0
            """+selection_where+" ORDER BY p.last_served ASC,t.priority DESC,t.id ASC LIMIT 1",selection_args).fetchone()
            if row is None:
                return None
            self.db.execute("UPDATE control SET seq=seq+1 WHERE id=1")
            seq = self.db.execute("SELECT seq FROM control WHERE id=1").fetchone()[0]
            self.db.execute("UPDATE projects SET last_served=? WHERE id=?", (seq, row["project"]))
            self.db.execute("UPDATE tasks SET status='LEASED',owner=?,generation=generation+1,lease_until=?,attempts=attempts+1,reason=NULL WHERE id=?",
                            (owner, now+seconds, row["id"]))
            result = dict(self.db.execute("SELECT * FROM tasks WHERE id=?", (row["id"],)).fetchone())
            self.event("LEASED", row["id"], owner=owner, generation=result["generation"])
            return result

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

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple

    def __post_init__(self):
        if (not isinstance(self.project, str) or not SAFE_NAME.fullmatch(self.project)
                or not isinstance(self.commit, str) or not HEX40.fullmatch(self.commit)
                or type(self.sources) is not tuple or not 1 <= len(self.sources) <= 20):
            raise Refusal("INVALID_DOCUMENT_GRANT")

class GitMemory:
    def __init__(self, project):
        self.project = project

class SupervisorSlice:
    def __init__(self, store, memories):
        self.store = store
        self.memories = tuple(memories)

    # Exact new claim_document_scope source body from supervisor.py @ 1abc6f00e0433c47b7ce999c20a2a374989b14cb.
    def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0, available=("local",)):
        if type(grant) is not DocumentGrant:
            raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
        if not any(isinstance(memory, GitMemory) and memory.project == grant.project
                   for memory in self.memories):
            raise Refusal("DOCUMENT_PROJECT_NOT_ADMITTED")
        lease = self.store.claim(owner, seconds=seconds, available=available,
                                 allowed_projects=(grant.project,))
        if lease is None:
            return None
        scope = self.store.scope_for_lease(lease, expected_project=grant.project)
        return lease, scope.is_running

def grant(project):
    return DocumentGrant(project, "0"*40, (("fixture.txt", "1"*40),))

store = StoreSlice()
store.add_task("alpha", "a"*64, priority=1)
store.add_task("beta", "b"*64, priority=999)
supervisor = SupervisorSlice(store, [GitMemory("alpha"), GitMemory("beta")])

# A higher-priority beta task cannot be claimed through an alpha grant.
alpha_lease, alpha_guard = supervisor.claim_document_scope(grant("alpha"))
assert alpha_lease["project"] == "alpha"
assert alpha_guard() is True
alpha_lease["project"] = "beta"
assert alpha_guard() is True

# The exact alpha generation is revoked by STOP and remains revoked after RESUME.
store.stop_project("alpha", True)
assert alpha_guard() is False
store.stop_project("alpha", False)
assert alpha_guard() is False

# Beta can be claimed only with beta's own trusted grant.
beta_result = supervisor.claim_document_scope(grant("beta"))
assert beta_result is not None
beta_lease, beta_guard = beta_result
assert beta_lease["project"] == "beta"
assert beta_guard() is True

# No pending task returns IDLE without manufacturing a lease.
assert supervisor.claim_document_scope(grant("beta")) is None

# Expiry and global STOP close an already-issued callback.
store.db.execute("UPDATE tasks SET lease_until=? WHERE id=?", (time.time()-1, beta_lease["id"]))
store.db.commit()
assert beta_guard() is False
store.global_stop()
assert beta_guard() is False

# Invalid and unadmitted grants fail before Store.claim; unavailable placeholders cannot grant scope.
calls = store.claim_calls
try:
    supervisor.claim_document_scope(object())
    raise AssertionError("wrong grant type unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_CONFIG_INVALID"
try:
    supervisor.claim_document_scope(grant("ghost"))
    raise AssertionError("unadmitted project unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_PROJECT_NOT_ADMITTED"
class UnavailableMemory:
    project = "alpha"
try:
    SupervisorSlice(store, [UnavailableMemory()]).claim_document_scope(grant("alpha"))
    raise AssertionError("unavailable memory unexpectedly accepted")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_PROJECT_NOT_ADMITTED"
assert store.claim_calls == calls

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

print("PASS_SCOPE_M03_SUPERVISOR_CLAIM_TO_M04_CALLBACK_BRIDGE_18_OF_18")
print("python=" + sys.version.split()[0])
print("platform=" + platform.platform())
print("assertions=18; scoped_claim_alpha=2; lease_identity_mutation=1; stop_resume=2; scoped_claim_beta=3; idle=1; expiry=1; global_stop=1; invalid_grant=1; unknown_project=1; unavailable_memory=1; no_claim_on_refusal=1; M04_sticky_exception=2")
