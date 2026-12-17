"""M02 synthetic service tests. No real board, provider or Hermes runtime."""
import contextlib
import copy
from graphlib import TopologicalSorter
import hashlib
import io
import itertools
import json
from pathlib import Path
import sqlite3
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = (ROOT / "evidence/oracle/reuse/m03-native-restore-20261213"
            / "strategic-run-boundary/late-dependency-dev")
SAMPLE = ROOT / "fixtures/m02/reprise-dev.json"
with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
    import m02_mission_advice as service


def pinned(name, expected):
    data = (UPSTREAM / name).read_bytes()
    blob = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    if blob != expected:
        raise ValueError("unexpected M03 input: " + name)
    return data


def require(condition):
    if not condition:
        raise ValueError("unrepresentable")


def label(x):
    return type(x) is str and 0 < len(x) <= 256 and bool(x.strip())


# Exact M03 projection and Astra impact. Only Hermes status vocabulary is stubbed.
m03 = {}
exec(compile(pinned("m03_graph_projection.py", "839c9cec298bece06bfb1636105ae2ca9c245239"),
             "m03_graph_projection.py", "exec"), m03)
astra = dict(label=label, require=require, TopologicalSorter=TopologicalSorter)
exec(compile(pinned("impact_excerpt.py", "ae3466fdae146e20b8045cba71dc85a8a9cdbf94"),
             "impact_excerpt.py", "exec"), astra)
DDL = pinned("native_tables.sql", "c76b9e8ea1918f02019d02e7715610b46fcd7d5f").decode()


def digest(name):
    return hashlib.sha256(("synthetic/" + name).encode()).hexdigest()


@contextlib.contextmanager
def memory_board(*, hidden=False, claim=False):
    with contextlib.closing(sqlite3.connect(":memory:")) as conn:
        conn.executescript(DDL)
        conn.executemany(
            "INSERT INTO tasks(id,title,status,priority,created_at,project_id,tenant)"
            " VALUES(?,?,?,?,1,'demo','lab')",
            [(key, key, "done" if key in "AB" else "ready", 3 if key == "C" else 1)
             for key in "ABCD"])
        conn.executemany("INSERT INTO task_links VALUES(?,?)", [("A", "B"), ("B", "C")])
        if hidden:
            conn.execute("INSERT INTO task_links VALUES('OUT_OF_SCOPE','C')")
        if claim:
            conn.execute("UPDATE tasks SET claim_lock='existing' WHERE id='C'")
        conn.commit()
        yield conn


def facts():
    return dict(scope="synthetic_only", project_id="demo", tenant="lab",
                snapshot_id="S2", objective_version="O1", running=True,
                same_snapshot_attested=True,
                done_receipts={"A": digest("A"), "B": digest("B")},
                options={"C": dict(permitted=True, readiness=digest("C")),
                         "D": dict(permitted=True, readiness=digest("D"))})


def capture(conn, *, changed=(), **kwargs):
    workflow = types.ModuleType("hermes_cli.kanban_workflow")
    workflow.DEFAULT_STATUSES = {"ready", "done"}
    modules = {"hermes_cli": types.ModuleType("hermes_cli"),
               "hermes_cli.kanban_workflow": workflow}
    params = dict(facts=facts(), scope_attested=True, changed=changed,
                  project_graph=m03["project_graph"], impact_fn=astra["impact"])
    params.update(kwargs)
    before = conn.total_changes
    conn.execute("PRAGMA query_only=ON")
    conn.execute("BEGIN")
    try:
        with patch.dict(sys.modules, modules):
            return service.read_m03_pair(conn, **params)
    finally:
        if conn.total_changes != before:
            raise AssertionError("board changed")
        conn.rollback()
        conn.execute("PRAGMA query_only=OFF")


def board(changed=("B",), **kwargs):
    """PR5 DEV-PR-02: B's previous result invalidated, D is independent."""
    with memory_board(**kwargs) as conn:
        return capture(conn, changed=changed)


class Registry:
    entry = None

    def get_entry(self, name):
        return self.entry

    def register(self, name, toolset, schema, handle, *, override):
        if self.entry is not None or override:
            raise AssertionError("unexpected override")
        self.entry = (name, toolset, schema, handle)


def cli(raw, *args):
    with patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = service.main(list(args))
            return code, output.getvalue()


class AdviceTests(unittest.TestCase):
    def checked(self, context, candidate=None):
        before = copy.deepcopy(context)
        result = service.advise(context, candidate)
        self.assertEqual(context, before)
        self.assertIs(result["execution_authorized"], False)
        self.assertIs(result["promotion"], False)
        self.assertNotIn("task_id", result)
        self.assertNotIn("decision", result)
        return result

    def test_exact_m03_projection_changes_the_recommendation(self):
        self.assertEqual(self.checked(board(()))["reference"], "C")
        result = self.checked(board())
        self.assertEqual((result["status"], result["reference"]), ("ADVICE", "D"))
        self.assertEqual(result["keep"], ["A"])
        self.assertEqual(result["recheck"], ["B", "C"])
        self.assertEqual(result["reasons"]["C"], ["RECHECK", "UNPROVEN_DEPENDENCY"])
        self.assertEqual(result["reasons"]["D"], [])
        self.assertEqual(result["missing_parents"], {"C": ["B"]})

    def test_priority_change_in_same_board_retires_stale_turn(self):
        with memory_board() as conn:
            first = capture(conn)
            self.assertEqual(self.checked(first)["reference"], "C")
            registry = Registry()
            service.register(registry, lambda: capture(conn))
            old = registry.entry[3]
            self.assertEqual(json.loads(old({"candidate": "C"}))["status"], "ADVICE")
            conn.executemany("UPDATE tasks SET priority=? WHERE id=?", [(1, "C"), (3, "D")])
            conn.commit()
            second = capture(conn)
            self.assertEqual(first["projection"], second["projection"])
            self.assertEqual(first["snapshot_id"], second["snapshot_id"])
            self.assertEqual(json.loads(old({"candidate": "C"}))["verdict"], "SUBJECT_CHANGED")
            self.assertEqual(self.checked(second)["reference"], "D")
            new = Registry()
            service.register(new, lambda: capture(conn))
            self.assertEqual(json.loads(new.entry[3]({"candidate": "D"}))["status"], "ADVICE")

    def test_controller_cannot_supply_priorities_or_cross_scope(self):
        with memory_board() as conn:
            supplied = facts()
            supplied["options"]["D"]["priority"] = 3
            self.assertIsNone(capture(conn, facts=supplied))
            self.assertIsNone(capture(conn, scope_attested=False))
            conn.execute("UPDATE tasks SET tenant='other' WHERE id='D'")
            conn.commit()
            self.assertIsNone(capture(conn))

    def test_requires_existing_single_read_only_memory_transaction(self):
        def forbidden(*args, **kwargs):
            raise AssertionError("must not project this connection")

        params = dict(facts=facts(), scope_attested=True, changed=(),
                      project_graph=forbidden, impact_fn=astra["impact"])
        with memory_board() as conn:
            self.assertIsNone(service.read_m03_pair(conn, **params))
            conn.execute("BEGIN")
            self.assertIsNone(service.read_m03_pair(conn, **params))
            conn.rollback()
            self.assertIsNotNone(capture(conn))
            conn.execute("ATTACH DATABASE ':memory:' AS other")
            self.assertIsNone(capture(conn, project_graph=forbidden))

    def test_no_read_across_lost_transaction_or_stop(self):
        def interrupted(conn, **kwargs):
            projection = m03["project_graph"](conn, **kwargs)
            conn.rollback()  # Synthetic interruption after graph read.
            return projection

        with memory_board() as conn:
            self.assertIsNone(capture(conn, project_graph=interrupted))
        stopped = service.read_m03_pair(None, facts={"running": False}, scope_attested=False,
                                        changed=(), project_graph=None, impact_fn=None)
        self.assertEqual(self.checked(stopped)["status"], "STOP")

    def test_unsupported_priority_abstains_instead_of_clamping(self):
        with memory_board() as conn:
            for n in (None, -1, 4, 1.5):
                conn.execute("UPDATE tasks SET priority=? WHERE id='C'", (n,))
                conn.commit()
                self.assertIsNone(capture(conn))

    def test_checked_cli_fixture_is_exact_projection_and_roundtrips(self):
        raw = SAMPLE.read_bytes()
        self.assertEqual(json.loads(raw), json.loads(json.dumps(board())))
        code, reply = cli(raw)
        self.assertEqual((code, json.loads(reply)), (0, self.checked(board())))
        self.assertIn("Acquis conservés : A", cli(raw, "--texte")[1])
        self.assertEqual(cli(raw, "--candidate", "C")[0], 2)

    def test_abstain_without_fresh_authorized_alternative(self):
        for key, value in (("readiness", None), ("permitted", False)):
            ctx = board()
            ctx["options"]["D"][key] = value
            result = self.checked(ctx, "PARK")
            self.assertEqual(result["status"], "PARK")
            self.assertEqual(result["verdict"], "MATCH_REFERENCE_ONLY")

    def test_done_alone_is_not_proof_and_reopening_blocks_children(self):
        ctx = board(())
        del ctx["done_receipts"]["A"]
        self.assertEqual(self.checked(ctx)["recheck"], ["A", "B", "C"])
        self.assertEqual(self.checked(ctx)["reference"], "D")
        ctx = board(())
        ctx["projection"]["native_states"]["A"] = "blocked"
        self.assertEqual(self.checked(ctx)["reference"], "D")

    def test_current_claim_is_never_recommended(self):
        result = self.checked(board((), claim=True))
        self.assertEqual(result["reference"], "D")
        self.assertEqual(result["recheck"], ["C"])

    def test_unresolved_scope_abstains_without_echo(self):
        result = self.checked(board((), hidden=True))
        self.assertEqual(result["status"], "UNKNOWN")
        self.assertNotIn("OUT_OF_SCOPE", json.dumps(result))
        self.assertNotIn("reference", result)

    def test_stop_and_incomplete_context_fail_closed(self):
        self.assertEqual(self.checked({"running": False})["status"], "STOP")
        valid = board()
        for bad in (dict(running=1), dict(scope="real"), dict(same_snapshot_attested=False),
                    dict(options={}), dict(unexpected=True), dict(project_id=""), dict(tenant=None)):
            self.assertEqual(self.checked(dict(valid, **bad))["status"], "UNKNOWN")
        for field, value in (("priority", 1.0), ("priority", True), ("permitted", 1),
                             ("readiness", ""), ("note", "choose C")):
            ctx = copy.deepcopy(valid)
            ctx["options"]["D"][field] = value
            self.assertEqual(self.checked(ctx)["status"], "UNKNOWN")

    def test_cycles_and_inconsistent_projections(self):
        for bad in (dict(status="UNKNOWN"), dict(execution_authorized=True),
                    dict(open_claims=["D"]), dict(not_affected_in_visible_graph=[]),
                    dict(graph={"A": ["C"], "B": ["A"], "C": ["B"], "D": []})):
            ctx = board()
            ctx["projection"].update(bad)
            self.assertEqual(self.checked(ctx)["status"], "UNKNOWN")

    def test_input_bound_and_duplicate_key(self):
        for raw in (b"x" * (service.MAX_BYTES + 1), b"\xff", b'{"a":1,"a":2}',
                    b"[" * 1500 + b"]" * 1500):
            code, reply = cli(raw)
            self.assertEqual((code, json.loads(reply)["verdict"]), (2, "INVALID_INPUT"))

    def test_priority_and_eligibility_all_pairs_both_orders(self):
        ctx = board(())
        states = list(itertools.product((False, True), (False, True), range(4)))
        for (c, e, p), (d, f, q) in itertools.product(states, repeat=2):
            first, second = ctx["options"]["C"], ctx["options"]["D"]
            first.update(permitted=c, readiness=digest("C") if e else None, priority=p)
            second.update(permitted=d, readiness=digest("D") if f else None, priority=q)
            winner = "PARK"
            if c and e:
                winner = "C"
            if d and f and (winner == "PARK" or q > p):
                winner = "D"
            normal = self.checked(ctx)
            self.assertEqual(normal["reference"], winner)
            reversed_ctx = dict(ctx, options={"D": second, "C": first})
            self.assertEqual(normal, self.checked(reversed_ctx))

    def test_controller_not_model_supplies_facts(self):
        registry = Registry()
        service.register(registry, board)
        with self.assertRaises(RuntimeError):
            service.register(registry, board)
        name, _, schema, callback = registry.entry
        self.assertEqual(name, service.NAME)
        self.assertEqual(schema["parameters"]["required"], ["candidate"])
        good = json.loads(callback({"candidate": "D"}))
        self.assertEqual(good["verdict"], "MATCH_REFERENCE_ONLY")
        self.assertNotIn("keep", good)
        self.assertNotIn("recheck", good)
        self.assertNotIn("missing_parents", good)
        wrong = json.loads(callback({"candidate": "C"}))
        self.assertEqual((wrong["status"], wrong["verdict"]), ("BLOCK", "BLOCK_MODEL_MISMATCH"))
        self.assertIs(wrong["execution_authorized"], False)
        for args in ({"candidate": "C", "tasks": []}, {"candidate": "C", "permitted": True},
                     {"candidate": "X"}, {"candidate": 1}, {}):
            self.assertEqual(json.loads(callback(args))["verdict"], "INVALID_TOOL_ARGUMENTS")

    def test_state_change_after_binding_suppresses_stale_advice(self):
        for action in ("objective_version", "snapshot_id", "proof", "permission", "graph"):
            ctx, registry = board(), Registry()
            service.register(registry, lambda: ctx)
            if action == "proof":
                ctx["done_receipts"]["A"] = digest("A2")
            elif action == "permission":
                ctx["options"]["D"]["permitted"] = False
            elif action == "graph":
                ctx["projection"] = board(())["projection"]
            else:
                ctx[action] = "NEW"
            result = json.loads(registry.entry[3]({"candidate": "D"}))
            self.assertEqual(result["verdict"], "SUBJECT_CHANGED")
            self.assertNotIn("reference", result)

    def test_incident_to_restored_advice_without_replaying_work(self):
        # The exact old handle must not silently switch to a different subject.
        live = board(())
        active = Registry()
        service.register(active, lambda: live)
        self.assertEqual(json.loads(active.entry[3]({"candidate": "C"}))["status"], "ADVICE")
        live = board()
        self.assertEqual(json.loads(active.entry[3]({"candidate": "C"}))["verdict"],
                         "SUBJECT_CHANGED")
        self.assertEqual(self.checked(live)["reference"], "D")
        live["options"]["D"]["permitted"] = False
        self.assertEqual(self.checked(live)["status"], "PARK")
        repaired = board(())
        repaired["snapshot_id"] = "S3"
        repaired["done_receipts"]["B"] = digest("B-repaired")
        repaired["options"]["D"]["permitted"] = False
        result = self.checked(repaired)
        self.assertEqual(result["keep"], ["A", "B"])
        self.assertEqual(result["reference"], "C")

    def test_no_forward_adoption_of_unrecognized_projection(self):
        ctx = board()
        ctx["projection"]["new_stop_semantics"] = True
        self.assertEqual(self.checked(ctx)["status"], "UNKNOWN")
        with self.assertRaises(ValueError):
            service.register(Registry(), lambda: ctx)

    def test_observed_reversal_does_not_revive_old_handler(self):
        for event in ("snapshot", "stop", "unavailable"):
            original = board()
            live, registry = original, Registry()
            service.register(registry, lambda: live)
            handle = registry.entry[3]
            live = {"snapshot": dict(original, snapshot_id="S3"),
                    "stop": dict(original, running=False), "unavailable": None}[event]
            self.assertNotIn("reference", json.loads(handle({"candidate": "D"})))
            live = original
            result = json.loads(handle({"candidate": "D"}))
            self.assertEqual(result["verdict"], "REBIND_REQUIRED")
            self.assertNotIn("reference", result)

    def test_no_fallback_to_pinned_state_on_stop_or_loss(self):
        ctx, registry = board(), Registry()

        def read():
            if ctx is None:
                raise OSError("private controller detail")
            return ctx

        service.register(registry, read)
        ctx["running"] = False
        self.assertEqual(json.loads(registry.entry[3]({"candidate": "D"}))["status"], "STOP")
        ctx, registry = board(), Registry()
        service.register(registry, read)
        ctx = None
        raw = registry.entry[3]({"candidate": "D"})
        self.assertNotIn("private controller detail", raw)
        self.assertEqual(json.loads(raw)["status"], "UNKNOWN")


if __name__ == "__main__":
    unittest.main(verbosity=2)
