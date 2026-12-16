from __future__ import annotations
import contextlib, hashlib, json, os, re, sqlite3, stat, sys, tempfile, time, types
from dataclasses import dataclass
from pathlib import Path

# Exact M03 core schema and selected methods are pinned in source-pins.json.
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
CAPS = {"local", "mac"}
MAX_ATTEMPTS = 3
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
HEX40 = re.compile(r"[a-f0-9]{40}\Z")

class Refusal(RuntimeError):
    pass

@dataclass(frozen=True)
class LeaseScope:
    """Typed, in-process project scope backed by one exact active lease."""
    _store: object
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

class Store:
    """SQLite fixture + exact M03 claim/_active/scope_for_lease/stop methods."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
    @contextlib.contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
    def event(self, kind, task_id=None, **detail):
        payload = json.dumps(detail, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        self.db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",
                        (time.time(), kind, task_id, payload))
    def seed_task(self, project, ident, priority):
        self.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project,))
        self.db.execute(
            "INSERT INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (ident, project, "sha256", "doc.txt", "a"*64, "{}", "synthetic", priority, "local", "PENDING"))
        self.db.commit()
    # Exact M03 Store.claim method body from core.py.
    def claim(self, owner, seconds=30.0, available=("local",), *, now=None, allowed_projects=None):
        if not SAFE_NAME.fullmatch(owner) or not 0 < seconds <= 3600 or not set(available) <= CAPS:
            raise Refusal("INVALID_LEASE")
        scoped=allowed_projects is not None
        if scoped:
            if not isinstance(allowed_projects,(tuple,list,frozenset)) or not 1<=len(allowed_projects)<=10 or not all(isinstance(p,str) and SAFE_NAME.fullmatch(p) for p in allowed_projects) or not available:
                raise Refusal("INVALID_WORKER_SCOPE")
            projects=tuple(sorted(set(allowed_projects)))
            project_where=" AND project IN ("+",".join("?" for _ in projects)+") AND capability IN ("+",".join("?" for _ in available)+")"
            selection_where=" AND t.project IN ("+",".join("?" for _ in projects)+") AND t.capability IN ("+",".join("?" for _ in available)+")"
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
    # Exact M03 Store._active method body from core.py.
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
    # Exact M03 Store.scope_for_lease method body from core.py.
    def scope_for_lease(self, lease, expected_project: str) -> LeaseScope:
        """Bind an active claim to a trusted expected project and expose a fail-closed poll."""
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
    # Exact M03 Store.stop method body from core.py.
    def stop(self, project=None, value=True):
        with self.tx():
            if project is None:
                self.db.execute("UPDATE control SET stopped=? WHERE id=1", (int(value),))
                where, args = "", ()
            else:
                if not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project,)).fetchone():
                    raise Refusal("UNKNOWN_PROJECT")
                self.db.execute("UPDATE projects SET stopped=? WHERE id=?", (int(value), project))
                where, args = " AND project=?", (project,)
            if value:
                self.db.execute("UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_REVOKED' WHERE status='LEASED'" + where, args)
            self.event("STOP" if value else "RESUME", project=project)

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple[tuple[str, str], ...]

class GitMemory:
    def __init__(self, project):
        self.project = project

class Supervisor:
    # Exact M03 Supervisor.claim_document_scope method body from supervisor.py.
    def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0,
                             available=("local",)):
        """Claim only within a trusted grant's project and return M04's guard.

        Trusted in-process controller path only. The caller retains the exact
        lease for renew/finish and passes only the callback to M04. Never expose
        the grant, lease, or callback as model/tool arguments.
        """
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

# Explicit M04 boundary doubles; no network, credential, Hermes registry or real reader.
STATE = {}
NATIVE = object()
class GhReadOnlyGet:
    def __init__(self, repo, gh, home, token, *, max_calls, wall_seconds, timeout=12.0, is_running):
        STATE["transport_count"] += 1
        if is_running() is not True:
            raise Refusal("DOCUMENT_REVOKED")
class GitHubDocumentReader:
    def __init__(self, repo, project, transport, cache_verified_trees=True):
        self.project = project
        STATE["reader_count"] += 1
    def read_document(self, grant, path):
        STATE["read_count"] += 1
        if grant.project != self.project:
            raise Refusal("DOCUMENT_REQUEST_SCOPE")
        return b"synthetic-document"
def document_result(grant, args, reader, is_running):
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    data = reader(grant, args["path"])
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    return {"project": grant.project, "path": args["path"], "bytes": len(data)}
@contextlib.contextmanager
def bind_document_tool(native, *, scope, grant, reader=None, is_running, result_reader=None):
    assert native is NATIVE
    assert result_reader is not None
    assert Path(scope).is_absolute() and Path(scope).is_dir()
    STATE["scope_path"] = scope
    STATE["scope_mode"] = stat.S_IMODE(os.stat(scope).st_mode)
    assert STATE["scope_mode"] == 0o700
    if STATE["scenario"] == "sticky":
        first = result_reader(grant, {"path": "doc.txt"})
        STATE["first_result"] = first
        STATE["store"].stop(grant.project, value=True)
        assert is_running() is False
        try:
            result_reader(grant, {"path": "doc.txt"})
        except Refusal as exc:
            assert str(exc) == "DOCUMENT_REVOKED"
        else:
            raise AssertionError("read after STOP was accepted")
        STATE["store"].stop(grant.project, value=False)
        assert is_running() is False
        try:
            result_reader(grant, {"path": "doc.txt"})
        except Refusal as exc:
            assert str(exc) == "DOCUMENT_REVOKED"
        else:
            raise AssertionError("read after RESUME revived the old context")
    elif STATE["scenario"] == "mismatch":
        STATE["mismatch_result"] = result_reader(grant, {"path": "doc.txt"})
    yield "jarvis_read_document"

# Load the exact M04 controller source file body (imports resolved to the doubles above).
M04_SOURCE = Path(__file__).with_name('m04_controller.py').read_text()

# Resolve M04's relative imports to the fixture collaborators.
package = types.ModuleType("jarvis")
package.__path__ = []
sys.modules["jarvis"] = package
core_mod = types.ModuleType("jarvis.core"); core_mod.Refusal = Refusal
mem_mod = types.ModuleType("jarvis.memory"); mem_mod.DocumentGrant = DocumentGrant
gh_mod = types.ModuleType("jarvis.github_document"); gh_mod.GhReadOnlyGet = GhReadOnlyGet; gh_mod.GitHubDocumentReader = GitHubDocumentReader
hermes_mod = types.ModuleType("jarvis.hermes_document"); hermes_mod.bind_document_tool = bind_document_tool; hermes_mod.document_result = document_result
sys.modules.update({"jarvis.core": core_mod, "jarvis.memory": mem_mod, "jarvis.github_document": gh_mod, "jarvis.hermes_document": hermes_mod})
m04_ns = {"__name__": "jarvis.m04_controller", "__package__": "jarvis"}
exec(compile(M04_SOURCE, "jarvis/m04_controller.py@be9c32b", "exec"), m04_ns)


def grant(project):
    return DocumentGrant(project, "c"*40, (("doc.txt", "d"*40),))

def make_store():
    s = Store()
    s.seed_task("p1", "a"*64, 1)
    s.seed_task("p2", "b"*64, 100)
    return s

def make_supervisor(store):
    sup = Supervisor()
    sup.store = store
    sup.memories = (GitMemory("p1"), GitMemory("p2"))
    return sup

def reset_state(scenario, store):
    STATE.clear()
    STATE.update({"scenario": scenario, "store": store, "transport_count": 0,
                  "reader_count": 0, "read_count": 0, "scope_path": None,
                  "scope_mode": None, "first_result": None, "mismatch_result": None})

def run_controller(store, controller_grant, callback, scenario):
    reset_state(scenario, store)
    with tempfile.TemporaryDirectory(prefix="r07-home-") as home:
        with m04_ns["guarded_native_document_controller"](
                NATIVE, repo="synthetic/repo", grant=controller_grant, gh=object(),
                home=home, token="fixture-only", max_calls=1, wall_seconds=1,
                is_running=callback) as (tool_name, running):
            assert tool_name == "jarvis_read_document"
            if scenario == "sticky":
                assert running() is False
    assert STATE["scope_mode"] == 0o700
    assert not Path(STATE["scope_path"]).exists(), "M04 temp scope not cleaned"
    return dict(STATE)

def expect_refusal(code, fn):
    try:
        fn()
    except Refusal as exc:
        assert str(exc) == code, (str(exc), code)
    else:
        raise AssertionError(f"expected refusal {code}")

# 1) Intended path: M03 scoped claim -> exact callback -> M04 controller-owned context.
store = make_store()
supervisor = make_supervisor(store)
g1 = grant("p1")
lease, callback = supervisor.claim_document_scope(g1, owner="r07-worker")
assert lease["project"] == "p1"
assert callback() is True
assert store.db.execute("SELECT status FROM tasks WHERE id=?", ("b"*64,)).fetchone()[0] == "PENDING"
state = run_controller(store, g1, callback, "sticky")
assert state["first_result"] == {"project": "p1", "path": "doc.txt", "bytes": len(b"synthetic-document")}
assert (state["transport_count"], state["reader_count"], state["read_count"]) == (1, 1, 1)
assert callback() is False
print("PASS_INTENDED_M03_SUPERVISOR_TO_M04_COMPOSITION_STOP_LATCH_CLEANUP")

# 2) M03 refuses a grant whose project is absent from its trusted memory catalog, before claim.
store2 = make_store(); supervisor2 = make_supervisor(store2)
before = store2.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]
expect_refusal("DOCUMENT_PROJECT_NOT_ADMITTED", lambda: supervisor2.claim_document_scope(grant("p3")))
after = store2.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0]
assert before == after
print("PASS_M03_UNADMITTED_PROJECT_REFUSED_BEFORE_CLAIM")

# 3) STOP already active prevents a claim; no M04 transport/controller is entered.
store3 = make_store(); supervisor3 = make_supervisor(store3); store3.stop("p1", value=True)
assert supervisor3.claim_document_scope(grant("p1")) is None
assert store3.db.execute("SELECT count(*) FROM events WHERE kind='LEASED'").fetchone()[0] == 0
print("PASS_PREEXISTING_PROJECT_STOP_PREVENTS_CLAIM")

# 4) Challenge: pairing a p1 callback with a different trusted p2 grant is accepted by M04.
# This is an out-of-contract caller misbinding, not the intended same-grant path.
store4 = make_store(); supervisor4 = make_supervisor(store4)
lease4, callback4 = supervisor4.claim_document_scope(grant("p1"), owner="r07-worker")
assert lease4["project"] == "p1"
state4 = run_controller(store4, grant("p2"), callback4, "mismatch")
assert state4["mismatch_result"]["project"] == "p2"
assert state4["read_count"] == 1
print("FINDING_TRUSTED_CALLER_MUST_FORWARD_SAME_GRANT_TO_M03_AND_M04")
print("COUNTERS_INTENDED", {k: state[k] for k in ("transport_count", "reader_count", "read_count", "scope_mode")})
print("COUNTERS_MISBIND", {k: state4[k] for k in ("transport_count", "reader_count", "read_count", "scope_mode")})
print("SUMMARY 4/4 scenario assertions passed; binder, DocumentGrant, GitMemory, transport, reader and document_result are fixtures.")
