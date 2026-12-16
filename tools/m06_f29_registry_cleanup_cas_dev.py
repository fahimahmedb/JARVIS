#!/usr/bin/env python3
"""Source-fragment DEV test for M06 F29 cleanup CAS; no native Hermes import."""
from __future__ import annotations

import ast
import hashlib
import unittest
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "jarvis" / "hermes_document.py"
EXPECTED_FUNCTION_SHA256 = "78fb4783216a7617f5d6e137bbeb50f6ff591c36ddecf9e16f2523a7de6b5915"
SOURCE_TEXT = SOURCE.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE_TEXT)
NODE = next(
    n for n in TREE.body
    if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    and n.name == "bind_document_tool"
)
FUNCTION_TEXT = ast.get_source_segment(SOURCE_TEXT, NODE)
if hashlib.sha256(FUNCTION_TEXT.encode("utf-8")).hexdigest() != EXPECTED_FUNCTION_SHA256:
    raise SystemExit("BIND_DOCUMENT_TOOL_SOURCE_PIN_MISMATCH")

TOOL_NAME = "jarvis_document_page"
TOOLSET = "jarvis_document"
MAX_DOCUMENT_SEGMENTS = 8
SCOPE = "/tmp/m06-f29-cas-session"
ERROR = {"error": "closed"}

class Refusal(Exception):
    pass

class DocumentGrant:
    def __init__(self):
        self.sources = (("docs/fixture.md", "a" * 40),)
        self.commit = "a" * 40

class ToolEntry:
    def __init__(self, name, toolset, handler):
        self.name = name
        self.toolset = toolset
        self.handler = handler

class FakeRegistry:
    def __init__(self):
        self.global_entries = {}
        self.scoped = {}
        self.snapshot_calls = 0
        self.replace_after_snapshot = None
        self.replace_after_restore = False
        self.replacement = None
        self.register_calls = 0
        self.restore_calls = 0
        self.deregister_calls = 0

    def current_scope_key(self):
        return "/profile"

    def get_entry(self, name, scope=None):
        if scope is None:
            return self.global_entries.get(name)
        return self.scoped.get(scope, {}).get(name)

    def get_tool_names_for_toolset(self, toolset):
        entries = list(self.global_entries.values())
        for scoped in self.scoped.values():
            entries.extend(scoped.values())
        return sorted(e.name for e in entries if e.toolset == toolset)

    def register(self, *, name, toolset, schema, handler, scope, override,
                 max_result_size_chars, execution_timeout):
        self.register_calls += 1
        target = self.scoped.setdefault(scope, {})
        if name in target:
            raise ValueError("collision")
        target[name] = ToolEntry(name, toolset, handler)

    def snapshot_registration(self, name, *, scope=None):
        self.snapshot_calls += 1
        entry = self.scoped.get(scope, {}).get(name)
        if self.snapshot_calls == self.replace_after_snapshot:
            self.scoped.setdefault(scope, {})[name] = self.replacement
        return entry

    def restore_registration(self, name, current, previous, *, scope=None):
        self.restore_calls += 1
        target = self.scoped.setdefault(scope, {})
        if target.get(name) is not current:
            return False
        if previous is None:
            target.pop(name, None)
        else:
            target[name] = previous
        if self.replace_after_restore:
            target[name] = self.replacement
        return True

    def deregister(self, name, *, scope=None):
        self.deregister_calls += 1
        self.scoped.get(scope, {}).pop(name, None)

class FakeNative:
    def __init__(self, registry):
        self.registry = registry
        self.current_scope = "/profile"

    @contextmanager
    def session_tool_scope(self, scope):
        previous = self.current_scope
        self.current_scope = scope
        try:
            yield
        finally:
            self.current_scope = previous

    def current_session_tool_scope(self):
        return self.current_scope

def _error():
    return ERROR

def _request(grant, args):
    return None

def document_result(grant, args, reader, allowed):
    return {"text": "synthetic"}

def _checked_projection(grant, args, row):
    return {"ok": True, "text": row["text"]}

NAMESPACE = {
    "contextmanager": contextmanager,
    "Path": Path,
    "DocumentGrant": DocumentGrant,
    "Refusal": Refusal,
    "TOOL_NAME": TOOL_NAME,
    "TOOLSET": TOOLSET,
    "MAX_DOCUMENT_SEGMENTS": MAX_DOCUMENT_SEGMENTS,
    "_error": _error,
    "_request": _request,
    "document_result": document_result,
    "_checked_projection": _checked_projection,
}
exec(compile(ast.Module(body=[NODE], type_ignores=[]), str(SOURCE), "exec"), NAMESPACE)
bind_document_tool = NAMESPACE["bind_document_tool"]

def make_context(registry):
    native = FakeNative(registry)
    return bind_document_tool(
        native,
        scope=SCOPE,
        grant=DocumentGrant(),
        reader=lambda *args: {"text": "synthetic"},
        is_running=lambda: True,
    )

class CleanupCASTests(unittest.TestCase):
    def test_normal_exit_uses_cas_and_disables_old_handler(self):
        registry = FakeRegistry()
        with make_context(registry) as name:
            self.assertEqual(name, TOOL_NAME)
            owned = registry.scoped[SCOPE][TOOL_NAME]
            self.assertEqual(owned.handler({}), {"ok": True, "text": "synthetic"})
        self.assertNotIn(TOOL_NAME, registry.scoped.get(SCOPE, {}))
        self.assertEqual(registry.restore_calls, 1)
        self.assertEqual(registry.deregister_calls, 0)
        self.assertEqual(owned.handler({}), ERROR)

    def test_exceptional_exit_still_cleans_owned_entry(self):
        registry = FakeRegistry()
        with self.assertRaisesRegex(RuntimeError, "sentinel"):
            with make_context(registry):
                raise RuntimeError("sentinel")
        self.assertNotIn(TOOL_NAME, registry.scoped.get(SCOPE, {}))
        self.assertEqual(registry.restore_calls, 1)
        self.assertEqual(registry.deregister_calls, 0)

    def test_replacement_between_snapshot_and_cas_is_preserved(self):
        registry = FakeRegistry()
        replacement = ToolEntry(TOOL_NAME, TOOLSET, lambda args: "replacement")
        registry.replacement = replacement
        registry.replace_after_snapshot = 2
        with self.assertRaisesRegex(Refusal, "NATIVE_DOCUMENT_CLEANUP_CONFLICT"):
            with make_context(registry):
                owned = registry.scoped[SCOPE][TOOL_NAME]
        self.assertIs(registry.scoped[SCOPE][TOOL_NAME], replacement)
        self.assertEqual(registry.restore_calls, 1)
        self.assertEqual(registry.deregister_calls, 0)
        self.assertEqual(owned.handler({}), ERROR)

    def test_replacement_observed_at_cleanup_is_preserved(self):
        registry = FakeRegistry()
        replacement = ToolEntry(TOOL_NAME, TOOLSET, lambda args: "replacement")
        registry.replacement = replacement
        with self.assertRaisesRegex(Refusal, "NATIVE_DOCUMENT_CLEANUP_CONFLICT"):
            with make_context(registry):
                registry.scoped[SCOPE][TOOL_NAME] = replacement
        self.assertIs(registry.scoped[SCOPE][TOOL_NAME], replacement)
        self.assertEqual(registry.restore_calls, 0)
        self.assertEqual(registry.deregister_calls, 0)

    def test_replacement_after_cas_is_not_deleted(self):
        registry = FakeRegistry()
        replacement = ToolEntry(TOOL_NAME, TOOLSET, lambda args: "replacement")
        registry.replacement = replacement
        registry.replace_after_restore = True
        with self.assertRaisesRegex(Refusal, "NATIVE_DOCUMENT_CLEANUP_FAILED"):
            with make_context(registry):
                pass
        self.assertIs(registry.scoped[SCOPE][TOOL_NAME], replacement)
        self.assertEqual(registry.restore_calls, 1)
        self.assertEqual(registry.deregister_calls, 0)

    def test_missing_cas_api_refuses_before_registration(self):
        class NoCASRegistry(FakeRegistry):
            restore_registration = None
        registry = NoCASRegistry()
        with self.assertRaisesRegex(Refusal, "NATIVE_DOCUMENT_CAS_UNAVAILABLE"):
            with make_context(registry):
                pass
        self.assertEqual(registry.register_calls, 0)
        self.assertEqual(registry.restore_calls, 0)
        self.assertEqual(registry.deregister_calls, 0)

if __name__ == "__main__":
    unittest.main(verbosity=2)
