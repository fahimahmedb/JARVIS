import base64
import contextvars
import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import threading
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED = {
    "tools/registry.py": "6589558de2ccc474d7668315ba98f121f5084ec7ff504b61e6ab96c16c856942",
    "tools/arg_validation.py": "6bdcc9f422801ac4a9102da1493bd063973e3f8e3cf804f2e3da573881ea4567",
    "tools/recovered_skill_guards.py": "fa25e940718007c7cee09159c11e91cf5520c5cadd2321d716a018f88461d179",
    "tools/m06_l10_receipt_dev.py": "175ae20e5ec9930a33d3075cb226c4bfed1831d9bc6d294f236b21cfb38d8182",
    "tools/m06_l10_transferred_receipt_dev.py": "5f1289a5d156e37a3a8ba61328e2509a12b5148cbe2e987ba9fe981c36542ba7",
    "tools/m06_l10_native_find_dev.py": "322b551a1b75747ac2bd4c5ffa029e65450b2099d5f94ddaa05d7786d54fdc16",
    "jarvis/core.py": "3e7fa8fac0a0504e6c7b0d35cbdb3e242588586ecdb8d5702e89539386d4e41d",
    "jarvis/model.py": "e28b85bc8af76afd763b6edfabb6eb13f4a51a09d4e1c2066aec71743416a984",
    "jarvis/memory.py": "58ce8fc047babfafd6eebfd9b65273600d0a4e2fc79929a1f0c89e6b63b9c673",
    "jarvis/github_document.py": "f901edc5f9aa19c5b98814fb1c305ceb8e20948fd536f3641ae8ac539af9d5ed",
    "jarvis/hermes_document.py": "0a2ab05b9bf292bf24c11aa9c64c88c5d3486d3d6af7309c165139edfbe51abd",
    "jarvis/m04_controller.py": "27effdd6298bcac41bd3b8f6982b3d250e2a5e44d6b6e5c0318777884ef91ed9",
    "deploy/hermes/upstream-reference/MANIFEST.json": "33e4c67915c4e7002ca67b6d534ed8427c0722517dcf249e4f7707548b21641c",
    "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py": "0c216e29e092faedcaa1ebae129db15dfc100465169490704b3628446db96788",
}
for relative, expected in EXPECTED.items():
    actual = hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
    assert actual == expected, (relative, expected, actual)

# Minimal namespace packages; every loaded application module below is exact pinned source.
tools_pkg = types.ModuleType("tools")
tools_pkg.__path__ = [str(ROOT / "tools")]
sys.modules["tools"] = tools_pkg
jarvis_pkg = types.ModuleType("jarvis")
jarvis_pkg.__path__ = [str(ROOT / "jarvis")]
sys.modules["jarvis"] = jarvis_pkg

default_home = tempfile.mkdtemp(prefix="r07-hermes-home-")
os.environ["HERMES_HOME"] = default_home

def hermes_home_key(path=None):
    value = Path(path) if path is not None else Path(os.environ["HERMES_HOME"])
    return os.path.normcase(str(value.expanduser().resolve()))

constants = types.ModuleType("hermes_constants")
constants.hermes_home_key = hermes_home_key
constants.normalize_scope = lambda scope: hermes_home_key(scope) if scope is not None else None
sys.modules["hermes_constants"] = constants

context = types.ModuleType("tools.context")
context.hosted_tool_refusal = lambda tool_name: None
context.run_async = lambda awaitable: None
sys.modules["tools.context"] = context

def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module

core = load("jarvis.core", "jarvis/core.py")
model = load("jarvis.model", "jarvis/model.py")
memory = load("jarvis.memory", "jarvis/memory.py")
github_document = load("jarvis.github_document", "jarvis/github_document.py")
hermes_document = load("jarvis.hermes_document", "jarvis/hermes_document.py")
m04_controller = load("jarvis.m04_controller", "jarvis/m04_controller.py")
guards = load("tools.recovered_skill_guards", "tools/recovered_skill_guards.py")
m06_receipt = load("tools.m06_l10_receipt_dev", "tools/m06_l10_receipt_dev.py")
m06_transfer = load("tools.m06_l10_transferred_receipt_dev", "tools/m06_l10_transferred_receipt_dev.py")
m06 = load("tools.m06_l10_native_find_dev", "tools/m06_l10_native_find_dev.py")
registry_module = load("tools.registry", "tools/registry.py")
arg_validation = load("tools.arg_validation", "tools/arg_validation.py")
registry = registry_module.registry


# Exercise the exact pinned recovered-skill guard and its manifest-pinned citation helper.
citations = guards._load("citations")
assert citations.quote_in_evidence("alpha beta gamma", "prefix alpha beta gamma suffix")

def git_oid(kind, data):
    return hashlib.sha1(kind.encode() + b" " + str(len(data)).encode() + bytes([0]) + data).hexdigest()

repo = "owner/repo"
project = "synthetic"
path = "fixture.md"
commit = "a" * 40
data = b"# Fixture" + bytes([10]) + b"alpha first alpha duplicate." + bytes([10]) + b"alpha second line." + bytes([10]) + b"alpha third line." + bytes([10]) + b"alpha fourth line." + bytes([10]) + b"beta beta line." + bytes([10]) + b"alpha alpha beta beta gamma delta." + bytes([10])
blob_oid = git_oid("blob", data)
tree_data = b"100644 " + path.encode() + bytes([0]) + bytes.fromhex(blob_oid)
tree_oid = git_oid("tree", tree_data)
api = {
    "repos/" + repo + "/git/ref/heads/main": {
        "ref": "refs/heads/main", "object": {"type": "commit", "sha": commit}
    },
    "repos/" + repo + "/git/commits/" + commit: {
        "sha": commit, "tree": {"sha": tree_oid}
    },
    "repos/" + repo + "/git/trees/" + tree_oid: {
        "sha": tree_oid, "truncated": False,
        "tree": [{"path": path, "mode": "100644", "type": "blob", "sha": blob_oid, "size": len(data)}]
    },
    "repos/" + repo + "/git/blobs/" + blob_oid: {
        "sha": blob_oid, "size": len(data), "encoding": "base64",
        "content": base64.b64encode(data).decode("ascii")
    }
}
transport_stats = {"constructed": 0, "calls": [], "blob_reads": 0}
active = {"api": api, "revoke_after_blob": False, "running_state": {"ok": True}}

def fake_gh_readonly_get(repo_arg, gh, home, token, **kwargs):
    transport_stats["constructed"] += 1
    is_running = kwargs["is_running"]
    current_api = active["api"]
    def get_json(request_path):
        if not is_running():
            raise core.Refusal("SYNTHETIC_TRANSPORT_REVOKED")
        transport_stats["calls"].append(request_path)
        if request_path.endswith("/git/blobs/" + blob_oid):
            transport_stats["blob_reads"] += 1
            if active["revoke_after_blob"]:
                active["running_state"]["ok"] = False
        if request_path not in current_api:
            raise core.Refusal("SYNTHETIC_API_PATH_UNKNOWN")
        return current_api[request_path]
    return get_json

m04_controller.GhReadOnlyGet = fake_gh_readonly_get

def current_running():
    return active["running_state"]["ok"]

grant = memory.DocumentGrant(project, commit, ((path, blob_oid),))
scope = str(Path(tempfile.mkdtemp(prefix="r07-session-scope-")).resolve())
native = types.SimpleNamespace(
    registry=registry,
    session_tool_scope=registry_module.session_tool_scope,
    current_session_tool_scope=registry_module.current_session_tool_scope,
)
args = {"path": path, "commit": commit, "find_many": ["alpha", "beta"]}
queries = ["alpha", "beta"]
quote = "alpha alpha beta"
transport_start = transport_stats["constructed"]
result_reader_saved = None
running_saved = None
tool_name_saved = None
nominal = None
receipt = None
pages = None

with m04_controller.guarded_document_controller(
    repo=repo, grant=grant, m03_scope=("synthetic-session", project),
    gh="synthetic-no-credential", home=tempfile.mkdtemp(prefix="r07-gh-home-"),
    token="synthetic-only", max_calls=8, wall_seconds=10.0, is_running=current_running
) as (result_reader, running):
    result_reader_saved = result_reader
    running_saved = running
    with hermes_document.bind_document_tool(
        native, scope=scope, grant=grant, is_running=running, result_reader=result_reader
    ) as tool_name:
        tool_name_saved = tool_name
        with registry_module.session_tool_scope(scope):
            wire = registry.dispatch(tool_name, args)
            nominal = json.loads(wire)
            assert nominal.get("controller_coverage") == "COMPLETE_VERIFIED"
            assert nominal.get("model_coverage") == "EXCERPTS_ONLY"
            assert len(nominal.get("searches", [])) == 2
            alpha_search, beta_search = nominal["searches"]
            assert (alpha_search["query"], alpha_search["matching_lines"], alpha_search["shown"], alpha_search["omitted"]) == ("alpha", 5, 3, 2)
            assert [hit["line"] for hit in alpha_search["matches"]] == [4, 5, 7]
            assert (beta_search["query"], beta_search["matching_lines"], beta_search["shown"], beta_search["omitted"]) == ("beta", 2, 2, 0)
            assert [hit["line"] for hit in beta_search["matches"]] == [6, 7]
            assert [hit["column"] for hit in beta_search["matches"]] == [1, 13]
            assert sum(hit["excerpt"].count("beta") for hit in beta_search["matches"]) == 4
            assert len(beta_search["matches"]) == 2
            assert alpha_search["matches"][-1]["excerpt"].count("alpha") == 2

            doc = memory.pinned_document_from_bytes(grant, path, blob_oid, data)
            pages = [memory.document_page(doc, i) for i in range(max(1, len(doc.segments)))]
            current_calls = {"count": 0}
            def is_current(g, p):
                current_calls["count"] += 1
                return g == grant and p == path and running()
            receipt = m06.verify_find_many_receipt(
                grant, path, queries, "alpha", quote, pages, nominal, is_current
            )
            assert receipt["claim_status"] == "UNKNOWN"
            assert receipt["authority_granted"] is False
            assert receipt["quote_visible_in_verified_excerpt"] is True
            assert receipt["verified_batch_query_count"] == 2

            # Unknown top-level argument is rejected by exact registry/validator before transport.
            before = len(transport_stats["calls"])
            unknown = json.loads(registry.dispatch(tool_name, {**args, "extra": 1}))
            assert "extra" in unknown["error"] and "NOT invoked" in unknown["error"]
            assert len(transport_stats["calls"]) == before

            # Schema-name validation alone does not check values; the exact M04 _request does.
            duplicate = json.loads(registry.dispatch(tool_name, {
                "path": path, "commit": commit, "find_many": ["alpha", "alpha"]
            }))
            assert duplicate == {"error": "DOCUMENT_READ_REFUSED"}
            assert len(transport_stats["calls"]) == before

            bool_index = json.loads(registry.dispatch(tool_name, {
                "path": path, "commit": commit, "index": True
            }))
            assert bool_index == {"error": "DOCUMENT_READ_REFUSED"}
            assert len(transport_stats["calls"]) == before

            # A bare worker thread cannot see the session-scoped registration.
            bare = []
            before = len(transport_stats["calls"])
            t = threading.Thread(target=lambda: bare.append(registry.dispatch(tool_name, args)))
            t.start()
            t.join()
            bare_result = json.loads(bare[0])
            assert "error" in bare_result and len(transport_stats["calls"]) == before

            # Copying the actual registry ContextVar context makes the same call visible.
            propagated = []
            ctx = contextvars.copy_context()
            t = threading.Thread(target=lambda: propagated.append(ctx.run(registry.dispatch, tool_name, args)))
            t.start()
            t.join()
            propagated_result = json.loads(propagated[0])
            assert propagated_result.get("controller_coverage") == "COMPLETE_VERIFIED"

        assert registry.get_entry(tool_name, scope=scope) is not None

assert registry.get_entry(tool_name, scope=scope) is None

# Escaped controller callback after close is terminal before another transport call.
before_close_calls = len(transport_stats["calls"])
try:
    result_reader_saved(grant, args)
    escaped = "UNEXPECTED_SUCCESS"
except core.Refusal as exc:
    escaped = str(exc)
assert escaped == "DOCUMENT_REVOKED"
assert len(transport_stats["calls"]) == before_close_calls

# Project mismatch and revoked-at-entry fail before transport construction.
constructed_before = transport_stats["constructed"]
try:
    with m04_controller.guarded_document_controller(
        repo=repo, grant=grant, m03_scope=("synthetic-session", "other-project"),
        gh="synthetic", home=tempfile.mkdtemp(), token="synthetic", max_calls=8,
        wall_seconds=10.0, is_running=current_running
    ):
        raise AssertionError("project mismatch unexpectedly entered")
except core.Refusal as exc:
    project_mismatch = str(exc)
assert project_mismatch == "DOCUMENT_CONTROLLER_PROJECT_SCOPE"
assert transport_stats["constructed"] == constructed_before

active["running_state"] = {"ok": False}
try:
    with m04_controller.guarded_document_controller(
        repo=repo, grant=grant, m03_scope=("synthetic-session", project),
        gh="synthetic", home=tempfile.mkdtemp(), token="synthetic", max_calls=8,
        wall_seconds=10.0, is_running=current_running
    ):
        raise AssertionError("revoked controller unexpectedly entered")
except core.Refusal as exc:
    entry_revocation = str(exc)
assert entry_revocation == "DOCUMENT_REVOKED"
assert transport_stats["constructed"] == constructed_before

# Revocation after the blob fetch prevents the reader's final HEAD check and no projection escapes.
active["running_state"] = {"ok": True}
active["revoke_after_blob"] = True
revoked_scope = str(Path(tempfile.mkdtemp(prefix="r07-revoke-scope-")).resolve())
with m04_controller.guarded_document_controller(
    repo=repo, grant=grant, m03_scope=("synthetic-session", project),
    gh="synthetic", home=tempfile.mkdtemp(), token="synthetic", max_calls=8,
    wall_seconds=10.0, is_running=current_running
) as (rev_reader, rev_running):
    with hermes_document.bind_document_tool(
        native, scope=revoked_scope, grant=grant, is_running=rev_running, result_reader=rev_reader
    ) as rev_name:
        with registry_module.session_tool_scope(revoked_scope):
            revocation_wire = json.loads(registry.dispatch(rev_name, args))
            assert revocation_wire == {"error": "DOCUMENT_READ_REFUSED"}
            assert "source_blob" not in revocation_wire
assert active["revoke_after_blob"] is True

# M06's final current-authority check refuses a revocation that occurs at its last gate.
active["revoke_after_blob"] = False
active["running_state"] = {"ok": True}
final_checks = {"count": 0}
def final_gate_current(g, p):
    final_checks["count"] += 1
    return final_checks["count"] <= 7
try:
    m06.verify_find_many_receipt(grant, path, queries, "alpha", quote, pages, nominal, final_gate_current)
    final_revocation = "UNEXPECTED_SUCCESS"
except core.Refusal as exc:
    final_revocation = str(exc)
assert final_revocation == "TRANSFER_AUTHORITY_NOT_CURRENT"
assert final_checks["count"] == 8

assert receipt["claim_status"] == "UNKNOWN" and receipt["authority_granted"] is False
assert transport_stats["constructed"] == 2
assert transport_stats["blob_reads"] >= 3
print(json.dumps({
    "status": "PASS_SCOPE_EXACT_M04_HERMES_M06_MODULES",
    "exact_modules": [
        "jarvis.core", "jarvis.model", "jarvis.memory", "jarvis.github_document",
        "jarvis.hermes_document", "jarvis.m04_controller", "tools.recovered_skill_guards",
        "tools.m06_l10_receipt_dev", "tools.m06_l10_transferred_receipt_dev",
        "tools.m06_l10_native_find_dev", "tools.registry", "tools.arg_validation"
    ],
    "manifest_pinned_citations_loaded": True,
    "nominal_receipt": receipt,
    "find_many_semantics": {
        "alpha": {"matching_lines": alpha_search["matching_lines"], "shown": alpha_search["shown"],
                  "omitted": alpha_search["omitted"], "lines": [hit["line"] for hit in alpha_search["matches"]]},
        "beta": {"matching_lines": beta_search["matching_lines"], "shown": beta_search["shown"],
                 "omitted": beta_search["omitted"], "lines": [hit["line"] for hit in beta_search["matches"]]},
        "beta_occurrences_in_returned_excerpts": sum(hit["excerpt"].count("beta") for hit in beta_search["matches"]),
        "beta_match_records": len(beta_search["matches"]),
        "omitted_zero_is_occurrence_exhaustiveness": False
    },
    "unknown_arg": "REFUSED_BEFORE_TRANSPORT",
    "duplicate_find_many": "REFUSED_BEFORE_TRANSPORT",
    "bool_index": "REFUSED_BEFORE_TRANSPORT",
    "bare_thread": "REFUSED_WITHOUT_SESSION_CONTEXT",
    "propagated_thread": "PASS_WITH_SESSION_CONTEXT",
    "escaped_callback": escaped,
    "project_mismatch": project_mismatch,
    "entry_revocation": entry_revocation,
    "revocation_during_read": "REFUSED_NO_PROJECTION",
    "m06_final_revocation": final_revocation,
    "m06_final_current_checks": final_checks["count"],
    "transport_constructions": transport_stats["constructed"],
    "synthetic_get_calls": len(transport_stats["calls"]),
    "synthetic_blob_reads": transport_stats["blob_reads"],
    "m03_authority": "SYNTHETIC_FIXTURE_ONLY",
    "transport": "SYNTHETIC_GET_JSON_DOUBLE; actual GitHubDocumentReader",
    "claim_status": "UNKNOWN",
    "authority_granted": False,
    "limits": [
        "No full package import, no actual GhReadOnlyGet, no network or credential",
        "M03 scope is a synthetic tuple, not trusted origin proof",
        "No real project, Oracle, Quant, model, or iPhone path"
    ]
}, ensure_ascii=False, indent=2))

