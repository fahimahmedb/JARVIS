"""DEV-only compatibility check for a closed disposable ordinary Store backup.

This read-only inspection never authorizes a live upgrade or changes a task.
The caller must produce a consistent standalone backup after quiescing its
source. A missing sidecar by itself does not attest physical quiescence.
"""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import sys

def refuse(reason):
    return {"scope": "closed disposable backup", "status": "BLOCK", "reason": reason,
            "state_changed": False, "admit_upgrade": False}

def inspect_snapshot(path):
    path = Path(path)
    try:
        if path.resolve(strict=True) != path or path.suffix != ".sqlite":
            return refuse("INVALID_SNAPSHOT_PATH")
        st, dir_st = path.lstat(), path.parent.lstat()
        if (not stat.S_ISREG(st.st_mode) or st.st_uid != os.geteuid()
                or not stat.S_ISDIR(dir_st.st_mode) or dir_st.st_uid != os.geteuid()
                or stat.S_IMODE(dir_st.st_mode) != 0o700):
            return refuse("SNAPSHOT_NOT_PRIVATE_REGULAR")
        if any(os.path.lexists(str(path)+suffix) for suffix in ("-wal", "-shm", "-journal")):
            return refuse("SNAPSHOT_NOT_STANDALONE")
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            control = db.execute("SELECT id, stopped FROM control").fetchall()
            if control != [(1, 1)]:
                return refuse("DURABLE_STOP_REQUIRED")
            live, ambiguous = db.execute(
                "SELECT coalesce(sum(status='LEASED'),0), "
                "coalesce(sum(status='PENDING' AND reason='STOP_REVOKED'),0) FROM tasks"
            ).fetchone()
        if live:
            return refuse("LEASES_NOT_QUIESCED")
        if ambiguous:
            return refuse("LEGACY_STOP_AMBIGUITY_UNRECONCILED")
        return {"scope": "closed disposable backup", "status": "NO_LEGACY_STOP_AMBIGUITY_OBSERVED",
                "state_changed": False, "admit_upgrade": False}
    except (OSError, sqlite3.Error, ValueError):
        return refuse("SNAPSHOT_INVALID")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("inspect only an exact, private disposable .sqlite snapshot")
    result = inspect_snapshot(Path(sys.argv[1]).absolute())
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(2 if result["status"] == "BLOCK" else 0)
