"""DEV only: exercise controller freshness boundary with real SQLite WAL commits.
Run in support-strategic-projection beside the three pinned sources.
No runtime DB, authority, production code change or external effect.
"""
from contextlib import closing, contextmanager
from graphlib import TopologicalSorter
from hashlib import sha1
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from m03_graph_projection import project_graph

ROOT = Path(__file__).resolve().parent
PINS = {
    "m03_graph_projection.py": "1c0370c3bc6a772138d907074b8d39b1069a402d",
    "native_tables.sql": "c76b9e8ea1918f02019d02e7715610b46fcd7d5f",
    "impact_excerpt.py": "ae3466fdae146e20b8045cba71dc85a8a9cdbf94",
}
for name, expected in PINS.items():
    data = (ROOT / name).read_bytes()
    assert sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == expected, name


def require(condition):
    if not condition:
        raise ValueError("bad fixture graph")


def label(value):
    return type(value) is str and bool(value)


impact = runpy.run_path(str(ROOT / "impact_excerpt.py"), init_globals={
    "require": require, "label": label, "TopologicalSorter": TopologicalSorter,
})["impact"]


def version(db):
    return db.execute("PRAGMA main.data_version").fetchone()[0]


def projection(db):
    # Deliberately assert the challenged caller premise on a fixture ONLY.
    # Never publish this candidate as current before controller validation.
    return project_graph(db, project_id="p", tenant="t", scope_attested=True,
                         snapshot_current=True, changed=(), impact_fn=impact)


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory() as root:
        p = Path(root) / "board.db"
        with closing(sqlite3.connect(p, isolation_level=None)) as writer:
            assert writer.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
            writer.executescript((ROOT / "native_tables.sql").read_text())
            writer.executemany("INSERT INTO tasks(id,title,status,created_at,project_id,tenant) VALUES(?,?,?,?,?,?)", [
                ("a", "a", "todo", 1, "p", "t"), ("b", "b", "todo", 1, "p", "t"),
                ("other", "other", "todo", 1, "q", "u")])
            writer.execute("INSERT INTO task_links VALUES('a','b')")
            with closing(sqlite3.connect(p.as_uri() + "?mode=ro", uri=True, isolation_level=None)) as reader:
                reader.execute("PRAGMA query_only=ON")
                yield writer, reader


def claim(writer, task="a"):
    writer.execute("UPDATE tasks SET status='running',claim_lock='fixture-lock' WHERE id=?", (task,))


class DriftTests(unittest.TestCase):
    def test_stable_window(self):
        with fixture() as (w, r):
            before = version(r)
            r.execute("BEGIN")
            result = projection(r)
            r.execute("ROLLBACK")
            self.assertEqual(before, version(r))
            self.assertEqual(result["status"], "DEV_GRAPH_ONLY")
            self.assertFalse(result["execution_authorized"])
            print("stable: no observed drift; no authority", flush=True)

    def test_counterexample_concurrent_claim_hidden_inside_snapshot(self):
        with fixture() as (w, r):
            before = version(r)
            r.execute("BEGIN")
            self.assertEqual(projection(r)["open_claims"], [])
            claim(w)
            stale = projection(r)
            self.assertEqual(stale["status"], "DEV_GRAPH_ONLY")
            self.assertEqual(stale["native_states"]["a"], "todo")
            self.assertEqual(stale["open_claims"], [])
            self.assertEqual(version(r), before, "in-transaction data_version is stale too")
            r.execute("ROLLBACK")
            self.assertNotEqual(version(r), before)
            r.execute("BEGIN")
            live = projection(r)
            r.execute("ROLLBACK")
            self.assertEqual(live["status"], "RECONCILE")
            self.assertEqual(live["open_claims"], ["a"])
            self.assertEqual(live["recheck_lower_bound"], ["a", "b"])
            print("counterexample: stale DEV_GRAPH_ONLY; outside-transaction drift observed; new RECONCILE(a,b)", flush=True)

    def test_commit_before_first_read_is_conservatively_detected(self):
        with fixture() as (w, r):
            before = version(r)
            r.execute("BEGIN")
            claim(w)
            current = projection(r)
            r.execute("ROLLBACK")
            self.assertEqual(current["open_claims"], ["a"])
            self.assertNotEqual(version(r), before)
            print("commit before first read: current candidate, but conservative retry/UNKNOWN", flush=True)

    def test_other_scope_commit_is_conservatively_detected(self):
        with fixture() as (w, r):
            before = version(r)
            r.execute("BEGIN")
            result = projection(r)
            claim(w, "other")
            r.execute("ROLLBACK")
            self.assertEqual(result["open_claims"], [])
            self.assertNotIn("other", result["native_states"])
            self.assertNotEqual(version(r), before)
            print("other scope: drift observed; no scope disclosure", flush=True)

    def test_after_check_gap_remains(self):
        with fixture() as (w, r):
            before = version(r)
            r.execute("BEGIN")
            observed = projection(r)
            r.execute("ROLLBACK")
            self.assertEqual(version(r), before)
            claim(w)
            self.assertEqual(observed["native_states"]["a"], "todo")
            self.assertNotEqual(version(r), before)
            print("post-check race: no guarantee of freshness at later publication or effect", flush=True)


if __name__ == "__main__":
    print("SQLite", sqlite3.sqlite_version, "pins 3/3 exact", flush=True)
    unittest.main(verbosity=2)
