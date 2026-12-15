"""Read-only DEV comparison of quarantined Hermes board snapshots.

This never starts a dispatcher, releases STOP, or authorizes a restore.
Both snapshots must be separate, quiescent, and supplied by the operator.
"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import sqlite3

TASK_FIELDS = ("id,title,body,assignee,status,priority,result,idempotency_key,workspace_kind,"
               "completion_contract,max_runtime_seconds,max_retries,goal_mode,goal_max_turns,"
               "model_override,provider_override,reasoning_effort,skills,block_kind,"
               "block_recurrences,scheduled_until,tenant,workflow_template_id,current_step_key,"
               "created_by,created_at,started_at,completed_at,worker_started_at")
EVENT_FIELDS = "id,task_id,run_id,kind,payload,created_at"
RUN_FIELDS = ("id,task_id,status,outcome,summary,metadata,error,profile,step_key,"
              "max_runtime_seconds,claim_expires,worker_started_at,started_at,ended_at,last_heartbeat_at")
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


def attachment_digest(root, row, identities=None):
    root = Path(root)
    if root.is_symlink():
        raise ValueError("attachment root is a symlink")
    root = root.resolve(strict=True)
    task = row["task_id"]
    stored = Path(row["stored_path"])
    name = stored.name
    if not task or Path(task).name != task or task in {".", ".."} or not name or name in {".", ".."}:
        raise ValueError("invalid attachment path component")
    path = root / task / name
    if stored != path or path.parent.is_symlink() or path.is_symlink():
        raise ValueError("attachment path outside canonical location or symlink")
    if not path.is_file() or path.stat().st_size != row["size"]:
        raise ValueError("attachment missing or size changed")
    with path.open("rb") as stream:
        identity = os.fstat(stream.fileno())
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if identities is not None:
            identities.add((identity.st_dev, identity.st_ino))
        return digest


def strict_pairs(pairs):
    out={}
    for key,value in pairs:
        if key in out: raise ValueError('duplicate key')
        out[key]=value
    return out


def valid_import(event, board, parked):
    try:
        if type(event['payload']) is not str:
            return False
        payload=json.loads(event['payload'],object_pairs_hook=strict_pairs)
        return (type(payload) is dict and set(payload)=={'board','parked'}
                and type(payload['board']) is str and payload['board']==board
                and type(payload['parked']) is bool and payload['parked'] is parked[event['task_id']])
    except (ValueError,TypeError,KeyError,RecursionError): return False


def inspect(source, restored, source_root=None, restored_root=None, *, expected_board=None):
    """Return findings; a clear comparison is not permission to resume."""
    try:
        if type(expected_board) is not str or not expected_board or expected_board.strip() != expected_board:
            raise ValueError("expected board must be supplied independently")
        if Path(source).samefile(restored):
            raise ValueError("source and target are the same file")
        with snapshot(source) as a, snapshot(restored) as b:
            issues, reconcile = [], set()
            src = {r["id"]: r for r in rows(a, "tasks", TASK_FIELDS)}
            dst = {r["id"]: r for r in rows(b, "tasks", TASK_FIELDS)}
            if src.keys() != dst.keys():
                issues.append("TASK_IDENTITIES_CHANGED")
            parked = {}
            for id, task in src.items():
                if task["status"] == "running":
                    reconcile.add(id)
                expected = dict(task)
                if expected["status"] == "running":
                    expected["status"] = "ready"
                after_scrub = expected["status"]
                if expected["workspace_kind"] in {"dir", "worktree"} and expected["status"] in PARKABLE:
                    expected["status"] = "triage"
                parked[id] = expected["status"] != after_scrub
                if dst.get(id) != expected:
                    issues.append("TASK_CHANGED:" + id)
            for c in rows(a, "tasks", CLAIMS):
                if any(v is not None for k, v in c.items() if k != "id"):
                    reconcile.add(c["id"])
            for c in rows(b, "tasks", CLAIMS):
                if any(v is not None for k, v in c.items() if k != "id"):
                    issues.append("TARGET_CLAIM:" + c["id"])
            # Imported task-local identities and breaker state must be scrubbed.
            for local in rows(b, "tasks", "id,session_id,project_id,last_heartbeat_at,consecutive_failures,last_failure_error"):
                for field in ("session_id", "project_id", "last_heartbeat_at", "last_failure_error"):
                    if local[field] is not None:
                        issues.append("TARGET_LOCAL_STATE:" + local["id"] + ":" + field)
                if local["consecutive_failures"] != 0:
                    issues.append("TARGET_LOCAL_STATE:" + local["id"] + ":consecutive_failures")
            for f in rows(a, "tasks", "id,status,consecutive_failures,last_failure_error"):
                if f["status"] not in TERMINAL and (f["consecutive_failures"] or f["last_failure_error"]):
                    # Native export resets the failure breaker. Do not lose that history.
                    reconcile.add(f["id"])
            for w in rows(b, "tasks", "id,workspace_path,branch_name"):
                if w["workspace_path"] is not None or w["branch_name"] is not None:
                    issues.append("TARGET_WORKSPACE:" + w["id"])
            source_events = {r["id"]: r for r in rows(a, "task_events", EVENT_FIELDS)}
            target_events = {r["id"]: r for r in rows(b, "task_events", EVENT_FIELDS)}
            if any(target_events.get(id) != event for id, event in source_events.items()):
                issues.append("TASK_EVENT_HISTORY_CHANGED")
            added = [event for id, event in target_events.items() if id not in source_events]
            if (any(event["kind"] != "imported" or event["run_id"] is not None for event in added)
                    or sorted(event["task_id"] for event in added) != sorted(src)):
                issues.append("TARGET_IMPORT_EVENTS_CHANGED")
            if any(not valid_import(event, expected_board, parked) for event in added):
                issues.append("TARGET_IMPORT_PAYLOAD_CHANGED")
            original = rows(a, "task_runs", RUN_FIELDS)
            imported = rows(b, "task_runs", RUN_FIELDS)
            imported_by_id = {r["id"]: r for r in imported}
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
                    r["last_heartbeat_at"] = None
                    # The native scrub generates an end only when absent.
                    # Its actual timestamp is not known to this comparator.
                    # Require an integer end no earlier than the source start;
                    # keep the run in reconciliation, not verified completion.
                    if r["ended_at"] is None:
                        end = imported_by_id.get(r["id"], {}).get("ended_at")
                        if (type(end) is int and type(r["started_at"]) is int
                                and end >= r["started_at"]):
                            r["ended_at"] = end
                        else:
                            issues.append("RUN_EXPORT_END_INVALID:" + str(r["id"]))
                expected_runs.append(r)
            if expected_runs != imported:
                issues.append("RUN_HISTORY_CHANGED")
            if b.execute("SELECT 1 FROM task_runs WHERE claim_lock IS NOT NULL OR worker_pid IS NOT NULL OR status='running' LIMIT 1").fetchone():
                issues.append("TARGET_RUN_CLAIM")
            for table, fields in (("task_links", "parent_id,child_id"),
                                  ("task_comments", "id,task_id,author,body,created_at"),
                                  ("task_attachments", "id,task_id,filename,size,content_type,uploaded_by,created_at")):
                if rows(a, table, fields) != rows(b, table, fields):
                    issues.append(table.upper() + "_CHANGED")
            attachments = rows(a, "task_attachments", "id,task_id,filename,size,stored_path")
            target_rows = rows(b, "task_attachments", "id,task_id,filename,size,stored_path")
            target_attachments = {r["id"]: r for r in target_rows}
            # Keep the original structural gate independent of metadata diagnostics.
            structural_fields = ("id", "task_id", "filename", "size")
            if attachments and ([tuple(r[k] for k in structural_fields) for r in attachments]
                                == [tuple(r[k] for k in structural_fields) for r in target_rows]):
                if source_root is None or restored_root is None:
                    issues.append("ATTACHMENT_BYTES_UNVERIFIED")
                else:
                    source_inodes, target_inodes = set(), set()
                    for row in attachments:
                        target = target_attachments[row["id"]]
                        try:
                            if Path(row["stored_path"]).name != Path(target["stored_path"]).name:
                                raise ValueError("attachment basename changed")
                            if attachment_digest(source_root, row, source_inodes) != attachment_digest(restored_root, target, target_inodes):
                                issues.append("ATTACHMENT_BYTES_CHANGED:" + str(row["id"]))
                        except (OSError, ValueError, TypeError):
                            issues.append("ATTACHMENT_PATH_OR_FILE_INVALID:" + str(row["id"]))
                    if source_inodes & target_inodes:
                        issues.append("ATTACHMENT_STORAGE_ALIAS")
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
    p.add_argument("--source-attachments")
    p.add_argument("--restored-attachments")
    p.add_argument("--expected-board", required=True)
    args = p.parse_args()
    result = inspect(args.source, args.restored, args.source_attachments, args.restored_attachments, expected_board=args.expected_board)
    print(json.dumps(result, sort_keys=True))
    return 2 if result["verdict"] == "BLOCK" else 0


if __name__ == "__main__":
    raise SystemExit(main())
