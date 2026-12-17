"""DEV: inspect one project in a closed, isolated SQLite backup, without authority."""
import sqlite3
from pathlib import Path
from jarvis.core import SAFE_NAME, Store
from jarvis.document_service import verify_local_archive

def inspect_backup(path, *, project):
    """No proof outside the copy is required; all findings remain local."""
    if type(project) is not str or not SAFE_NAME.fullmatch(project):
        raise ValueError("PROJECT_REQUIRED")
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("CLOSED_COPY_REQUIRED")
    path = path.resolve(strict=True)
    def stamp():
        if any(Path(str(path)+s).exists() for s in ("-wal","-shm","-journal")):
            raise ValueError("CLOSED_COPY_REQUIRED")
        st = path.stat()
        return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    before = stamp()
    db = sqlite3.connect(path.as_uri()+"?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("COPY_INTEGRITY")
        guard = db.execute("""SELECT p.stopped,c.stopped FROM projects p CROSS JOIN control c
            WHERE p.id=? AND c.id=1""", (project,)).fetchone()
        if guard is None:
            raise ValueError("PROJECT_NOT_IN_COPY")
        report = {"scope":"COPY_ONLY","stopped_in_copy":any(guard),"tasks":[],
                  "authority_granted":False,"resume_allowed":False,"replay_allowed":False}
        proxy = object.__new__(Store)
        proxy.db = db
        for row in db.execute("SELECT id,project,status,reason FROM tasks WHERE project=? ORDER BY id", (project,)):
            marker = db.execute("SELECT 1 FROM events WHERE task_id=? AND kind=? LIMIT 1",
                                 (row["id"], "D04_FIXTURE_QUEUE_ENROLLED")).fetchone()
            status = "NO_COMPLETED_DOCUMENT_EVIDENCE"
            if row["status"] == "PENDING" and marker:
                proxy._fixture_queue_contract(row)
                status = "RESERVED_NOT_LEASED" if not db.execute(
                    "SELECT 1 FROM events WHERE task_id=? AND kind='LEASED'", (row["id"],)).fetchone() else "PRIOR_LEASE_UNRESOLVED"
            elif row["status"]=="DONE_VERIFIED" and row["reason"]=="D04_DEV_LOCAL_CHECK_ONLY":
                try:
                    verify_local_archive(proxy,row["id"])
                    status = "DOCUMENT_RECORDS_LOCALLY_CONSISTENT_UNATTESTED"
                except (ValueError, RuntimeError, sqlite3.Error):
                    status = "DOCUMENT_RECORDS_INCONSISTENT"
            elif row["status"] in ("LEASED","UNKNOWN","BLOCK"):
                status = "NO_VERIFIED_COMPLETION"
            report["tasks"].append({"task_id":row["id"],"finding":status})
    finally:
        db.close()
    if stamp()!=before:
        raise ValueError("COPY_CHANGED")
    return report

if __name__ == "__main__":
    import argparse
    import json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backup", help="closed, isolated backup copy, not a live database")
    parser.add_argument("--project", required=True)
    opt = parser.parse_args()
    print(json.dumps(inspect_backup(opt.backup, project=opt.project), sort_keys=True))
