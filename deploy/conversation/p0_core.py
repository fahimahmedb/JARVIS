from __future__ import annotations

import hashlib
import json
import os
import stat
import re
import sqlite3
import time
import threading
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
# Proven local read-only operations with zero external side effects.
# Only these may be retried automatically after LEASE_EXPIRED (up to MAX_ATTEMPTS).
LOCAL_READONLY_IDEMPOTENT_OPS = frozenset({"sha256", "line_count"})
OPS = set(LOCAL_READONLY_IDEMPOTENT_OPS)
# Separate from OPS: the legacy/general submit endpoint cannot mint this type.
_AUTH_DOC_OP = "authorized_document_read"
CAPS = {"local", "mac"}
MAX_ATTEMPTS = 3
_D04_BOUND = "D04_FIXTURE_BUNDLE_BOUND"
_D04_ATTEMPT = "D04_FIXTURE_ATTEMPT"
_D04_QUEUED = "D04_FIXTURE_QUEUE_ENROLLED"
_D04_CATALOG = "D04_FIXTURE_CATALOG_ENROLLED"
_D04_PRECLAIM = "D04_FIXTURE_PRECLAIM_RESERVED"
_D04_REVIEW = "D04_FIXTURE_REVIEWED"
_D04_RENDER = "D04_FIXTURE_RENDERED"
_D04_LOCAL = "D04_DEV_LOCAL_CHECK_ONLY"
_D04_MARKERS = (_D04_ATTEMPT, _D04_BOUND, _D04_REVIEW, _D04_RENDER)
_D04_ROW_INTENT = "D04_FIXTURE_BOUND_REQUIRES_RECONCILIATION"
_D04_AMBIGUOUS = "DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN"
_D04_CITATION_REQUIRED = "DOCUMENT_BUNDLE_CITATION_REQUIRED"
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
            row = self._store._scope_active(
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
        # No restored database, even an intact older snapshot, grants a fresh
        # multi-document dispatch. Ordinary queue and archive reads are separate.
        self._created_here = create is True
        self._scope_path = self.path.resolve(strict=True)
        scope_stat = self._scope_path.stat(follow_symlinks=False)
        self._scope_identity = (scope_stat.st_dev, scope_stat.st_ino)
        self._scope_gate = threading.RLock()
        self._scope_db = None
        self._scope_closed = False
        self._scope_invalid = False
        self._scope_tx_active = False
        self._scope_tx_cookie = None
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
            for row in self.db.execute("""SELECT t.*,r.evidence
                   FROM tasks t JOIN receipts r ON r.task_id=t.id"""):
                try:
                    e = json.loads(row["evidence"])
                    if row["op"] == _AUTH_DOC_OP:
                        from .authorized_documents import validate_receipt, validate_row
                        req = validate_row(row, self.provenance(row["id"]))
                        validate_receipt(e, row, req)
                        if canonical(e) != row["evidence"]:
                            raise Refusal("DOCUMENT_RECEIPT_INVARIANT_FAILURE")
                        continue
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
            held = self._fixture_catalog()
            for row in self.db.execute("SELECT * FROM tasks"):
                origin = self.provenance(row["id"])
                pin = self._fixture_queue_contract(row)
                if (pin is not None) != (row["project"] in held):
                    raise Refusal("D04_CATALOG_ROW_MISMATCH")
                if row["op"] == _AUTH_DOC_OP:
                    from .authorized_documents import validate_row
                    validate_row(row, origin)
                    if pin is not None:
                        raise Refusal("DOCUMENT_AUTHORIZED_ORIGIN_MISMATCH")
                elif origin is not None and origin.get("kind") != "git-synthetic":
                    raise Refusal("ORIGIN_EVIDENCE_INVARIANT_FAILURE")
                if row["status"] == "DONE_VERIFIED" and self._d04_fixture_bound(row):
                    from .document_service import verify_local_archive
                    verify_local_archive(self, row["id"])

        except BaseException:
            self.db.close()
            raise

    def close(self):
        with self._scope_gate:
            self.db.close()
            self._scope_closed = True
            if self._scope_db is not None:
                self._scope_db.close()
                self._scope_db = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    @contextmanager
    def tx(self):
        with self._scope_gate:
            self.db.execute("BEGIN IMMEDIATE")
            self._scope_tx_active = True
            # A local publication/citation scope must end with this exact transaction.
            self._scope_tx_cookie = object()
            try:
                yield
                self.db.execute("COMMIT")
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            finally:
                self._scope_tx_cookie = None
                self._scope_tx_active = False

    def event(self, kind, task_id=None, **detail):
        self.db.execute("INSERT INTO events(at,kind,task_id,detail) VALUES(?,?,?,?)",
                        (time.time(), kind, task_id, canonical(detail)))

    def submit(self, project, op, name, expected, source_sha, label="", priority=0, capability="local", *, origin=None, observed_event_count=None,
               _fixture_queue_sha256=None, _fixture_catalog_projects=None):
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
        if _fixture_queue_sha256 is not None:
            if (origin is None or not self._created_here or capability != "local"
                    or type(_fixture_queue_sha256) is not str
                    or re.fullmatch(r"[a-f0-9]{64}", _fixture_queue_sha256) is None
                    or type(_fixture_catalog_projects) is not tuple
                    or not 1 <= len(_fixture_catalog_projects) <= 10
                    or any(type(p) is not str or not SAFE_NAME.fullmatch(p) for p in _fixture_catalog_projects)
                    or project not in _fixture_catalog_projects
                    or _fixture_catalog_projects != tuple(sorted(set(_fixture_catalog_projects)))):
                raise Refusal("D04_QUEUE_ENROLMENT_REFUSED")
        elif _fixture_catalog_projects is not None:
            raise Refusal("D04_QUEUE_ENROLMENT_REFUSED")
        with self.tx():
            if origin is not None:
                if self.db.execute("SELECT count(*) FROM events").fetchone()[0]!=observed_event_count:
                    raise Refusal("STALE_QUEUE_SNAPSHOT")
                if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0]:
                    raise Refusal("GLOBAL_STOP")
                p=self.db.execute("SELECT stopped FROM projects WHERE id=?",(project,)).fetchone()
                if p and p["stopped"]:
                    raise Refusal("PROJECT_STOP")
            held = self._fixture_catalog()
            if _fixture_queue_sha256 is not None:
                if held and held != _fixture_catalog_projects:
                    raise Refusal("D04_CATALOG_CHANGED")
                if not held and self.db.execute("SELECT 1 FROM tasks LIMIT 1").fetchone() is not None:
                    raise Refusal("D04_CATALOG_NOT_FRESH")
            elif project in held:
                raise Refusal("D04_CATALOG_RESERVED")
            self.db.execute("INSERT OR IGNORE INTO projects(id) VALUES(?)", (project,))
            cursor = self.db.execute(
                "INSERT OR IGNORE INTO tasks(id,project,op,input,source_sha,expected,label,priority,capability,status,reason) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (ident, project, op, name, source_sha, canonical(expected), label, priority, capability, "PENDING",
                 _D04_PRECLAIM if _fixture_queue_sha256 is not None else None))
            if not cursor.rowcount:
                if _fixture_queue_sha256 is not None:
                    # An ordinary task or another reserved contract cannot be
                    # converted or relabelled into this fixture order.
                    raise Refusal("D04_QUEUE_ALREADY_EXISTS")
                existing = self.db.execute("SELECT expected,capability FROM tasks WHERE id=?", (ident,)).fetchone()
                if existing["expected"] != canonical(expected) or existing["capability"] != capability:
                    raise Refusal("CONFLICTING_ADMISSION")
                if origin is not None:
                    old=self.provenance(ident)
                    if old is None or any(old.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob")):
                        raise Refusal("ORIGIN_NOT_BOUND")
                return {"status": "NO_CHANGE_REQUIRED", "task_id": ident}
            if _fixture_queue_sha256 is not None and not held:
                self.event(_D04_CATALOG, projects=list(_fixture_catalog_projects))
            self.event("SUBMITTED", ident, **({"origin":origin,"origin_sha256":digest(canonical(origin).encode())} if origin is not None else {}))
            if _fixture_queue_sha256 is not None:
                self.event(_D04_QUEUED, ident, contract_sha256=_fixture_queue_sha256)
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

    def _quarantine_legacy_stop_locked(self, where="", args=(), *, running_only=False):
        """A retained legacy STOP marker is evidence, not permission to retry.

        Only call from the resume/claim writer transaction. Merely opening,
        reviewing or backing up an older Store must not mutate it.
        """
        if not self.db.in_transaction:
            raise Refusal("LEGACY_STOP_RECONCILIATION_REQUIRES_TRANSACTION")
        if running_only:
            where += " AND EXISTS (SELECT 1 FROM projects p WHERE p.id=tasks.project AND p.stopped=0)"
        rows = self.db.execute(
            "SELECT id,generation FROM tasks WHERE status='PENDING' AND reason='STOP_REVOKED'"
            + where + " ORDER BY project,id", args).fetchall()
        for row in rows:
            self.db.execute("UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, "
                            "generation=generation+1, reason='STOP_EFFECT_OUTCOME_UNKNOWN' WHERE id=?",
                            (row["id"],))
            self.event("BLOCK", row["id"], reason="STOP_EFFECT_OUTCOME_UNKNOWN",
                       generation=row["generation"]+1, reconciled_marker="STOP_REVOKED")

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
                # A lease may already have produced an external effect without a durable receipt.
                # Quarantine it; RESUME must not automatically retry an ambiguous effect.
                self.db.execute("UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, generation=generation+1, reason='STOP_EFFECT_OUTCOME_UNKNOWN' WHERE status='LEASED'" + where, args)
            else:
                # A database stopped by an older worker can retain PENDING
                # tasks whose outcome is unknown. Block these before making
                # any resumed work visible to concurrent workers.
                self._quarantine_legacy_stop_locked(where, args)
            self.event("STOP" if value else "RESUME", project=project)

    def unpark(self, capability):
        if capability not in CAPS:
            raise Refusal("UNKNOWN_CAPABILITY")
        with self.tx():
            n = self.db.execute("UPDATE tasks SET status='PENDING',reason=NULL WHERE status='PARK' AND reason='CAPABILITY_UNAVAILABLE' AND capability=?", (capability,)).rowcount
            self.event("CAPABILITY_RESTORED", count=n, capability=capability)
        return n

    def _fixture_catalog(self):
        rows = self.db.execute("SELECT task_id,detail FROM events WHERE kind=?", (_D04_CATALOG,)).fetchall()
        if not rows:
            return ()
        try:
            if len(rows) != 1 or rows[0]["task_id"] is not None:
                raise Refusal("D04_CATALOG_MARKER_MISMATCH")
            raw = rows[0]["detail"]
            projects = json.loads(raw)["projects"]
            if (type(projects) is not list or not 1 <= len(projects) <= 10
                    or any(type(p) is not str or not SAFE_NAME.fullmatch(p) for p in projects)
                    or projects != sorted(set(projects)) or raw != canonical({"projects": projects})):
                raise Refusal("D04_CATALOG_MARKER_MISMATCH")
            return tuple(projects)
        except (ValueError, KeyError, TypeError) as exc:
            raise Refusal("D04_CATALOG_MARKER_MISMATCH") from exc

    def _fixture_queue_contract(self, row):
        records = self.db.execute("SELECT detail FROM events WHERE task_id=? AND kind=?",
                                  (row["id"], _D04_QUEUED)).fetchall()
        tagged = row["reason"] == _D04_PRECLAIM
        if ((row["status"] == "PENDING" and tagged != bool(records))
                or (tagged and row["status"] != "PENDING")):
            raise Refusal("D04_QUEUE_MARKER_MISMATCH")
        if not records:
            return None
        try:
            if len(records) != 1 or row["project"] not in self._fixture_catalog():
                raise Refusal("D04_QUEUE_MARKER_MISMATCH")
            raw = records[0]["detail"]
            value = json.loads(raw)
            sha = value["contract_sha256"]
            if (type(sha) is not str or re.fullmatch(r"[a-f0-9]{64}", sha) is None
                    or raw != canonical({"contract_sha256": sha})):
                raise Refusal("D04_QUEUE_MARKER_MISMATCH")
            return sha
        except (ValueError, KeyError, TypeError) as exc:
            raise Refusal("D04_QUEUE_MARKER_MISMATCH") from exc

    def _d04_fixture_bound(self, row):
        # Either surviving local marker forbids ordinary credit/replay; neither
        # is a trusted approval. This cannot identify an older complete snapshot.
        return row["reason"] in (_D04_ROW_INTENT, _D04_LOCAL, _D04_PRECLAIM) or self.db.execute(
            "SELECT 1 FROM events WHERE task_id=? AND kind IN (?,?,?,?,?) LIMIT 1",
            (row["id"], _D04_QUEUED, *_D04_MARKERS)).fetchone() is not None

    def _quarantine_d04_fixture(self, row):
        self.db.execute("UPDATE tasks SET generation=generation+1 WHERE id=?", (row["id"],))
        self._terminal({"id": row["id"], "generation": row["generation"]+1},
                       "BLOCK", _D04_AMBIGUOUS)

    def _quarantine_authorized_document(self, row):
        if not self.db.in_transaction or row["op"] != _AUTH_DOC_OP or row["status"] != "LEASED":
            raise Refusal("DOCUMENT_ATTEMPT_IDENTITY_MISMATCH")
        self.db.execute("UPDATE tasks SET generation=generation+1 WHERE id=?", (row["id"],))
        return self._terminal({"id": row["id"], "generation": row["generation"]+1},
                              "BLOCK", "DOCUMENT_LEASE_EXPIRED_NO_REPLAY")

    def _fair_pending(self, where, args, *, first_only=False):
        # Shared selector; caller supplies only its trusted in-process lane.
        # The project's service turn is updated only by the committed claim.
        return self.db.execute("""
                SELECT t.* FROM tasks t JOIN projects p ON t.project=p.id
                WHERE t.status='PENDING' AND p.stopped=0
                  AND COALESCE(t.reason,'') != 'STOP_REVOKED' AND """+where+"""
                ORDER BY p.last_served ASC,t.priority DESC,t.id ASC"""
                + (" LIMIT 1" if first_only else ""), args)

    def claim(self, owner, seconds=30.0, available=("local",), *, now=None, allowed_projects=None,
              _required_task_id=None, _fixture_attempt=None, _fixture_queue_sha256=None, _require_queued=False,
              _authorized_documents=None, _authorized_schedule=None):
        if _authorized_schedule is not None:
            from .authorized_documents import AuthorizedDocumentSchedule
            if type(_authorized_schedule) is not AuthorizedDocumentSchedule or _authorized_documents is None:
                raise Refusal("DOCUMENT_ROUTE_CONFLICT")
        if _authorized_documents is not None:
            from .authorized_documents import AuthorizedDocuments, LEASE_OWNER
            if (type(_authorized_documents) is not AuthorizedDocuments or owner != LEASE_OWNER
                    or allowed_projects != (_authorized_documents.project,) or available != ("local",)
                    or now is not None or _required_task_id is not None or _fixture_attempt is not None
                    or _fixture_queue_sha256 is not None or _require_queued):
                raise Refusal("DOCUMENT_ROUTE_CONFLICT")
            _authorized_documents.assert_store(self)
        if _fixture_attempt is not None and (not self._created_here or _required_task_id is None
                or type(_fixture_attempt) is not str
                or re.fullmatch(r"[a-f0-9]{64}", _fixture_attempt) is None):
            raise Refusal("INVALID_DOCUMENT_ATTEMPT")
        if ((_fixture_queue_sha256 is not None and (_fixture_attempt is None
                  or type(_fixture_queue_sha256) is not str
                  or re.fullmatch(r"[a-f0-9]{64}", _fixture_queue_sha256) is None))
                or type(_require_queued) is not bool
                or (_require_queued and _fixture_queue_sha256 is None)):
            raise Refusal("D04_QUEUE_ROUTE_INVALID")
        if not SAFE_NAME.fullmatch(owner) or not 0 < seconds <= 3600 or not set(available) <= CAPS:
            raise Refusal("INVALID_LEASE")
        scoped=allowed_projects is not None
        if _required_task_id is not None and (not scoped
                or type(_required_task_id) is not str
                or re.fullmatch(r"[a-f0-9]{64}", _required_task_id) is None):
            raise Refusal("INVALID_REQUIRED_TASK")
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
            if _authorized_schedule is not None:
                _authorized_schedule._assert_selected_locked(self, _authorized_documents)
            held = self._fixture_catalog()
            local_exclusion = " AND project NOT IN (" + ",".join("?" for _ in held) + ")" if held else ""
            # Generic polling cannot reap or repurpose controlled work.
            generic_exclusion = local_exclusion if _fixture_queue_sha256 is None else ""
            generic_scope = held if _fixture_queue_sha256 is None else ()
            # The old controller might have resumed before this upgrade.
            # Do not let selection or capability parking erase the marker;
            # ordinary scoped workers still cannot touch the held catalog.
            self._quarantine_legacy_stop_locked(project_where+generic_exclusion,
                                                selection_args+generic_scope, running_only=True)
            if _authorized_documents is not None:
                _authorized_documents.assert_store(self)
            expiry_lane = (" AND op!=?" if _authorized_documents is None else " AND op=? AND id=?")
            expiry_args = ((_AUTH_DOC_OP,) if _authorized_documents is None else
                           (_AUTH_DOC_OP, _authorized_documents.task_id))
            expired = self.db.execute("SELECT * FROM tasks "
                "WHERE status='LEASED' AND lease_until<=?"+project_where+generic_exclusion+expiry_lane,
                (now,)+selection_args+generic_scope+expiry_args).fetchall()
            for row in expired:
                if row["op"] == _AUTH_DOC_OP:
                    from .authorized_documents import validate_row
                    origin = self.provenance(row["id"])
                    validate_row(row, origin)
                    if _authorized_documents._is_original_audience(origin):
                        # Even a read may have completed before the receipt.
                        # The admitting audience quarantines; no one retries.
                        self._quarantine_authorized_document(row)
                    continue
                if self._d04_fixture_bound(row):
                    self._quarantine_d04_fixture(row)
                    continue
                if row["op"] in LOCAL_READONLY_IDEMPOTENT_OPS:
                    status = "BLOCK" if row["attempts"] >= MAX_ATTEMPTS else "PENDING"
                    self.db.execute("UPDATE tasks SET status=?, owner=NULL, lease_until=NULL, reason='LEASE_EXPIRED' WHERE id=?", (status, row["id"]))
                    self.event("LEASE_EXPIRED", row["id"], next=status)
                else:
                    # Non-idempotent or unknown ops may have produced an external effect
                    # before persisting a receipt: quarantine permanently without retry.
                    self.db.execute(
                        "UPDATE tasks SET status='BLOCK', owner=NULL, lease_until=NULL, generation=generation+1, reason='EXPIRED_EFFECT_OUTCOME_UNKNOWN' WHERE id=?",
                        (row["id"],),
                    )
                    self.event("LEASE_EXPIRED", row["id"], next="BLOCK", reason="EXPIRED_EFFECT_OUTCOME_UNKNOWN")
            # An interrupted or older candidate may have already reaped a bound
            # row back to PENDING. Quarantine it before it can be selected again.
            pending_bound = self.db.execute(
                """SELECT id,generation FROM tasks WHERE status='PENDING'"""+project_where+generic_exclusion+"""
                   AND EXISTS (SELECT 1 FROM projects p WHERE p.id=tasks.project AND p.stopped=0)
                   AND (reason IN (?,?) OR EXISTS (
                        SELECT 1 FROM events e WHERE e.task_id=tasks.id AND e.kind IN (?,?,?,?)))
                """, selection_args+generic_scope+(_D04_ROW_INTENT,_D04_LOCAL,*_D04_MARKERS)).fetchall()
            for row in pending_bound:
                self._quarantine_d04_fixture(row)
            generic = """(t.op != ? AND COALESCE(t.reason,'') != ? AND NOT EXISTS (
                SELECT 1 FROM events e WHERE e.task_id=t.id AND e.kind=?))"""
            if held:
                generic = "(" + generic + " AND t.project NOT IN (" + ",".join("?" for _ in held) + "))"
            identity = (_AUTH_DOC_OP, _D04_PRECLAIM, _D04_QUEUED) + held
            if not scoped:
                unavailable = self.db.execute(
                    "SELECT t.id,t.capability FROM tasks t JOIN projects p ON t.project=p.id "
                    "WHERE t.status='PENDING' AND p.stopped=0 AND " + generic, identity).fetchall()
                for row in unavailable:
                    if row["capability"] not in available:
                        self.db.execute("UPDATE tasks SET status='PARK',reason='CAPABILITY_UNAVAILABLE' WHERE id=?", (row["id"],))
                        self.event("PARK", row["id"], reason="CAPABILITY_UNAVAILABLE")
            queue_where = generic if _fixture_queue_sha256 is None else "(" + generic + " OR t.id=?)"
            queue_args = identity if _fixture_queue_sha256 is None else identity+(_required_task_id,)
            if _authorized_documents is not None:
                queue_where = "(t.op=? AND t.id=? AND t.source_sha=?)"
                queue_args = (_AUTH_DOC_OP, _authorized_documents.task_id, _authorized_documents.request_sha256)
            row = self._fair_pending(queue_where + selection_where,
                                     queue_args + selection_args, first_only=True).fetchone()
            # This is compare-and-claim, not an override of the fair selector.
            # Refusal rolls back any expiry/park work from this attempt.
            if _required_task_id is not None and (row is None or row["id"] != _required_task_id):
                raise Refusal("DOCUMENT_PLAN_NOT_NEXT")
            if row is None:
                return None
            reservation = self._fixture_queue_contract(row)
            if (reservation is not None and reservation != _fixture_queue_sha256) or (
                    _require_queued and reservation is None):
                raise Refusal("D04_QUEUE_ORDER_MISMATCH")
            if _authorized_documents is not None:
                from .authorized_documents import DocumentClaimBlock, validate_row
                origin = self.provenance(row["id"])
                validate_row(row, origin)
                if not _authorized_documents._is_original_audience(origin):
                    # Another worker configuration is not a rejection of the
                    # owner's approval. Leave it queued and permit ordinary work.
                    return None
                if row["attempts"] or row["generation"] or row["reason"] is not None or reservation is not None:
                    raise Refusal("DOCUMENT_ATTEMPT_IDENTITY_MISMATCH")
                reason = _authorized_documents._before_claim_refusal(origin)
                now = time.time()  # native lease begins after approval verification
                if reason is None and not _authorized_documents._owner_grant_is_current(origin, now):
                    reason = "DOCUMENT_APPROVAL_EXPIRED_BEFORE_CLAIM"
                if reason is not None:
                    return DocumentClaimBlock(self._terminal(row, "BLOCK", reason))
            self.db.execute("UPDATE control SET seq=seq+1 WHERE id=1")
            seq = self.db.execute("SELECT seq FROM control WHERE id=1").fetchone()[0]
            self.db.execute("UPDATE projects SET last_served=? WHERE id=?", (seq, row["project"]))
            self.db.execute("UPDATE tasks SET status='LEASED',owner=?,generation=generation+1,lease_until=?,attempts=attempts+1,reason=NULL WHERE id=?",
                            (owner, now+seconds, row["id"]))
            if _fixture_attempt is not None:
                reason = _D04_PRECLAIM if reservation else None
                if row["attempts"] or row["generation"] or row["reason"] != reason:
                    raise Refusal("DOCUMENT_PLAN_NOT_NEXT")
                self.db.execute("UPDATE tasks SET reason=? WHERE id=?", (_D04_ROW_INTENT, row["id"]))
            result = dict(self.db.execute("SELECT * FROM tasks WHERE id=?", (row["id"],)).fetchone())
            self.event("LEASED", row["id"], owner=owner, generation=result["generation"])
            if _fixture_attempt is not None:
                # A crash even before bind must not cause an ordinary retry.
                self.event(_D04_ATTEMPT, row["id"], project=row["project"], owner=owner,
                           generation=result["generation"], attempt_id=_fixture_attempt)
            return result

    def _active(self, lease, now):
        return self._active_on(self.db, lease, now)

    @staticmethod
    def _active_on(db, lease, now):
        row = db.execute("""
            SELECT t.*,p.stopped AS project_stop,c.stopped AS global_stop
            FROM tasks t JOIN projects p ON t.project=p.id CROSS JOIN control c WHERE t.id=?
        """, (lease["id"],)).fetchone()
        if (row is None or row["status"] != "LEASED" or row["owner"] != lease["owner"]
                or row["generation"] != lease["generation"] or row["lease_until"] <= now
                or row["project_stop"] or row["global_stop"]):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return row

    def _scope_file_matches(self):
        try:
            st = self._scope_path.stat(follow_symlinks=False)
            return stat.S_ISREG(st.st_mode) and (st.st_dev, st.st_ino) == self._scope_identity
        except OSError:
            return False

    def _scope_file_guard(self):
        if self._scope_invalid or not self._scope_file_matches():
            self._scope_invalid = True
            raise Refusal("LEASE_SCOPE_DATABASE_IDENTITY")

    def _open_scope_reader(self):
        # Only the read-only connection is shared; all access is serialized by
        # _scope_gate. The original writer remains thread-affine.
        self._scope_file_guard()
        if sqlite3.threadsafety != 3:
            raise Refusal("LEASE_SCOPE_SQLITE_THREAD_MODE")
        if self._scope_db is None:
            reader = None
            try:
                reader = sqlite3.connect(
                    self._scope_path.as_uri() + "?mode=ro", uri=True,
                    timeout=0, isolation_level=None, check_same_thread=False,
                )
                reader.row_factory = sqlite3.Row
                reader.execute("PRAGMA query_only=ON")
                self._scope_file_guard()
                self._scope_db = reader
            except BaseException:
                if reader is not None:
                    reader.close()
                raise

    def _scope_active(self, lease, now):
        if not self._scope_gate.acquire(blocking=False):
            raise Refusal("LEASE_SCOPE_BUSY")
        try:
            if self._scope_closed or self._scope_tx_active or self._scope_db is None:
                raise Refusal("LEASE_SCOPE_UNAVAILABLE")
            self._scope_file_guard()
            # No transaction or cursor persists across polls.
            row = self._active_on(self._scope_db, lease, now)
            self._scope_file_guard()
            if row["lease_until"] <= time.time():
                raise Refusal("STALE_OR_STOPPED_LEASE")
            return row
        except (sqlite3.Error, OSError) as exc:
            raise Refusal("LEASE_SCOPE_UNAVAILABLE") from exc
        finally:
            self._scope_gate.release()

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
        with self._scope_gate:
            if self._scope_closed or self._scope_tx_active or self.db.in_transaction:
                raise Refusal("LEASE_SCOPE_UNAVAILABLE")
            try:
                self._open_scope_reader()
                self._scope_active(lease, time.time())
            except (sqlite3.Error, OSError) as exc:
                raise Refusal("LEASE_SCOPE_UNAVAILABLE") from exc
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

    def finish(self, lease, proposal, *, now=None, _reviewed=None):
        with self.tx():
            row = self._active(lease, time.time() if now is None else now)
            if row["op"] == _AUTH_DOC_OP:
                raise Refusal("AUTHORIZED_DOCUMENT_REVIEW_REQUIRED")
            # Only a consumed, independently reviewed fixture can release its
            # original local check. An ordinary proposal can never stand in.
            if _reviewed is not None:
                from .document_service import _Attempt
                if type(_reviewed) is not _Attempt or now is not None:
                    raise Refusal(_D04_CITATION_REQUIRED)
                _reviewed.assert_locked(self, lease)
            elif self._d04_fixture_bound(row):
                return self._terminal(row, "BLOCK", _D04_CITATION_REQUIRED)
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
            if _reviewed is not None:
                _reviewed.archive_locked(self, lease, evidence)
                self._active(lease, time.time())
                return self._terminal(row, "DONE_VERIFIED", _D04_LOCAL, evidence)
            return self._terminal(row, "DONE_VERIFIED", None, evidence)

    def run_once(self, owner="local-worker", available=("local",), *, _prepare_claim=None,
                 _allowed_projects=None, _required_task_id=None, _service=None):
        if _service is not None:
            from .document_service import _Attempt
            if (type(_service) is not _Attempt or _prepare_claim is not None
                    or _required_task_id is None or _allowed_projects is None):
                raise Refusal("INVALID_DOCUMENT_ATTEMPT")
            _service.ready(self, owner, _required_task_id)
        if _prepare_claim is not None and not callable(_prepare_claim):
            raise Refusal("DOCUMENT_OBSERVER_INVALID")
        if _required_task_id is not None and ((_prepare_claim is None and _service is None)
                                              or _allowed_projects is None):
            raise Refusal("INVALID_REQUIRED_TASK")
        try:
            if _required_task_id is not None:
                kwargs = {} if _service is None else {"_fixture_attempt": _service.attempt_id,
                    "_fixture_queue_sha256": _service.queue_contract if _service.mission.require_queued else None,
                    "_require_queued": _service.mission.require_queued}
                lease = self.claim(owner, available=available, allowed_projects=_allowed_projects,
                                   _required_task_id=_required_task_id, **kwargs)
            else:
                lease = (self.claim(owner, available=available) if _allowed_projects is None else
                         self.claim(owner, available=available, allowed_projects=_allowed_projects))
        except Refusal as exc:
            if _required_task_id is None or str(exc) != "DOCUMENT_PLAN_NOT_NEXT":
                raise
            return {"status": "DEFERRED_DOCUMENT_PLAN_NOT_NEXT", "task_id": _required_task_id}
        if lease is None:
            return {"status": "STOP" if self.db.execute("SELECT stopped FROM control WHERE id=1").fetchone()[0] else "IDLE_NO_ADMISSIBLE_WORK"}
        try:
            if _service is not None:
                return _service.consume(lease)
            if _prepare_claim is None:
                try:
                    proposal = observe(self.fixtures, lease["op"], lease["input"])
                except (Refusal, OSError):
                    proposal = None
            else:
                try:
                    observer = _prepare_claim(dict(lease))
                    if not callable(observer):
                        raise Refusal("DOCUMENT_OBSERVER_INVALID")
                except (Refusal, OSError, ValueError, TypeError):
                    # Only the trusted preparation phase can attest no observer was invoked.
                    with self.tx():
                        row = self._active(lease, time.time())
                        if row["project"] != lease["project"]:
                            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
                        return self._terminal(row, "BLOCK", "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
                try:
                    proposal = observer()
                except (Refusal, OSError):
                    proposal = None
            return self.finish(lease, proposal)
        except Refusal as exc:
            if str(exc) != "STALE_OR_STOPPED_LEASE":
                raise
            # STOP or an expired D04 binding may have quarantined this exact lease.
            # Report only the already-persisted outcome; never finish or retry it.
            row = self.db.execute("""
                SELECT t.status,t.reason,t.generation,t.owner,t.lease_until,
                       c.stopped AS global_stop
                FROM tasks t CROSS JOIN control c
                WHERE t.id=? AND c.id=1
            """, (lease["id"],)).fetchone()
            if (row is None or row["status"] != "BLOCK"
                    or row["reason"] not in {"STOP_EFFECT_OUTCOME_UNKNOWN", _D04_AMBIGUOUS, "EXPIRED_EFFECT_OUTCOME_UNKNOWN"}
                    or row["generation"] != lease["generation"] + 1
                    or row["owner"] is not None or row["lease_until"] is not None):
                raise
            return {"status": "STOP" if row["global_stop"] else "BLOCK",
                    "task_id": lease["id"], "reason": row["reason"]}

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
