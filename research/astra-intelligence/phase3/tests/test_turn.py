import ast
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
from threading import Barrier
from types import SimpleNamespace
import unittest

from astra3.turn import review, encode
from pins import ADAPTER, M02, source
from turn_fixture import (
    FEEDBACK, PLAN, REF, ROWS, WIRE, LocalTransaction, create, observation,
)


class Turn(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture.sqlite"
        self.first = observation()

    def db(self, sql="SELECT state, parent IS NOT NULL FROM controller", *values):
        with closing(sqlite3.connect(self.path, isolation_level=None)) as db:
            return db.execute(sql, values).fetchone()

    def run_one(self, obs, *, fault=None, barrier=None, **kw):
        opts = dict(allowed=True, room=True, dispatched=0, previous=None, rows=ROWS,
                    budget=3, version="v2", reference=REF, projection=FEEDBACK,
                    transaction=lambda: LocalTransaction(self.path, fault, barrier))
        result = review(WIRE, obs, **(opts | kw))
        self.assertIs(result["execution_authorized"], False)
        if result["status"] != "REVISE":
            self.assertIsNone(result["message"])
        return result

    def test_limit_two_callers_of_pinned_m02_list(self):
        # Known double, new split-brain counterexample. No claim about native behavior.
        raw = source(M02, ADAPTER + "test_m02_feedback_exchange.py",
                     "011ef3a353251fa297a7c57dce85eaf5c0c5ad68")
        (fn,) = [node for node in ast.walk(ast.parse(raw))
                 if isinstance(node, ast.FunctionDef) and node.name == "consume"]
        accepted = []
        for _ in range(2):
            scope = {"self": SimpleNamespace(consumed=[])}
            exec(compile(ast.Module(body=[fn], type_ignores=[]), "pinned_consume", "exec"), scope)
            accepted.append(scope["consume"](self.first[0].attempt, False))
        self.assertEqual(accepted, [True, True])

    def test_concurrent_deliveries_shared_row_and_reopen(self):
        create(self.path, self.first)
        barrier = Barrier(8)
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(lambda _: self.run_one(self.first, barrier=barrier), range(8)))
        self.assertCountEqual([x["status"] for x in outcomes], ["REVISE"] + ["UNCONFIRMED"] * 7)
        self.assertEqual(self.db(), ("REVISED", 1))
        self.assertEqual(self.run_one(self.first)["status"], "UNCONFIRMED")

    def test_commit_ambiguous_never_reissues(self):
        create(self.path, self.first)
        self.assertEqual(self.run_one(self.first, fault="after")["status"], "UNCONFIRMED")
        self.assertEqual(self.db(), ("REVISED", 1))
        self.assertEqual(self.run_one(self.first)["status"], "UNCONFIRMED")

    def test_commit_without_positive_receipt(self):
        create(self.path, self.first)
        self.assertEqual(self.run_one(self.first, fault="silent")["status"], "UNCONFIRMED")
        self.assertEqual(self.db(), ("REVISED", 1))

    def test_rollback_never_releases(self):
        create(self.path, self.first)
        self.assertEqual(self.run_one(self.first, fault="finish")["status"], "UNCONFIRMED")
        self.assertEqual(self.db(), ("OPEN", 0))

    def test_unknown_prevents_writes(self):
        create(self.path, self.first)
        for kw in (dict(allowed=None), dict(allowed=False), dict(dispatched=1),
                   dict(reference=(REF[0], 14)), dict(room=1)):
            self.assertIn(self.run_one(self.first, **kw)["status"], ("UNKNOWN", "STOP"))
        for obs in (observation(extra={"max_tokens": 114}), observation(extra={"n_predict":112}),
                    (replace(self.first[0], envelope="f"*64), *self.first[1:])):
            self.assertEqual(self.run_one(obs)["status"], "UNKNOWN")
        self.assertEqual(self.db(), ("OPEN", 0))

    def test_stale_and_swapped_receipts_under_lock(self):
        create(self.path, self.first)
        for kw in (dict(holder="new"), dict(claim="new"), dict(grant="new"), dict(epoch=20)):
            self.assertEqual(self.run_one(observation(plan=replace(PLAN, **kw)))["status"], "UNCONFIRMED")
        for obs in (observation(attempt="other"), observation(arm="B"), observation('["C"]')):
            self.assertEqual(self.run_one(obs)["status"], "UNCONFIRMED")
        self.assertEqual(self.run_one(self.first, room=False)["status"], "UNCONFIRMED")
        self.db("UPDATE controller SET live=0")
        self.assertEqual(self.run_one(self.first)["status"], "UNCONFIRMED")
        self.assertEqual(self.db(), ("OPEN", 0))

    def test_correct_first_terminal(self):
        first = observation('["A","B"]')
        create(self.path, first)
        self.assertEqual(self.run_one(first)["status"], "ACCEPT")
        self.assertEqual(self.db(), ("DONE", 0))
        self.assertEqual(self.run_one(first)["status"], "UNCONFIRMED")

    def test_no_room_terminal(self):
        create(self.path, self.first, room=False)
        self.assertEqual(self.run_one(self.first, room=False)["status"], "FAILED")
        self.assertEqual(self.db(), ("DONE", 0))

    def stage(self, obs):
        # Simulates caller-owned expected pins, never done by the adapter.
        self.db("UPDATE controller SET turn=1, pin=?, state='OPEN' WHERE state='REVISED'",
                obs[0].pin())

    def test_revision_requires_released_message_even_for_consistent_wire(self):
        create(self.path, self.first)
        verdict = self.run_one(self.first)
        self.assertEqual(verdict["message"], {"status":"REVISE", "codes":["VALUE_BELOW_REFERENCE"]})
        msg = encode(verdict["message"]).decode()
        wrong = '{"status":"REVISE"}'
        fake = observation('["A","B"]', first='["A","C"]', feedback=wrong)
        self.stage(fake)
        self.assertEqual(self.run_one(fake, previous=(self.first, wrong))["status"], "UNCONFIRMED")
        self.assertEqual(self.db(), ("OPEN", 1))
        self.assertEqual(self.run_one(fake, previous=(self.first, msg))["status"], "UNKNOWN")

    def test_successful_continuation_then_no_third_turn(self):
        create(self.path, self.first)
        msg = encode(self.run_one(self.first)["message"]).decode()
        second = observation('["A","B"]', first='["A","C"]', feedback=msg)
        self.stage(second)
        prior = (self.first, msg)
        self.assertEqual(self.run_one(second, previous=prior)["status"], "ACCEPT")
        self.assertEqual(self.db(), ("DONE", 0))
        self.assertEqual(self.run_one(second, previous=prior)["status"], "UNCONFIRMED")

    def test_binary_revision_must_stop_after_failure(self):
        first = observation(arm="B")
        create(self.path, first)
        result = self.run_one(first)
        self.assertEqual(result["message"], {"status":"REVISE"})
        msg = encode(result["message"]).decode()
        bad = observation('["B"]', arm="B", first='["A","C"]', feedback=msg)
        self.stage(bad)
        self.assertEqual(self.run_one(bad, previous=(first, msg))["status"], "FAILED")
        self.assertEqual(self.db(), ("DONE", 0))

    def test_suppressed_seal_failure_never_releases(self):
        class Suppress(LocalTransaction):
            def finish(self, link):
                raise ValueError("unavailable evidence")

            def __exit__(self, typ, val, tb):
                super().__exit__(None, None, None)
                return True

        create(self.path, self.first)
        result = self.run_one(self.first, transaction=lambda: Suppress(self.path))
        self.assertEqual(result["status"], "UNCONFIRMED")
        self.assertIsNone(result["message"])
