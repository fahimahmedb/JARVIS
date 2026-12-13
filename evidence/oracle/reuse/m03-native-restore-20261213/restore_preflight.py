"""Read-only DEV comparison of quarantined Hermes board snapshots.

This never starts a dispatcher, releases STOP, or authorizes a restore.
Both snapshots must be separate, quiescent, and supplied by the operator.
"""
import argparse
import contextlib
import json
from pathlib import Path
import sqlite3

TASK_FIELDS = "id,title,body,assignee,status,priority,result,idempotency_key,workspace_kind"
RUN_FIELDS = "id,task_id,status,outcome,summary,metadata,error"
CLAIMS = "id,claim_lock,claim_expires,current_run_id,worker_pid"
TERMINAL = {"done", "archived"}
PARKABLE = {"ready", "running", "todo", "scheduled"}

@contextlib.contextmanager
def snapshot(path):
    uri = Path(path).resolve(strict=True).as_uri() + "?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if [r[0] for r in db.execute("PRAGMA integrity_check")] != ["ok"]:
            raise ValueError("SQLite integrity check failed")
        yield db


def rows(db, table, fields):
    return [dict(r) for r in db.execute(f"SELECT {fields} FROM {table} ORDER BY 1,2")]


def inspect(source, restored):
    """Return findings; a clear comparison is not permission to resume."""
    try:
        if Path(source).samefile(restored):
            raise ValueError("source and target are the same file")
        with snapshot(source) as a, snapshot(restored) as b:
            issues, reconcile = [], set()
            src = {r["id"]: r for r in rows(a, "tasks", TASK_FIELDS)}
            dst = {r["id"]: r for r in rows(b, "tasks", TASK_FIELDS)}
            if src.keys() != dst.keys():
                issues.append("TASK_IDENTITIES_CHANGED")
            for id, task in src.items():
                if task["status"] == "running":
                    reconcile.add(id)
                expected = dict(task)
                if expected["status"] == "running":
                    expected["status"] = "ready"
                if expected["workspace_kind"] in {"dir", "worktree"} and expected["status"] in PARKABLE:
                    expected["status"] = "triage"
                if dst.get(id) != expected:
                    issues.append("TASK_CHANGED:" + id)
            for c in rows(a, "tasks", CLAIMS):
                if any(v is not None for k, v in c.items() if k != "id"):
                    reconcile.add(c["id"])
            for c in rows(b, "tasks", CLAIMS):
                if any(v is not None for k, v in c.items() if k != "id"):
                    issues.append("TARGET_CLAIM:" + c["id"])
            original = rows(a, "task_runs", RUN_FIELDS)
            imported = rows(b, "task_runs", RUN_FIELDS)
            expected_runs = []
            for r in original:
                if r["task_id"] not in src:
                    issues.append("ORPHAN_RUN:" + str(r["id"]))
                elif src[r["task_id"]]["status"] not in TERMINAL or r["status"] == "running":
                    # No completion proof here: even a failed/released run may
                    # have produced an external effect before its final write.
                    reconcile.add(r["task_id"])
                r = dict(r)
                if r["status"] == "running":
                    r["status"] = "released"
                    if r["outcome"] is None:
                        r["outcome"] = "reclaimed"
                expected_runs.append(r)
            if expected_runs != imported:
                issues.append("RUN_HISTORY_CHANGED")
            if b.execute("SELECT 1 FROM task_runs WHERE claim_lock IS NOT NULL OR worker_pid IS NOT NULL OR status='running' LIMIT 1").fetchone():
                issues.append("TARGET_RUN_CLAIM")
            for table, fields in (("task_links", "parent_id,child_id"),
                                  ("task_comments", "id,task_id,author,body,created_at"),
                                  ("task_attachments", "id,task_id,filename,size")):
                if rows(a, table, fields) != rows(b, table, fields):
                    issues.append(table.upper() + "_CHANGED")
            if b.execute("SELECT 1 FROM kanban_notify_subs LIMIT 1").fetchone():
                issues.append("TARGET_NOTIFICATION_SUBSCRIPTION")
            return {"verdict": "BLOCK" if issues or reconcile else "CLEAR_COMPARISON_ONLY",
                    "issues": issues, "reconcile_task_ids": sorted(reconcile),
                    "tasks": len(src), "runs": len(original),
                    "resume_authorized": False}
    except (OSError, sqlite3.Error, ValueError) as exc:
        return {"verdict": "BLOCK", "issues": [type(exc).__name__ + ": " + str(exc)],
                "reconcile_task_ids": [], "resume_authorized": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source")
    p.add_argument("restored")
    args = p.parse_args()
    result = inspect(args.source, args.restored)
    print(json.dumps(result, sort_keys=True))
    return 2 if result["verdict"] == "BLOCK" else 0


if __name__ == "__main__":
    raise SystemExit(main())
