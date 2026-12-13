"""DEV only: pinned closed native-board read; not an auth provider or live reader."""
from dataclasses import dataclass
from pathlib import Path
from contextlib import closing
import hashlib, os, sqlite3, stat, time

@dataclass(frozen=True)
class ReadGrant:
    scope: tuple[str, str, str]  # board, project, tenant; controller-owned
    root: Path                 # sealed fixture root, never request-derived
    source_sha256: str
    captured_at: int
    device: int
    inode: int


def _sealed(path, directory=False):
    s = path.lstat()
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (path.resolve(strict=True) != path or not kind(s.st_mode)
            or s.st_uid != 0 or s.st_mode & 0o022 or os.access(path, os.W_OK)):
        raise PermissionError("unsealed fixture")
    return s


def _source(grant):
    _sealed(grant.root, True)
    p = grant.root / "board.db"
    s = _sealed(p)
    if (s.st_dev, s.st_ino) != (grant.device, grant.inode) or not 100 <= s.st_size <= 16*1024*1024:
        raise PermissionError("source identity")
    if any(os.path.lexists(str(p)+suffix) for suffix in ("-wal", "-shm", "-journal")):
        raise PermissionError("sidecars not admitted")
    raw = p.read_bytes()
    if (raw[:16] != b"SQLite format 3\x00" or raw[18:20] != b"\x01\x01"
            or hashlib.sha256(raw).hexdigest() != grant.source_sha256):
        raise PermissionError("not pinned closed rollback database")
    return p


def _stop(root, name):
    p = root / name
    _sealed(p, True)
    sentinel = p / "ESTOP"
    try:
        _sealed(sentinel)
    except FileNotFoundError:
        return "ABSENT_OBSERVED"
    return "PRESENT_OBSERVED"


def read_status(grant, requested_scope):
    """Caller authenticates and supplies trusted grant; no request path or writer."""
    unavailable = {"source": "UNAVAILABLE", "execution": "UNKNOWN",
                   "stop_barrier": "UNKNOWN", "quiescence": "UNKNOWN"}
    try:
        if (type(grant) is not ReadGrant or type(requested_scope) is not tuple
                or type(grant.scope) is not tuple or len(grant.scope) != 3
                or not all(type(v) is str and v.strip() for v in grant.scope)
                or requested_scope != grant.scope or type(grant.captured_at) is not int
                or not 0 < grant.captured_at <= int(time.time()) or os.geteuid() == 0):
            return unavailable
        p = _source(grant)
        before = tuple(_stop(grant.root, n) for n in ("fleet", "profile"))
        with closing(sqlite3.connect(p.as_uri()+"?mode=ro", uri=True, timeout=1)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN")
            # Reuse the native initialized-board sentinel, without connect()/init_db().
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tasks' LIMIT 1").fetchone() is None:
                return unavailable
            rows = db.execute("SELECT id,status,priority,block_kind,current_run_id FROM tasks WHERE project_id=? AND tenant=? ORDER BY id LIMIT 101", grant.scope[1:]).fetchall()
        _source(grant)
        after = tuple(_stop(grant.root, n) for n in ("fleet", "profile"))
        if before != after or len(rows) > 100:
            return unavailable
        return {**unavailable, "source": "PINNED_CLOSED_DEV", "scope": grant.scope,
                "source_sha256": grant.source_sha256, "captured_at": grant.captured_at,
                "observed_at": int(time.time()), "freshness": "UNKNOWN",
                "fleet_sentinel": after[0], "profile_sentinel": after[1],
                "raw_tasks": rows, "verified_completion": "UNKNOWN"}
    except (OSError, sqlite3.Error, ValueError, TypeError, AttributeError):
        return unavailable
