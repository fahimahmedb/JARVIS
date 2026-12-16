"""M04 adapter tests for the exact M03 Supervisor LeaseScope claim contract."""
from contextlib import contextmanager
from types import SimpleNamespace
import unittest
import sys
import types
from unittest.mock import patch

from jarvis.core import Refusal
from jarvis.memory import DocumentGrant
from jarvis.m04_controller import guarded_native_document_controller_from_claim


class LeaseScopeFixture:
    def __init__(self, store, lease):
        self._store = store
        self.task_id = lease["id"]
        self.project = lease["project"]
        self._owner = lease["owner"]
        self._generation = lease["generation"]

    def is_running(self):
        return True


class ControllerClaimAdapterTests(unittest.TestCase):
    def make_claim(self, project="alpha"):
        grant = DocumentGrant(project, "a" * 40, (("docs/fixture.md", "b" * 40),))
        store = object()
        supervisor = SimpleNamespace(store=store)
        lease = {
            "id": "c" * 64,
            "project": project,
            "owner": "supervisor-worker",
            "generation": 1,
        }
        scope = LeaseScopeFixture(store, lease)
        return grant, supervisor, lease, scope, (lease, scope.is_running)

    def options(self, grant, supervisor, claim):
        return dict(
            supervisor=supervisor, native=object(), repo="fixture/repo",
            grant=grant, claim=claim, gh=object(), home=object(),
            token="synthetic-only", max_calls=1, wall_seconds=1,
        )

    def test_exact_supervisor_lease_callback_is_forwarded(self):
        grant, supervisor, lease, scope, claim = self.make_claim()
        seen = {}

        @contextmanager
        def fake_controller(native, **kwargs):
            seen.update(kwargs)
            yield "jarvis_read_document", lambda: True

        with patch("jarvis.core.LeaseScope", LeaseScopeFixture, create=True):
            with patch("jarvis.m04_controller.guarded_native_document_controller", fake_controller):
                with guarded_native_document_controller_from_claim(**self.options(grant, supervisor, claim)) as result:
                    self.assertEqual(result[0], "jarvis_read_document")
                    self.assertIs(result[1](), True)

        self.assertIs(seen["is_running"].__self__, scope)
        self.assertIs(seen["is_running"].__func__, LeaseScopeFixture.is_running)
        self.assertIs(lease, claim[0])

    def test_wrong_project_refuses_before_native_binder(self):
        alpha, supervisor, lease, scope, claim = self.make_claim("alpha")
        beta = DocumentGrant("beta", "d" * 40, (("docs/fixture.md", "e" * 40),))
        calls = []

        @contextmanager
        def fake_controller(native, **kwargs):
            calls.append(kwargs)
            yield "tool", lambda: True

        with patch("jarvis.core.LeaseScope", LeaseScopeFixture, create=True):
            with patch("jarvis.m04_controller.guarded_native_document_controller", fake_controller):
                with self.assertRaisesRegex(Refusal, "^DOCUMENT_CONTROLLER_SCOPE_INVALID$"):
                    with guarded_native_document_controller_from_claim(**self.options(beta, supervisor, claim)):
                        self.fail("mismatched project must not bind")

        self.assertEqual(calls, [])

    def test_callback_from_another_store_refuses(self):
        grant, supervisor, lease, scope, claim = self.make_claim()
        other_supervisor = SimpleNamespace(store=object())
        with patch("jarvis.core.LeaseScope", LeaseScopeFixture, create=True):
            with self.assertRaisesRegex(Refusal, "^DOCUMENT_CONTROLLER_SCOPE_INVALID$"):
                with guarded_native_document_controller_from_claim(**self.options(grant, other_supervisor, claim)):
                    self.fail("foreign store callback must not bind")

    def test_caller_owned_lambda_refuses(self):
        grant, supervisor, lease, scope, claim = self.make_claim()
        bad_claim = (lease, lambda: True)
        with patch("jarvis.core.LeaseScope", LeaseScopeFixture, create=True):
            with self.assertRaisesRegex(Refusal, "^DOCUMENT_CONTROLLER_SCOPE_INVALID$"):
                with guarded_native_document_controller_from_claim(**self.options(grant, supervisor, bad_claim)):
                    self.fail("caller-owned lambda must not bind")

    def test_mutated_lease_generation_refuses(self):
        grant, supervisor, lease, scope, claim = self.make_claim()
        changed = dict(lease)
        changed["generation"] += 1
        with patch("jarvis.core.LeaseScope", LeaseScopeFixture, create=True):
            with self.assertRaisesRegex(Refusal, "^DOCUMENT_CONTROLLER_SCOPE_INVALID$"):
                with guarded_native_document_controller_from_claim(**self.options(grant, supervisor, (changed, scope.is_running))):
                    self.fail("mutated lease identity must not bind")

    def test_none_claim_refuses_without_native_binder(self):
        grant, supervisor, lease, scope, claim = self.make_claim()
        calls = []

        @contextmanager
        def fake_controller(native, **kwargs):
            calls.append(kwargs)
            yield "tool", lambda: True

        with patch("jarvis.core.LeaseScope", LeaseScopeFixture, create=True):
            with patch("jarvis.m04_controller.guarded_native_document_controller", fake_controller):
                with self.assertRaisesRegex(Refusal, "^DOCUMENT_SCOPE_NOT_CLAIMED$"):
                    with guarded_native_document_controller_from_claim(**self.options(grant, supervisor, None)):
                        self.fail("None claim must not bind")

        self.assertEqual(calls, [])


    def test_missing_core_LeaseScope_type_refuses_before_native_binder(self):
        grant, supervisor, lease, scope, claim = self.make_claim()
        fake_core = types.ModuleType("jarvis.core")
        fake_core.Refusal = Refusal
        calls = []

        @contextmanager
        def fake_controller(native, **kwargs):
            calls.append(kwargs)
            yield "tool", lambda: True

        with patch.dict(sys.modules, {"jarvis.core": fake_core}):
            with patch("jarvis.m04_controller.guarded_native_document_controller", fake_controller):
                with self.assertRaisesRegex(Refusal, "^DOCUMENT_SCOPE_TYPE_UNAVAILABLE$"):
                    with guarded_native_document_controller_from_claim(**self.options(grant, supervisor, claim)):
                        self.fail("missing M03 LeaseScope type must refuse")

        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
