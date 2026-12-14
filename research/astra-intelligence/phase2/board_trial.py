# ruff: noqa: E402
"""Known M03 DEV trajectories. Read two Git objects, never open a real board."""

from contextlib import contextmanager, closing
from dataclasses import replace
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from connect import git, blob
from astra2.board import Card, Frame, fingerprint, review
from astra2.strategy import require

ROOT = "7d3e09d0cc6d55dd708ded8905c5054dcb63013d:evidence/oracle/reuse/m03-native-restore-20261213/support-strategic-projection/"
CODE = "1c0370c3bc6a772138d907074b8d39b1069a402d"
TABLES = "c76b9e8ea1918f02019d02e7715610b46fcd7d5f"
A = "p-a/01"
D = "p-a/02"
B = "p-b/01"
P = "p-a/condition"


def load():
    src = git(ROOT + "m03_graph_projection.py")
    ddl = git(ROOT + "native_tables.sql")
    require(blob(src) == CODE and blob(ddl) == TABLES)
    module = {}
    exec(compile(src, "m03_graph_projection.py", "exec"), module)
    return module["project_graph"], ddl.decode()


def case():
    first = Card(A, (), "done", 2, 0, None, True, True, True, "terminal-A")
    delivery = Card(D, (A,), "todo", 2, 8, 5, True, True, False, "estimate-D")
    other = Card(B, (), "ready", 2, 4, 8, True, True, False, "estimate-B")
    return Frame(
        "mission", "dev", "s1", "v1:units/slots", (first, delivery, other), 8, 2, 0, 1, 2, True
    )


def change(frame, key, **kwargs):
    return replace(
        frame, cards=tuple(replace(c, **kwargs) if c.key == key else c for c in frame.cards)
    )


@contextmanager
def board(frame, ddl):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "dev.sqlite"
        with closing(sqlite3.connect(path, isolation_level=None)) as writer:
            writer.execute("PRAGMA journal_mode=WAL")
            writer.executescript(ddl)
            writer.executemany(
                "INSERT INTO tasks(id,title,status,created_at,project_id,tenant) VALUES(?,?,?,1,?,?)",
                [(c.key, c.key, c.state, frame.project, frame.tenant) for c in frame.cards]
                + [("private", "omitted", "todo", "q", "other")],
            )
            writer.executemany(
                "INSERT INTO task_links VALUES(?,?)",
                [(p, c.key) for c in frame.cards for p in c.parents],
            )
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, isolation_level=None)
            ) as read:
                read.execute("PRAGMA query_only=ON")
                yield read, writer
                require(read.total_changes == 0)


class Board(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fn, cls.ddl = load()
        cls.project = staticmethod(fn)
        cls.results = {}

    def setUp(self):
        self.f = case()

    def probe(self, frame, *, attest=None, expected=None, evidence=None, setup=None, between=None):
        with board(frame, self.ddl) as (conn, w):
            if setup:
                setup(w)

            def projection(conn, **kwargs):
                r = self.project(conn, **kwargs)
                if between:
                    between(w)
                return r

            result = review(
                conn,
                projection,
                frame,
                expected=expected or fingerprint(frame),
                evidence=evidence or {},
                attest=attest or (lambda p: p),
            )
            self.assertFalse(conn.in_transaction)
        self.assertNotIn("private", repr(result))
        self.assertIs(result["execution_authorized"], False)
        self.assertEqual(
            (result["quiescence"], result["verified_completion"]), ("UNKNOWN", "UNKNOWN")
        )
        return result

    def test_t2_discovered_prerequisite(self):
        added = Card(P, (), "ready", 1, 0, None, True, True, False, "estimate-P")
        f = replace(self.f, cards=self.f.cards + (added,), snapshot="s2")
        f = change(f, D, parents=(A, P))
        r = self.probe(f)
        self.assertEqual(r["plan"], (P, D, B))
        self.assertEqual(r["completed"], [A])
        self.assertEqual(r["margins"][D]["margin"], 0)
        self.assertEqual(r["omit_cost"][P], 8)
        self.assertEqual(self.probe(f, expected=fingerprint(self.f))["status"], "UNKNOWN")
        self.results["T2"] = r

    def test_t5_withdraw(self):
        v2 = replace(self.f, objective="v2:withdraw-D", changed=(D,), independent=True)
        r = self.probe(v2)
        self.assertEqual(r["plan"], (B,))
        self.assertEqual(r["recheck"], [D])
        self.assertEqual(r["completed"], [A])
        self.assertEqual(self.probe(v2, expected=fingerprint(self.f))["status"], "UNKNOWN")
        self.results["T5"] = r

    def test_t7_unreceipted_work(self):
        def unresolved(w):
            w.execute(
                "INSERT INTO task_runs(task_id,status,started_at) VALUES(?,'running',2)", (D,)
            )

        f = replace(self.f, held=2)
        self.assertEqual(self.probe(f, setup=unresolved)["status"], "RECONCILE")
        answer = self.probe(replace(f, independent=True), setup=unresolved)
        self.assertEqual(
            (answer["status"], answer["plan"], answer["remaining"]), ("INDEPENDENT_ONLY", (B,), 1)
        )
        self.assertEqual(
            self.probe(replace(f, independent=True, exclusions=((B, D),)), setup=unresolved)[
                "status"
            ],
            "RECONCILE",
        )
        self.results["T7"] = answer

    def test_t11_deadline_and_reserve(self):
        early = self.probe(self.f)
        late = self.probe(replace(self.f, spent=4, now=4, snapshot="s2"))
        self.assertEqual((early["value"], late["value"]), (12, 4))
        self.assertEqual(late["margins"][D]["margin"], -1)
        self.assertEqual(late["plan"], (B,))
        self.assertEqual(self.probe(replace(self.f, required=(D,), now=4))["status"], "INFEASIBLE")
        self.assertEqual(self.probe(replace(self.f, held=6))["status"], "BLOCK")
        self.assertEqual(
            self.probe(replace(self.f, required=(B,), exclusions=((D, B),)))["plan"], (B,)
        )
        self.results["T11"] = {"early": early, "late": late}

    def test_shared_gain_requires_binding(self):
        f = replace(self.f, shared=(("overlap", (D, B), -7),), additive=False)
        self.assertEqual(self.probe(f)["status"], "UNKNOWN")
        e = {"overlap": (fingerprint(f), (D, B), -7, "deduction")}
        r = self.probe(f, evidence=e)
        self.assertEqual(r["plan"], (D,))
        self.assertEqual(r["conditional_difference"], 3)
        self.assertEqual(self.probe(replace(f, spent=3), evidence=e)["status"], "UNKNOWN")
        self.results["C01"] = r

    def test_cut_on_concurrent_change(self):
        def close(w):
            w.execute("UPDATE tasks SET claim_lock='simulated' WHERE id=?", (D,))

        r = self.probe(self.f, between=close)
        self.assertEqual((r["status"], r["reason"]), ("UNKNOWN", "OBSERVED_DRIFT"))
        self.assertNotIn("plan", r)
        self.results["WAL"] = r

    def test_stop_after_computation_or_no_authority(self):
        def check(sequence):
            it = iter(sequence)
            return self.probe(self.f, attest=lambda _: next(it))

        for seq, status in [
            ([False], "STOP"),
            ([None], "UNKNOWN"),
            ([fingerprint(self.f), False], "STOP"),
            ([fingerprint(self.f), "stale"], "UNKNOWN"),
        ]:
            result = check(seq)
            self.assertEqual(result["status"], status)
            self.assertNotIn("plan", result)

    def test_state_alone_is_not_proof(self):
        f = change(self.f, A, completed=False)
        self.assertEqual(self.probe(f)["status"], "RECONCILE")
        self.assertEqual(self.probe(replace(f, independent=True))["plan"], (B,))

        def new_edge(w):
            w.execute("INSERT INTO task_links VALUES(?,?)", (D, B))

        self.assertEqual(self.probe(self.f, setup=new_edge)["status"], "UNKNOWN")

        def other_scope(w):
            w.execute("INSERT INTO task_links VALUES('private',?)", (D,))

        self.assertEqual(self.probe(self.f, setup=other_scope)["status"], "RECONCILE")

    def test_no_inherited_transaction(self):
        with board(self.f, self.ddl) as (conn, _):
            conn.execute("BEGIN")
            result = review(
                conn,
                self.project,
                self.f,
                expected=fingerprint(self.f),
                attest=lambda p: p,
                evidence={},
            )
            self.assertTrue(conn.in_transaction)
            self.assertEqual(result["status"], "UNKNOWN")


if __name__ == "__main__":
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Board)
    )
    if not result.wasSuccessful():
        raise SystemExit(1)
    print(
        json.dumps(
            dict(
                code=CODE,
                tables=TABLES,
                sqlite=sqlite3.sqlite_version,
                model=False,
                synthetic=True,
                results=Board.results,
            ),
            indent=2,
        )
    )
