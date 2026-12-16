from __future__ import annotations

import hashlib
import json
import os
import stat
import re
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
OPS = {"sha256", "line_count"}
CAPS = {"local", "mac"}
MAX_ATTEMPTS = 3
MAX_BYTES = 1024 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Refusal(RuntimeError):
    pass


@dataclass(frozen=True)
class LeaseScope:
    """Typed, in-process project scope backed by one exact active lease."""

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


def read_fixture(root: Path, name: str) -> bytes:
    if not SAFE_NAME.fullmatch(name) or name in {".", ".."}:
        raise Refusal("INPUT_NOT_ALLOWLISTED")
    # Open a basename relative to the already fixed fixture directory.
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=root_fd)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise Refusal("FIXTURE_NOT_REGULAR")
            data = stream.read(MAX_BYTES + 1)
    finally:
        os.close(root_fd)
    if len(data) > MAX_BYTES:
        raise Refusal("FIXTURE_TOO_LARGE")
    return data


def observe(root: Path, op: str, name: str) -> dict:
    if op not in OPS:
        raise Refusal("OPERATION_NOT_ALLOWLISTED")
    data = read_fixture(root, name)
    sha = digest(data)
    result = sha if op == "sha256" else len(data.splitlines())
    return {"result": result, "source_sha256": sha, "source_bytes": len(data)}


class Store:
    def __init__(self, path: Path, fixtures: Path, *, create: bool = False):
        self.path = Path(path)
        self.fixtures = Path(fixtures).resolve()
        if self.path.is_symlink() or (not create and not self.path.is_file()):
            raise Refusal("DATABASE_NOT_AVAILABLE")
        if create:
            # Refuse to overwrite any existing state.
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.touch(mode=0o600, exist_ok=False)
        self.db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            # Deliberately use rollback journal on the installed SQLite version.
            if create:
                self.db.execute("PRAGMA journal_mode=DELETE")
                self.db.executescript(SCHEMA)
            if self.db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
                raise Refusal("JOURNAL_MODE_NOT_QUALIFIED")
            self.db.execute("PRAGMA synchronous=FULL")
            if self.db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Refusal("DATABASE_INTEGRITY_FAILURE")
            if self.db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise Refusal("SCHEMA_NOT_ADMITTED")
            if self.db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise Refusal("DATABASE_RELATIONAL_FAILURE")
            if self.db.execute("""SELECT 1 FROM tasks t LEFT JOIN receipts r ON r.task_id=t.id
                  WHERE (t.status='DONE_VERIFIED' AND (r.task_id IS NULL OR r.generation<>t.generation))
                     OR (t.status<>'DONE_VERIFIED' AND r.task_id IS NOT NULL) LIMIT 1""").fetchone():
                raise Refusal("DATABASE_RECEIPT_INVARIANT_FAILURE")
            for row in self.db.execute("""SELECT t.op,t.input,t.source_sha,t.expected,r.evidence
                   FROM tasks t JOIN receipts r ON r.task_id=t.id"""):
                try:
                    e = json.loads(row["evidence"])
                    valid = (
                        isinstance(e, dict)
                        and set(e) == {"op","input","expected","result","source_sha256","source_bytes"}
                        and e["op"] == row["op"]
                        and e["input"] == row["input"]
                        and e["source_sha256"] == row["source_sha"]
                        and canonical(e["expected"]) == row["expected"]
                        and canonical(e["result"]) == row["expected"]
                        and type(e["source_bytes"]) is int
                        and 0 <= e["source_bytes"] <= MAX_BYTES
                    )
                except (ValueError, TypeError, KeyError):
                    valid = False
                if not valid:
                    raise Refusal("RECEIPT_EVIDENCE_INVARIANT_FAILURE")
            for row in self.db.execute("SELECT id FROM tasks"):
                self.provenance(row["id"])

        except BaseException:
            self.db.close()
            raise

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @contextmanager
    def tx(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.execute("COMMIT")
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def event(self, kind, task_id=None, **detail):
        self.db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",
                        (time.time(), kind, task_id, canonical(detail)))

    def submit(self, project, op, name, expected, source_sha, label="", priority=0, capability="local", *, origin=None, observed_event_count=None):
        if not SAFE_NAME.fullmatch(project) or not SAFE_NAME.fullmatch(name):
            raise Refusal("INVALID_ID_OR_INPUT")
        if op not in OPS or capability not in CAPS or type(priority) is not int:
            raise Refusal("OPERATION_OR_CAPABILITY_NOT_ALLOWLISTED")
        if not isinstance(source_sha, str) or not re.fullmatch(r"[a-f0-9]{64}", source_sha):
            raise Refusal("INVALID_SOURCE_HASH")
        if op == "sha256":
            if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
                raise Refusal("INVALID_EXPECTED_HASH")
        elif type(expected) is not int or expected < 0:
            raise Refusal("INVALID_EXPECTED_COUNT")
        # Same frozen input is one operation. Changing the expected answer or capability
        # does not create another independently creditable task.
        ident = digest(canonical([project, op, name, source_sha]).encode())
        if origin is not None:
            if (not isinstance(origin, dict) or set(origin)!={"kind","commit","manifest_blob","source_blob","source_name","source_sha"}
                    or origin["kind"]!="git-synthetic" or origin["source_sha"]!=source_sha
                    or any(not isinstance(origin[k],str) or not re.fullmatch(r"[a-f0-9]{40}",origin[k]) for k in ("commit","manifest_blob","source_blob"))
                    or not isinstance(origin["source_name"],str) or not SAFE_NAME.fullmatch(origin["source_name"])):
                raise Refusal("INVALID_GIT_ORIGIN")
            if type(observed_event_count) is not int or observed_event_count<0:
                raise Refusal("MISSING_ADMISSION_CAS")
        with self.tx():
            if origin is not None:
                if self.db.execute("SELECT count(*) FROM events").fetchone()[0]!=observed_event_count:
                    raise Refusal("STALE_QUEUE_SNAPSHOT")
                if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                    raise Refusal("GLOBAL_STOP")
                p=self.db.execute("SELECT stopped FROM projects WHERE id=?",(project,)).fetchone()
                if p and p["stopped"]:
                    raise Refusal("PROJECT_STOP")
            self.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project,))
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (ident, project, op, name, source_sha, canonical(expected), label, priority, capability, "PENDING"))
            if not cursor.rowcount:
                existing = self.db.execute("SELECT expected,capability FROM tasks WHERE id=?", (ident,)).fetchone()
                if existing["expected"] != canonical(expected) or existing["capability"] != capability:
                    raise Refusal("CONFLICTING_ADMISSION")
                if origin is not None:
                    old=self.provenance(ident)
                    if old is None or any(old.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob")):
                        raise Refusal("ORIGIN_NOT_BOUND")
                return {"status": "NO_CHANGE_REQUIRED", "task_id": ident}
            self.event("SUBMITTED", ident, **({"origin":origin,"origin_sha256":digest(canonical(origin).encode())} if origin is not None else {}))
        return {"status": "PENDING", "task_id": ident}

    def provenance(self, task_id):
        rows=self.db.execute("SELECT detail FROM events WHERE task_id=? AND kind='SUBMITTED'",(task_id,)).fetchall()
        if len(rows)!=1:
            raise Refusal("ADMISSION_EVENT_INVARIANT_FAILURE")
        try:
            detail=json.loads(rows[0]["detail"])
            if detail=={}:
                return None
            if (not isinstance(detail,dict) or set(detail)!={"origin","origin_sha256"}
                    or not isinstance(detail["origin"],dict)
                    or digest(canonical(detail["origin"]).encode())!=detail["origin_sha256"]):
                raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE")
            return detail["origin"]
        except (ValueError,TypeError,KeyError) as exc:
            raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE") from exc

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
                # A stale worker cannot finalize after STOP, even after resume.
                self.db.execute("UPDATE tasks SET status='PENDING', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_REVOKED' WHERE status='LEASED'" + where, args)
            self.event("STOP" if value else "RESUME", project=project)

    def unpark(self, capability):
        if capability not in CAPS:
            raise Refusal("UNKNOWN_CAPABILITY")
        with self.tx():
            n = self.db.execute("UPDATE tasks SET status='PENDING',reason=NULL WHERE status='PARK' AND reason='CAPABILITY_UNAVAILABLE' AND capability=?", (capability,)).rowcount
            self.event("CAPABILITY_RESTORED", count=n, capability=capability)
        return n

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

    def renew(self, lease, seconds=30.0, *, now=None):
        if not 0 < seconds <= 3600:
            raise Refusal("INVALID_LEASE")
        with self.tx():
            now = time.time() if now is None else now
            row = self._active(lease, now)
            self.db.execute("UPDATE tasks SET lease_until=? WHERE id=?", (now+seconds, row["id"]))
            self.event("HEARTBEAT", row["id"], generation=row["generation"])
            return now+seconds

    def _terminal(self, row, state, reason, evidence=None):
        self.db.execute("UPDATE tasks SET status=?,owner=NULL,lease_until=NULL,reason=? WHERE id=?", (state, reason, row["id"]))
        if state == "DONE_VERIFIED":
            self.db.execute("INSERT INTO receipts VALUES(?,?,?,?)",
                            (row["id"], row["generation"], canonical(evidence), time.time()))
        self.event(state, row["id"], reason=reason, generation=row["generation"])
        return {"status": state, "task_id": row["id"], "reason": reason}

    def finish(self, lease, proposal, *, now=None):
        with self.tx():
            row = self._active(lease, time.time() if now is None else now)
            try:
                actual = observe(self.fixtures, row["op"], row["input"])
            except (Refusal, OSError):
                return self._terminal(row, "BLOCK", "SOURCE_UNAVAILABLE")
            try:
                matching = isinstance(proposal, dict) and canonical(actual) == canonical(proposal)
            except (TypeError, ValueError):
                matching = False
            if not matching:
                return self._terminal(row, "BLOCK", "PROPOSAL_MISMATCH")
            if actual["source_sha256"] != row["source_sha"]:
                return self._terminal(row, "BLOCK", "SOURCE_HASH_MISMATCH")
            if canonical(actual["result"]) != row["expected"]:
                return self._terminal(row, "BLOCK", "EXPECTED_RESULT_MISMATCH")
            if now is None:
                self._active(lease, time.time())
            evidence = {"op": row["op"], "input": row["input"], "expected": json.loads(row["expected"]), **actual}
            return self._terminal(row, "DONE_VERIFIED", None, evidence)

    def run_once(self, owner="local-worker", available=("local",), *, _observe_claim=None):
        # Private trusted-controller seam for synthetic observations only.
        # The callback cannot replace the Store's independent fixture verification.
        if _observe_claim is not None and not callable(_observe_claim):
            raise Refusal("DOCUMENT_OBSERVER_INVALID")
        lease = self.claim(owner, available=available)
        if lease is None:
            return {"status": "STOP" if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0] else "IDLE_NO_ADMISSIBLE_WORK"}
        try:
            proposal = (observe(self.fixtures, lease["op"], lease["input"])
                        if _observe_claim is None else _observe_claim(dict(lease)))
        except (Refusal, OSError):
            proposal = None
        return self.finish(lease, proposal)

    def simulate_quota(self, units):
        # Test-only accounting. This does not grant network access.
        if type(units) is not int or units <= 0:
            raise Refusal("INVALID_QUOTA_REQUEST")
        with self.tx():
            n = self.db.execute("UPDATE quota SET remaining=remaining-? WHERE name='synthetic' AND remaining>=?", (units, units)).rowcount
            self.event("SIMULATED_QUOTA_RESERVED" if n else "SIMULATED_QUOTA_EXHAUSTED", units=units)
            return "SIMULATED_RESERVED" if n else "BLOCK_QUOTA"

    def status(self):
        # A coherent read snapshot, not an assortment of independent snapshots.
        self.db.execute("BEGIN")
        try:
            snapshot = self._snapshot()
            self.db.execute("COMMIT")
            return snapshot
        except BaseException:
            self.db.execute("ROLLBACK")
            raise

    def _snapshot(self):
        return {"global_stop": bool(self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]),
                "projects": [dict(r) for r in self.db.execute("SELECT * FROM projects ORDER BY id")],
                "tasks": [dict(r) for r in self.db.execute("SELECT * FROM tasks ORDER BY project,id")],
                "receipts": [dict(r) for r in self.db.execute("SELECT * FROM receipts ORDER BY task_id")],
                "event_count": self.db.execute("SELECT count(*) FROM events").fetchone()[0],
                "external_network": "NOT_IMPLEMENTED",
                "synthetic_quota_remaining": self.db.execute("SELECT remaining FROM quota WHERE name='synthetic'").fetchone()[0]}

    def backup(self, destination: Path):
        destination = Path(destination)
        destination.touch(mode=0o600, exist_ok=False)
        target = sqlite3.connect(destination)
        try:
            self.db.backup(target)
            if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise Refusal("BACKUP_INTEGRITY_FAILURE")
        finally:
            target.close()
        with Store(destination, self.fixtures):
            pass
        return destination
