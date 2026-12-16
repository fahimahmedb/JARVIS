"""M06 independent DEV consumer test; plan frozen before execution.
Subject: M03 producer contract 5e27cb335c3a61c30223e8416cbfc820fc964aae,
Core d15f2904097cacf778d1f7acc77739e145cb089e and Supervisor
463a3c73d102f26c35d958deac1e64f4b396d72e. Reuse its exact fixture setup,
not its RED/GREEN tests. Actual M06 consumer modules from main
ac0f098d81e931ec647296857dd318aac7a87965, exact recovered guard and upstream
citation module. Synthetic Git/SQLite only, registry/transport explicit test
doubles. No native Hermes runner, model, credential, service or real project.

Acceptance: new four test methods only. From actual M04 fixture handler,
one page and one FIND projection, not reconstructed by consumer; quote
accepted as BOUND_TEXT_ONLY, UNKNOWN, authority_granted=False,
COMPLETE_VERIFIED and EXCERPTS_ONLY, same lease and no task receipt or new
event. Reject cached evidence on a worker without bound context, on
committed local synthetic HEAD drift, and on committed fixture STOP.
No new producer reads in any of the four consumer checks. No change to
existing criteria. This is not a native scope proof or production admission.
"""
import json
import unittest
from contextvars import copy_context
from unittest.mock import patch
from test_consumer import ProducerContract
from test_supervisor import SupervisorTests
from jarvis.core import Refusal
from tools.m06_l10_native_find_dev import verify_find_receipt

QUOTE = "alpha beta gamma"
PATH = "evidence.txt"

class M06Consumer(ProducerContract):
    def setUp(self):
        original = SupervisorTests.create
        def three_word_fixture(fixture, *args, **kwargs):
            fixture.data = b"alpha beta gamma\nbeta\n"
            return original(fixture, *args, **kwargs)
        with patch.object(SupervisorTests, "create", three_word_fixture):
            super().setUp()

    def capture(self, handler, running):
        page = json.loads(self.worker(handler).result(5))
        query_args = {"commit": self.grant.commit, "path": PATH, "find": QUOTE}
        search = json.loads(self.pool.submit(copy_context().run, handler, query_args).result(5))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(page["text"], QUOTE + "\nbeta\n")
        self.assertEqual(search["search"]["matches"][0]["excerpt"], QUOTE)
        self.assertEqual(search["search"]["matching_lines"], 1)
        scope = self.native.current_session_tool_scope()
        self.assertIsNotNone(scope)
        def current(grant, path):
            return (grant is self.grant and path == PATH
                    and self.native.current_session_tool_scope() == scope
                    and running() is True and self.memory.head() == grant.commit)
        return page, search, current

    def consume(self, page, search, current, *, bound=True):
        args = (self.grant, PATH, QUOTE, QUOTE, [page], search, current)
        if bound:
            return self.pool.submit(copy_context().run, verify_find_receipt, *args).result(5)
        return self.pool.submit(verify_find_receipt, *args).result(5)

    def test_m06_nominal_complete_consumer(self):
        with self.bound() as (handler, running):
            page, search, current = self.capture(handler, running)
            receipt = self.consume(page, search, current)
            for key, expected in {
                "scope": "BOUND_TEXT_ONLY", "claim_status": "UNKNOWN",
                "authority_granted": False, "controller_coverage": "COMPLETE_VERIFIED",
                "model_coverage": "EXCERPTS_ONLY", "line": 1, "quote": QUOTE,
                "context": QUOTE, "commit": self.grant.commit,
                "blob": dict(self.grant.sources)[PATH],
                "quote_visible_in_verified_excerpt": True,
            }.items():
                self.assertEqual(receipt[key], expected, key)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.store.status()["event_count"], self.events)
            self.assertEqual(self.store.status()["receipts"], [])
            self.assertIs(self.claim[0], self.lease)
            print("M06_NOMINAL BOUND_TEXT_ONLY UNKNOWN authority=False calls=2 events_unchanged", flush=True)

    def test_m06_cached_page_without_bound_context(self):
        with self.bound() as (handler, running):
            page, search, current = self.capture(handler, running)
            with self.assertRaisesRegex(Refusal, "^TRANSFER_AUTHORITY_NOT_CURRENT$"):
                self.consume(page, search, current, bound=False)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.store.status()["receipts"], [])
            print("M06_UNBOUND REFUSED calls=2", flush=True)

    def test_m06_cached_page_after_head_drift(self):
        with self.bound() as (handler, running):
            page, search, current = self.capture(handler, running)
            repo = self.fixture.repos / "alpha"
            (repo / "unrelated-fixture.txt").write_text("synthetic head moved")
            self.fixture.git(repo, "add", "unrelated-fixture.txt")
            self.fixture.git(repo, "commit", "-qm", "synthetic drift")
            self.assertNotEqual(self.memory.head(), self.grant.commit)
            with self.assertRaisesRegex(Refusal, "^TRANSFER_AUTHORITY_NOT_CURRENT$"):
                self.consume(page, search, current)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.store.status()["receipts"], [])
            print("M06_HEAD_DRIFT REFUSED calls=2", flush=True)

    def test_m06_cached_page_after_fixture_stop(self):
        with self.bound() as (handler, running):
            page, search, current = self.capture(handler, running)
            self.store.stop("alpha")
            with self.assertRaisesRegex(Refusal, "^TRANSFER_AUTHORITY_NOT_CURRENT$"):
                self.consume(page, search, current)
            self.assertEqual(len(self.calls), 2)
            self.assertEqual(self.store.status()["receipts"], [])
            print("M06_FIXTURE_STOP REFUSED calls=2", flush=True)

if __name__ == "__main__":
    names = ("test_m06_nominal_complete_consumer",
             "test_m06_cached_page_without_bound_context",
             "test_m06_cached_page_after_head_drift",
             "test_m06_cached_page_after_fixture_stop")
    result = unittest.TextTestRunner(verbosity=2).run(
        unittest.TestSuite(M06Consumer(name) for name in names))
    raise SystemExit(0 if result.wasSuccessful() else 1)
