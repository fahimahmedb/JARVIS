"""M04 controller-owned registry scope lifecycle tests; binder mocked, no Hermes runtime."""
from contextlib import contextmanager
from inspect import signature
from pathlib import Path
import stat
import unittest
from unittest.mock import patch

from jarvis.m04_controller import guarded_native_document_controller


class ControllerScopeTests(unittest.TestCase):
    def options(self):
        return dict(repo="fixture/project", grant=object(), gh=object(), home=object(),
                    token="synthetic-only", max_calls=1, wall_seconds=1,
                    is_running=lambda: True)

    def test_scope_is_not_a_caller_parameter(self):
        self.assertNotIn("scope", signature(guarded_native_document_controller).parameters)
        with self.assertRaises(TypeError):
            guarded_native_document_controller(object(), **self.options(), scope="/tmp/caller-owned")

    def test_overlapping_contexts_get_distinct_scopes_and_cleanup_in_order(self):
        scopes, released = [], []
        reader, running = object(), object()
        native_a, native_b = object(), object()

        @contextmanager
        def fake_guarded(**kwargs):
            self.assertNotIn("scope", kwargs)
            yield reader, running

        @contextmanager
        def fake_bind(native, *, scope, grant, result_reader, is_running):
            path = Path(scope)
            self.assertIn(native, (native_a, native_b))
            self.assertTrue(path.is_absolute())
            self.assertEqual(str(path.resolve()), scope)
            self.assertTrue(path.is_dir())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700)
            self.assertIs(result_reader, reader)
            self.assertIs(is_running, running)
            scopes.append(scope)
            yield "jarvis_read_document"
            self.assertTrue(path.is_dir())
            released.append(scope)

        with patch("jarvis.m04_controller.guarded_document_controller", fake_guarded):
            with patch("jarvis.m04_controller.bind_document_tool", fake_bind):
                with guarded_native_document_controller(native_a, **self.options()) as first:
                    self.assertEqual(first[0], "jarvis_read_document")
                    self.assertIs(first[1], running)
                    with guarded_native_document_controller(native_b, **self.options()) as second:
                        self.assertEqual(second[0], "jarvis_read_document")
                        self.assertIs(second[1], running)
                        self.assertEqual(len(scopes), 2)
                        self.assertNotEqual(scopes[0], scopes[1])
                        self.assertTrue(Path(scopes[0]).is_dir())
                        self.assertTrue(Path(scopes[1]).is_dir())
                    self.assertFalse(Path(scopes[1]).exists())
                    self.assertTrue(Path(scopes[0]).is_dir())

        self.assertEqual(released, [scopes[1], scopes[0]])
        self.assertFalse(Path(scopes[0]).exists())
        self.assertFalse(Path(scopes[1]).exists())

    def test_guard_refusal_prevents_scope_creation_and_binding(self):
        bind_calls = []

        @contextmanager
        def fail_guarded(**kwargs):
            raise RuntimeError("guard refused before controller yield")
            yield None

        def fake_bind(*args, **kwargs):
            bind_calls.append(kwargs.get("scope"))
            raise AssertionError("binder must not be reached")

        with patch("jarvis.m04_controller.guarded_document_controller", fail_guarded):
            with patch("jarvis.m04_controller.bind_document_tool", fake_bind):
                with self.assertRaisesRegex(RuntimeError, "guard refused"):
                    with guarded_native_document_controller(object(), **self.options()):
                        self.fail("guard refusal must prevent entry")

        self.assertEqual(bind_calls, [])

    def test_binder_failure_releases_controller_scope(self):
        scopes = []
        reader, running = object(), lambda: True

        @contextmanager
        def fake_guarded(**kwargs):
            yield reader, running

        @contextmanager
        def fail_bind(native, *, scope, grant, result_reader, is_running):
            scopes.append(scope)
            self.assertTrue(Path(scope).is_dir())
            raise RuntimeError("binder refused")
            yield None

        with patch("jarvis.m04_controller.guarded_document_controller", fake_guarded):
            with patch("jarvis.m04_controller.bind_document_tool", fail_bind):
                with self.assertRaisesRegex(RuntimeError, "binder refused"):
                    with guarded_native_document_controller(object(), **self.options()):
                        self.fail("binder refusal must propagate")

        self.assertEqual(len(scopes), 1)
        self.assertFalse(Path(scopes[0]).exists())


if __name__ == "__main__":
    unittest.main()
