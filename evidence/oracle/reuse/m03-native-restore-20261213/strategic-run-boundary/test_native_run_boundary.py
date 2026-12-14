"""Local SQLite fixture, native three-table DDL, exact Astra impact excerpt."""
import hashlib
import os
import sqlite3
import sys
import tempfile
from graphlib import TopologicalSorter
from pathlib import Path


def require(condition, reason="unrepresentable"):
    if not condition:
        raise ValueError(reason)


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


root = Path(__file__).parent
source = Path(sys.argv[1]).read_bytes()
impact_source = (root / "impact_excerpt.py").read_bytes()
ddl = (root / "native_tables.sql").read_bytes()
assert blob(impact_source) == "ae3466fdae146e20b8045cba71dc85a8a9cdbf94"
assert blob(ddl) == "c76b9e8ea1918f02019d02e7715610b46fcd7d5f"
namespace = dict(TopologicalSorter=TopologicalSorter, require=require, label=label)
exec(compile(impact_source, "impact_excerpt.py", "exec"), namespace)
projection = {}
exec(compile(source, sys.argv[1], "exec"), projection)
print(f"PID={os.getpid()} PY={sys.version.split()[0]} SQLITE={sqlite3.sqlite_version} SOURCE={blob(source)}", flush=True)


def observe(task, status, start, end):
    with tempfile.TemporaryDirectory(prefix="m03-s02-fixture-") as temp:
        path = Path(temp) / "board.db"
        conn = sqlite3.connect(path)
        try:
            conn.executescript(ddl.decode())
            conn.executemany("INSERT INTO tasks(id,title,status,created_at,project_id,tenant) VALUES(?,?,?,?,?,?)", [
                ("a", "a", "todo", 1, "p", "t"), ("b", "b", "todo", 1, "p", "t"),
                ("c", "c", "todo", 1, "p", "t"), ("other", "other", "todo", 1, "q", "u")])
            conn.execute("INSERT INTO task_links VALUES('a','b')")
            conn.execute("INSERT INTO task_runs(task_id,status,started_at,ended_at) VALUES(?,?,?,?)", (task, status, start, end))
            conn.commit()
            storage = conn.execute("SELECT typeof(started_at),typeof(ended_at) FROM task_runs").fetchone()
        finally:
            conn.close()
        before = hashlib.sha256(path.read_bytes()).digest()
        ro = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
        try:
            ro.execute("PRAGMA query_only=ON")
            ro.execute("BEGIN")
            report = projection["project_graph"](ro, project_id="p", tenant="t", scope_attested=True,
                snapshot_current=True, changed=(), impact_fn=namespace["impact"])
            assert ro.in_transaction
            assert report["execution_authorized"] is False and report["quiescence"] == "UNKNOWN"
            assert "other" not in repr(report)
        finally:
            ro.close()
        assert before == hashlib.sha256(path.read_bytes()).digest()
        assert sorted(p.name for p in Path(temp).iterdir()) == ["board.db"]
    return report, storage


cases = [
    ("valid_closed", "a", "reclaimed", 100, 101, False, False),
    ("valid_todo", "a", "todo", 100, 100, False, False),
    ("open", "a", "running", 100, None, True, False),
    ("malformed_end", "a", "reclaimed", 100, "bad", False, True),
    ("reverse_time", "a", "reclaimed", 100, 99, False, True),
    ("malformed_start", "a", "reclaimed", "bad", 101, False, True),
    ("cross_scope", "other", "reclaimed", "bad", 101, False, False),
]
failures = 0
for name, task, status, start, end, opened, invalid in cases:
    report, storage = observe(task, status, start, end)
    expected = "RECONCILE" if opened or invalid else "DEV_GRAPH_ONLY"
    affected = ["a", "b"] if opened or invalid else []
    good = (report["status"] == expected and report["recheck_lower_bound"] == affected
            and report["open_claims"] == (["a"] if opened else [])
            and report.get("invalid_run_tasks", []) == (["a"] if invalid else []))
    failures += not good
    print(f"{'PASS' if good else 'FAIL'} {name} storage={storage} status={report['status']} recheck={report['recheck_lower_bound']} invalid={report.get('invalid_run_tasks', [])}", flush=True)
print(f"TOTAL {len(cases)-failures}/{len(cases)}", flush=True)
sys.exit(bool(failures))
