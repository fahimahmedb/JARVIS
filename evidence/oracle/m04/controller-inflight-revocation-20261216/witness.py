#!/usr/bin/env python3
"""Synthetic in-flight revocation witness for the exact M04 controller source.

Run from a full JARVIS git clone with the source commit below fetched.
No network, credential, Popen, native Hermes registry, Oracle or real project.
"""
import ast
import gc
import hashlib
import platform
import subprocess
import threading
import weakref
from contextlib import contextmanager

CONTROLLER_COMMIT = "818c6cec17eed67036c3ae216749eecbb2691e5f"
PROJECTION_COMMIT = "1bd73702ba8a622f3626773f309a7bc0490bb520"
CONTROLLER_BLOB = "77450c3f3bdbb204b610fe25c7c974a6814b2a56"
PROJECTION_BLOB = "e77afaed5b0722eb708af82a577d1851cda19d8b"

def git_show(spec):
    return subprocess.check_output(["git", "show", spec])

def git_blob_sha1(data):
    header = b"blob " + str(len(data)).encode("ascii") + b"\0"
    return hashlib.sha1(header + data).hexdigest()

controller_raw = git_show(CONTROLLER_COMMIT + ":jarvis/m04_controller.py")
projection_raw = git_show(PROJECTION_COMMIT + ":jarvis/hermes_document.py")
assert git_blob_sha1(controller_raw) == CONTROLLER_BLOB
assert git_blob_sha1(projection_raw) == PROJECTION_BLOB

def extract_functions(raw, names):
    text = raw.decode("utf-8")
    tree = ast.parse(text)
    found = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            found[node.name] = ast.get_source_segment(text, node)
    assert set(found) == set(names), (set(found), set(names))
    return "\n\n".join(found[name] for name in names)

projection_source = extract_functions(projection_raw, ("_request", "document_result"))
projection_tree = ast.parse(projection_source)
assert [n.name for n in projection_tree.body if isinstance(n, ast.FunctionDef)] == [
    "_request", "document_result"
]
controller_text = controller_raw.decode("utf-8")

class Refusal(Exception):
    pass

class DocumentGrant:
    def __init__(self, project, commit, sources):
        self.project, self.commit, self.sources = project, commit, sources
    def __eq__(self, other):
        return type(other) is DocumentGrant and (
            self.project, self.commit, self.sources
        ) == (other.project, other.commit, other.sources)

class PinnedDocument:
    def __init__(self, grant, path):
        self.project, self.commit, self.path = grant.project, grant.commit, path
        self.blob = dict(grant.sources)[path]
        self.sha256, self.size, self.segments = "c" * 64, 4, []

current_doc = [None]
def document_page(doc, index):
    return {"index": index, "text": "safe"}

def verify_document_pages(grant, path, pages):
    return current_doc[0]

def pinned_document_from_bytes(*args, **kwargs):
    raise AssertionError("unexpected normalization")

def document_matches(*args):
    return []

def valid_document_query(value):
    return isinstance(value, str) and bool(value)

globals_for_exec = {
    "contextmanager": contextmanager,
    "Event": threading.Event,
    "Refusal": Refusal,
    "GhReadOnlyGet": None,
    "GitHubDocumentReader": None,
    "document_result": None,
    "DocumentGrant": DocumentGrant,
    "PinnedDocument": PinnedDocument,
    "document_page": document_page,
    "verify_document_pages": verify_document_pages,
    "pinned_document_from_bytes": pinned_document_from_bytes,
    "document_matches": document_matches,
    "valid_document_query": valid_document_query,
    "MAX_DOCUMENT_SEGMENTS": 128,
    "DOCUMENT_SEGMENT_BYTES": 8192,
}
exec(compile(projection_source, "<exact-hermes-document-fragments>", "exec"), globals_for_exec)

def install_controller(raw):
    text = raw.decode("utf-8")
    tree = ast.parse(text)
    node = next(n for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name == "guarded_document_controller")
    function = ast.get_source_segment(text, node)
    exec(compile("@contextmanager\n" + function, "<exact-m04-controller-ast>", "exec"),
         globals_for_exec)

def run_case(mode, controller_bytes, expect_value=False):
    entered, release = threading.Event(), threading.Event()
    refs = {"reader": None, "transport": None}
    attempts = []
    current_doc[0] = None

    class FakeTransport:
        def __init__(self, *args, is_running, **kwargs):
            self.is_running = is_running
            self.token = "SYNTHETIC_ONLY_M04_TOKEN"
            refs["transport"] = weakref.ref(self)
        def __call__(self):
            attempts.append("attempt")
            if self.is_running() is not True:
                raise Refusal("DOCUMENT_REVOKED")
            return {"synthetic": True}

    class FakeReader:
        def __init__(self, repo, project, transport, cache_verified_trees=True):
            self.transport = transport
            refs["reader"] = weakref.ref(self)
        def read_document(self, grant, path):
            entered.set()
            if not release.wait(5):
                raise TimeoutError("release gate timed out")
            if mode == "transport":
                self.transport()
                raise AssertionError("revoked transport unexpectedly succeeded")
            doc = PinnedDocument(grant, path)
            current_doc[0] = doc
            return doc

    globals_for_exec["GhReadOnlyGet"] = FakeTransport
    globals_for_exec["GitHubDocumentReader"] = FakeReader
    install_controller(controller_bytes)

    grant = DocumentGrant("synthetic-project", "a" * 40, (("README.md", "b" * 40),))
    options = dict(
        repo="fixture/repo", grant=grant,
        m03_scope=("fixture-root", "synthetic-project"),
        gh="/synthetic/gh", home="/synthetic/home",
        token="SYNTHETIC_ONLY_M04_TOKEN", max_calls=2, wall_seconds=10,
        is_running=lambda: True,
    )
    outcome = {}
    with globals_for_exec["guarded_document_controller"](**options) as (callback, running):
        def invoke():
            try:
                outcome["value"] = callback(
                    grant, {"path": "README.md", "commit": "a" * 40, "index": 0}
                )
            except Exception as exc:
                outcome["error"] = (type(exc).__name__, str(exc))
        worker = threading.Thread(target=invoke)
        worker.start()
        assert entered.wait(2), "reader did not reach in-flight boundary"
        assert running() is True

    cells = dict(zip(callback.__code__.co_freevars,
                     [cell.cell_contents for cell in callback.__closure__]))
    assert cells["reader"] is None, cells
    assert refs["reader"]() is not None and refs["transport"]() is not None
    if expect_value:
        assert running() is True
    else:
        assert running() is False

    release.set()
    worker.join(3)
    assert not worker.is_alive(), "in-flight callback did not terminate"

    if expect_value:
        assert outcome.get("value") == {"index": 0, "text": "safe"}, outcome
        assert "error" not in outcome
    else:
        assert outcome.get("error") == ("Refusal", "DOCUMENT_REVOKED"), outcome
        assert "value" not in outcome

    assert attempts == (["attempt"] if mode == "transport" else []), attempts
    try:
        callback(grant, {"path": "README.md", "commit": "a" * 40, "index": 0})
        raise AssertionError("escaped callback unexpectedly returned")
    except Refusal as exc:
        assert str(exc) == "DOCUMENT_REVOKED"

    gc.collect()
    assert refs["reader"]() is None
    assert refs["transport"]() is None
    return outcome

print("RUNTIME", platform.python_version(), platform.platform())
print("PASS_EXACT_CONTROLLER_BLOB", CONTROLLER_BLOB)
print("PASS_EXACT_PROJECTION_SOURCE_BLOB", PROJECTION_BLOB)
run_case("transport", controller_raw)
print("PASS_INFLIGHT_REVOKED_AT_TRANSPORT_BOUNDARY")
run_case("local-return", controller_raw)
print("PASS_INFLIGHT_LOCAL_RESULT_REVOKED_BEFORE_PROJECTION")
print("PASS_CLOSURE_REFERENCE_CLEARED_AT_CONTEXT_EXIT")
print("PASS_ACTIVE_READER_RETAINED_ONLY_UNTIL_CALLBACK_UNWINDS")
print("PASS_ESCAPED_CALLBACK_FAILS_CLOSED_AFTER_EXIT")
print("PASS_READER_AND_TRANSPORT_COLLECTED_AFTER_INFLIGHT_RETURN")

mutated = controller_raw.replace(
    b"    finally:\n        revoked.set()\n",
    b"    finally:\n        # MUTATION CONTROL: revoked.set() removed\n",
    1,
)
assert mutated != controller_raw
mutation_sha = git_blob_sha1(mutated)
outcome = run_case("local-return", mutated, expect_value=True)
print("MUTATION_CONTROL_REVOKED_LATCH_REMOVED", mutation_sha)
print("EXPECTED_COUNTEREXAMPLE_INFLIGHT_CALLBACK_RETURNED_AFTER_CONTEXT_EXIT", outcome["value"])
