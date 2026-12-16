#!/usr/bin/env python3
"""Function-level closure-release witness; no JARVIS package/runtime import."""
import ast
import contextlib
import gc
import hashlib
import threading
import weakref

SOURCE = '"""Controller-side M04 wiring, not a new authority or runtime.\n\nUse only within an independently admitted controller process/UID. The caller\nowns the actual M03 authority, credential delivery, repo and immutable grant.\nNever instantiate this context in AIAgent or expose it to model/tool arguments.\n"""\nfrom contextlib import contextmanager\nfrom threading import Event\n\nfrom .core import Refusal\nfrom .github_document import GhReadOnlyGet, GitHubDocumentReader\nfrom .hermes_document import document_result\nfrom .memory import DocumentGrant\n\n@contextmanager\ndef guarded_document_controller(*, repo, grant, m03_scope, gh, home, token,\n                                max_calls, wall_seconds, is_running, timeout=12.0):\n    """Reuse exact GET and projection; share one fail-closed latch for this job.\n\n    m03_scope must be the exact scope value from the trusted M03 status;\n    element 1 is its project identifier. The caller must not derive it from\n    the M04 grant, model or mobile client. This check binds project identity\n    only; it does not prove status freshness, STOP/quiescence, credential\n    isolation or admission.\n\n    A false/unknown/exception from the trusted external guard is terminal for\n    these callbacks, including refusal before the first GET. A fresh context\n    is not itself a fresh admission: M03 must establish that separately.\n    No atomicity with remote effects, credential isolation or OS STOP is\n    established by this helper. It does not retrieve or persist credentials.\n    """\n    if type(grant) is not DocumentGrant or not callable(is_running):\n        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")\n    if (type(m03_scope) not in (tuple, list) or len(m03_scope) < 2\n            or type(m03_scope[1]) is not str or m03_scope[1] != grant.project):\n        raise Refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE")\n    revoked = Event()\n\n    def running():\n        if revoked.is_set():\n            return False\n        try:\n            allowed = is_running() is True\n        except Exception:\n            allowed = False\n        if not allowed:\n            revoked.set()\n        return not revoked.is_set()\n\n    reader = None\n    transport = None\n\n    def result_reader(request_grant, args):\n        if not running():\n            raise Refusal("DOCUMENT_REVOKED")\n        if type(request_grant) is not DocumentGrant or request_grant != grant:\n            raise Refusal("DOCUMENT_REQUEST_SCOPE")\n        active_reader = reader\n        if active_reader is None:\n            raise Refusal("DOCUMENT_REVOKED")\n        try:\n            return document_result(grant, args, active_reader.read_document, running)\n        except Refusal as exc:\n            # Observed canonical drift invalidates this exact grant/context.\n            # Restoring the old HEAD cannot silently readmit it.\n            if str(exc) == "CANONICAL_HEAD_DRIFT":\n                revoked.set()\n            raise\n\n    try:\n        if not running():\n            raise Refusal("DOCUMENT_REVOKED")\n        transport = GhReadOnlyGet(repo, gh, home, token, max_calls=max_calls,\n                                 wall_seconds=wall_seconds, timeout=timeout,\n                                 is_running=running)\n        reader = GitHubDocumentReader(repo, grant.project, transport,\n                                      cache_verified_trees=True)\n        yield result_reader, running\n    finally:\n        revoked.set()\n        # Escaped callbacks cannot read or retain the reader via this closure.\n        # In-flight readers observe the same revoked latch; Python memory is\n        # not claimed to be securely erased.\n        reader = None\n        transport = None\n'
EXPECTED_CONTROLLER_BLOB = "77450c3f3bdbb204b610fe25c7c974a6814b2a56"
raw = SOURCE.encode("utf-8")
actual_blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + bytes([0]) + raw).hexdigest()
assert actual_blob == EXPECTED_CONTROLLER_BLOB, (actual_blob, EXPECTED_CONTROLLER_BLOB)
print("PASS_EXACT_CONTROLLER_SOURCE_BLOB", actual_blob)

class Refusal(Exception):
    pass

class DocumentGrant:
    def __init__(self, project):
        self.project = project

refs = {"reader": [], "transport": []}

class GhReadOnlyGet:
    def __init__(self, repo, gh, home, token, **kwargs):
        self._env = {"GH_TOKEN": token}
        refs["transport"].append(weakref.ref(self))

class GitHubDocumentReader:
    def __init__(self, repo, project, get_json, **kwargs):
        self._get = get_json
        self.project = project
        refs["reader"].append(weakref.ref(self))
    def read_document(self, *args):
        return None

def document_result(grant, args, reader, is_running):
    return {"ok": True}

tree = ast.parse(SOURCE)
node = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
            and n.name == "guarded_document_controller")
module = ast.Module(body=[node], type_ignores=[])
namespace = {
    "contextmanager": contextlib.contextmanager,
    "Event": threading.Event,
    "Refusal": Refusal,
    "DocumentGrant": DocumentGrant,
    "GhReadOnlyGet": GhReadOnlyGet,
    "GitHubDocumentReader": GitHubDocumentReader,
    "document_result": document_result,
}
exec(compile(module, "jarvis/m04_controller.py", "exec"), namespace)
guarded = namespace["guarded_document_controller"]

grant = DocumentGrant("synthetic-p")
callback = None
running = None
with guarded(
    repo="fixture/project", grant=grant,
    m03_scope=["fixture-root", "synthetic-p"],
    gh="/synthetic/gh", home="/synthetic/home",
    token="SYNTHETIC_ONLY_M04_TOKEN",
    max_calls=2, wall_seconds=5, is_running=lambda: True
) as (callback, running):
    cells = dict(zip(callback.__code__.co_freevars, callback.__closure__))
    assert cells["reader"].cell_contents is not None
    assert (cells["reader"].cell_contents._get._env["GH_TOKEN"]
            == "SYNTHETIC_ONLY_M04_TOKEN")
    print("PASS_CONTEXT_READER_AND_SYNTHETIC_TOKEN_PRESENT")

cells = dict(zip(callback.__code__.co_freevars, callback.__closure__))
assert cells["reader"].cell_contents is None
print("PASS_ESCAPED_CALLBACK_READER_CELL_CLEARED")

gc.collect()
assert refs["reader"][-1]() is None
assert refs["transport"][-1]() is None
print("PASS_READER_AND_TRANSPORT_GARBAGE_COLLECTABLE")

try:
    callback(grant, {})
except Refusal as exc:
    assert str(exc) == "DOCUMENT_REVOKED"
    print("PASS_ESCAPED_CALLBACK_FAILS_CLOSED", str(exc))
else:
    raise AssertionError("escaped callback remained callable")

assert cells["reader"].cell_contents is None
print("PASS_SCOPE_M04_CONTROLLER_READER_REFERENCE_RELEASE 5/5")

# Mutation control: removing only the reader-cell release must retain the
# reader and its synthetic-token transport, even though the callback is revoked.
mutated = SOURCE.replace("        reader = None\n        transport = None", "        transport = None")
assert mutated != SOURCE
tree2 = ast.parse(mutated)
node2 = next(n for n in tree2.body if isinstance(n, ast.FunctionDef)
             and n.name == "guarded_document_controller")
module2 = ast.Module(body=[node2], type_ignores=[])
namespace2 = dict(namespace)
exec(compile(module2, "jarvis/m04_controller.py.mutated", "exec"), namespace2)
mutant = namespace2["guarded_document_controller"]
mutant_callback = None
with mutant(
    repo="fixture/project", grant=grant,
    m03_scope=["fixture-root", "synthetic-p"],
    gh="/synthetic/gh", home="/synthetic/home",
    token="SYNTHETIC_ONLY_M04_MUTATION",
    max_calls=2, wall_seconds=5, is_running=lambda: True
) as (mutant_callback, _mutant_running):
    pass
mutant_cells = dict(zip(mutant_callback.__code__.co_freevars,
                        mutant_callback.__closure__))
retained_reader = mutant_cells["reader"].cell_contents
assert retained_reader is not None
assert retained_reader._get._env["GH_TOKEN"] == "SYNTHETIC_ONLY_M04_MUTATION"
gc.collect()
assert refs["reader"][-1]() is not None
assert refs["transport"][-1]() is not None
try:
    mutant_callback(grant, {})
except Refusal as exc:
    assert str(exc) == "DOCUMENT_REVOKED"
else:
    raise AssertionError("mutated callback unexpectedly remained callable")
print("PASS_MUTATION_CONTROL_MISSING_RELEASE_DETECTED")

print("LIMIT=FUNCTION_LEVEL_SOURCE_EXACT_WITH_STUBS; NO_PACKAGE_OR_RUNTIME")
print("LIMIT=OBJECT_REFERENCE_RELEASE_ONLY; NO_SECURE_MEMORY_ERASURE_CLAIM")
print("LIMIT=NO_REAL_TOKEN_NETWORK_PROJECT_ORACLE_QUANT_OR_ACTIVATION")
