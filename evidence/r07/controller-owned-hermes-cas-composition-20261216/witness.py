import base64
import contextvars
import hashlib
import importlib.util
import json
import os
import stat
import sys
import tempfile
import threading
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED_GIT = {
    "jarvis/core.py": "8d94f837c7c40f39e9478fda6715012883c5c6fe",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/github_document.py": "13b895e77c469aac565068a063cf4ee0d8c9cd27",
    "jarvis/m04_controller.py": "be9c32b853a01f267f4903a2d2ca3217d53083fa",
    "jarvis/hermes_document.py": "c23e7d688a330862a7617a2e52765e6b1a83c19a",
    "tools/recovered_skill_guards.py": "33bf7ffaeac5e7147f5584022d64919c3bed4c21",
    "tools/m06_l10_receipt_dev.py": "c6dad37397d7aa2853b3b05822baff6bb5d619f8",
    "tools/m06_l10_transferred_receipt_dev.py": "e494599e204e6dbd5f1a30ae8210a467f2412a6a",
    "tools/m06_l10_native_find_dev.py": "b378c99e4814f1982f9f681756fd27730f98653a",
    "tools/registry.py": "cdb33762d9fdf370ddba65d7f7445e7403ab9d7f",
    "tools/arg_validation.py": "d1084f91c1c7c5f24e129d0b8a407d164aa27288",
    "deploy/hermes/upstream-reference/MANIFEST.json": "f74b68036915ae1d359068860e4eebada03d9fe6",
    "deploy/hermes/upstream-reference/skills/research/grounded-citations/scripts/sources.py": "e824ef56bb7b4092e82c80af9cac0c957abd2caf",
}
source_pins = {}
for relative, expected in EXPECTED_GIT.items():
    raw = (ROOT / relative).read_bytes()
    actual = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
    assert actual == expected, (relative, expected, actual)
    source_pins[relative] = {
        "git_blob": actual,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
    }

# Minimal namespace packages and only the two import shims required by the pinned registry.
tools_pkg = types.ModuleType("tools")
tools_pkg.__path__ = [str(ROOT / "tools")]
sys.modules["tools"] = tools_pkg
jarvis_pkg = types.ModuleType("jarvis")
jarvis_pkg.__path__ = [str(ROOT / "jarvis")]
sys.modules["jarvis"] = jarvis_pkg

scratch = ROOT / "scratch-2"
scratch.mkdir(exist_ok=True)
default_home = str(scratch / "hermes-home-default")
Path(default_home).mkdir(exist_ok=True)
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

hermes_home_module = types.ModuleType("_hermes_home")
hermes_home_module.get_hermes_home = lambda: Path(os.environ["HERMES_HOME"])
sys.modules["_hermes_home"] = hermes_home_module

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

# Exercise the exact manifest-pinned citation helper used by the M06 verifier.
citations = guards._load("citations")
assert citations.quote_in_evidence("alpha beta gamma", "prefix alpha beta gamma suffix")

# M03's exact candidate Store/LeaseScope is exercised against a private SQLite fixture.
scratch = ROOT / "scratch-2"
scratch.mkdir(exist_ok=True)
home_dir = scratch / "hermes-home"
home_dir.mkdir(exist_ok=True)
fixtures = scratch / "fixtures"
fixtures.mkdir(exist_ok=True)
queue_data = b"r07 synthetic queue fixture\n"
(fixtures / "queue.txt").write_bytes(queue_data)
store = core.Store(scratch / "store.sqlite", fixtures, create=True)
queue_sha = hashlib.sha256(queue_data).hexdigest()

def make_scope(project, owner):
    store.submit(project, "line_count", "queue.txt", len(queue_data.splitlines()),
                 queue_sha, label="R07 synthetic integration", capability="local")
    lease = store.claim(owner, seconds=300, available=("local",), allowed_projects=(project,))
    assert lease is not None and lease["project"] == project
    scope = store.scope_for_lease(lease, project)
    assert type(scope) is core.LeaseScope and scope.project == project and scope.is_running()
    return scope

# Exact synthetic Git object graph; all GETs are served by a local in-process double.
def git_oid(kind, data):
    return hashlib.sha1(kind.encode() + b" " + str(len(data)).encode() + b"\0" + data).hexdigest()

repo = "owner/repo"
commit = "a" * 40
path = "fixture.md"
data = (b"# Fixture\n"
        b"alpha beta gamma delta.\n"
        b"second alpha line.\n"
        b"beta gamma delta.\n")
blob_oid = git_oid("blob", data)
tree_data = b"100644 " + path.encode() + b"\0" + bytes.fromhex(blob_oid)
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
transport_stats = {"constructed": 0, "calls": []}

def fake_gh_readonly_get(repo_arg, gh, home, token, **kwargs):
    transport_stats["constructed"] += 1
    is_running = kwargs["is_running"]
    def get_json(request_path):
        if not is_running():
            raise core.Refusal("SYNTHETIC_TRANSPORT_REVOKED")
        transport_stats["calls"].append(request_path)
        if request_path not in api:
            raise core.Refusal("SYNTHETIC_API_PATH_UNKNOWN")
        return api[request_path]
    return get_json

m04_controller.GhReadOnlyGet = fake_gh_readonly_get
native = types.SimpleNamespace(
    registry=registry,
    session_tool_scope=registry_module.session_tool_scope,
    current_session_tool_scope=registry_module.current_session_tool_scope,
)

def grant_for(project):
    return memory.DocumentGrant(project, commit, ((path, blob_oid),))

def controller(lease_scope, grant):
    return m04_controller.guarded_native_document_controller(
        native, repo=repo, grant=grant, gh="synthetic-no-credential",
        home=str(home_dir),
        token="synthetic-only", max_calls=8, wall_seconds=10.0,
        is_running=lease_scope.is_running
    )

def search_args():
    return {"path": path, "commit": commit, "find_many": ["alpha", "beta"]}

def verify_result(grant, lease_scope, result):
    doc = memory.pinned_document_from_bytes(grant, path, blob_oid, data)
    pages = [memory.document_page(doc, i) for i in range(max(1, len(doc.segments)))]
    def is_current(g, p):
        return g == grant and p == path and lease_scope.is_running()
    return m06.verify_find_many_receipt(
        grant, path, ["alpha", "beta"], "alpha", "alpha beta gamma",
        pages, result, is_current
    )

# 1. Nominal M03 LeaseScope -> M04 controller-owned scope -> actual Hermes registry/binder -> M06.
outer_scope = make_scope("r07outer", "r07outer")
inner_scope = make_scope("r07inner", "r07inner")
outer_grant = grant_for("r07outer")
inner_grant = grant_for("r07inner")
nominal_receipt = None
outer_registry_scope = None
inner_registry_scope = None
outer_entry = None
inner_entry = None
calls_before_nominal = len(transport_stats["calls"])

with controller(outer_scope, outer_grant) as (tool_name, outer_running):
    outer_registry_scope = registry_module.current_session_tool_scope()
    assert outer_registry_scope and Path(outer_registry_scope).is_absolute()
    assert str(Path(outer_registry_scope).resolve()) == outer_registry_scope
    assert outer_registry_scope != registry.current_scope_key()
    assert stat.S_IMODE(os.stat(outer_registry_scope).st_mode) == 0o700
    outer_entry = registry.snapshot_registration(tool_name, scope=outer_registry_scope)
    assert outer_entry is not None and outer_entry.handler is not None
    assert registry.snapshot_registration(tool_name, scope=None) is None

    nominal = json.loads(registry.dispatch(tool_name, search_args()))
    assert nominal.get("controller_coverage") == "COMPLETE_VERIFIED"
    assert nominal.get("model_coverage") == "EXCERPTS_ONLY"
    assert len(nominal.get("searches", [])) == 2
    nominal_receipt = verify_result(outer_grant, outer_scope, nominal)
    assert nominal_receipt["claim_status"] == "UNKNOWN"
    assert nominal_receipt["authority_granted"] is False
    assert nominal_receipt["quote_visible_in_verified_excerpt"] is True
    assert nominal_receipt["verified_batch_query_count"] == 2

    # Unknown argument, duplicate query and bool-as-int fail before any transport call.
    before = len(transport_stats["calls"])
    unknown = json.loads(registry.dispatch(tool_name, {**search_args(), "extra": 1}))
    assert "extra" in unknown.get("error", "") and "NOT invoked" in unknown.get("error", "")
    assert len(transport_stats["calls"]) == before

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

    # Native registry session scope is not visible to a bare thread.
    bare = []
    t = threading.Thread(target=lambda: bare.append(registry.dispatch(tool_name, search_args())))
    t.start()
    t.join()
    bare_result = json.loads(bare[0])
    assert "error" in bare_result and len(transport_stats["calls"]) == before

    # Copying the actual ContextVar context makes the same session-scoped entry visible.
    propagated = []
    ctx = contextvars.copy_context()
    def propagated_job():
        propagated_scope = registry_module.current_session_tool_scope()
        try:
            callback_value = outer_scope.is_running()
            callback_error = None
        except Exception as exc:
            callback_value = None
            callback_error = type(exc).__name__
        response = registry.dispatch(tool_name, search_args())
        propagated.append((propagated_scope, callback_value, callback_error, response))
    t = threading.Thread(target=lambda: ctx.run(propagated_job))
    t.start()
    t.join()
    propagated_scope, callback_value, callback_error, response = propagated[0]
    assert propagated_scope == outer_registry_scope
    assert callback_error == "ProgrammingError" and callback_value is None
    propagated_result = json.loads(response)
    assert propagated_result == {"error": "DOCUMENT_READ_REFUSED"}
    assert len(transport_stats["calls"]) == before

    # A nested controller must get a different private scope while the outer entry survives.
    with controller(inner_scope, inner_grant) as (inner_tool_name, inner_running):
        assert inner_tool_name == tool_name
        inner_registry_scope = registry_module.current_session_tool_scope()
        assert inner_registry_scope != outer_registry_scope
        assert stat.S_IMODE(os.stat(inner_registry_scope).st_mode) == 0o700
        inner_entry = registry.snapshot_registration(inner_tool_name, scope=inner_registry_scope)
        assert inner_entry is not None
        assert registry.snapshot_registration(tool_name, scope=outer_registry_scope) is outer_entry
        inner_result = json.loads(registry.dispatch(inner_tool_name, search_args()))
        assert inner_result.get("controller_coverage") == "COMPLETE_VERIFIED"
        inner_receipt = verify_result(inner_grant, inner_scope, inner_result)
        assert inner_receipt["claim_status"] == "UNKNOWN" and inner_receipt["authority_granted"] is False
    assert registry.snapshot_registration(tool_name, scope=inner_registry_scope) is None
    assert registry.snapshot_registration(tool_name, scope=outer_registry_scope) is outer_entry
    assert not Path(inner_registry_scope).exists()

assert registry.snapshot_registration(tool_name, scope=outer_registry_scope) is None
assert not Path(outer_registry_scope).exists()
calls_after_close = len(transport_stats["calls"])
escaped = json.loads(outer_entry.handler(search_args()))
assert escaped == {"error": "DOCUMENT_READ_REFUSED"}
assert len(transport_stats["calls"]) == calls_after_close

# 2. M03 project STOP revokes the exact LeaseScope; M04's controller latch stays revoked after resume.
stop_scope = make_scope("r07stop", "r07stop")
stop_grant = grant_for("r07stop")
stop_status = None
with controller(stop_scope, stop_grant) as (stop_tool_name, stop_running):
    stop_registry_scope = registry_module.current_session_tool_scope()
    first = json.loads(registry.dispatch(stop_tool_name, search_args()))
    assert first.get("controller_coverage") == "COMPLETE_VERIFIED"
    calls_after_first = len(transport_stats["calls"])
    store.stop("r07stop")
    assert stop_scope.is_running() is False
    store.stop("r07stop", value=False)
    assert stop_scope.is_running() is False
    assert stop_running() is False
    blocked = json.loads(registry.dispatch(stop_tool_name, search_args()))
    assert blocked == {"error": "DOCUMENT_READ_REFUSED"}
    assert len(transport_stats["calls"]) == calls_after_first
    stop_status = "PASS_STICKY_REVOCATION_NO_EXTRA_GET"
assert registry.snapshot_registration(stop_tool_name, scope=stop_registry_scope) is None

# 3. Exact Hermes registry replacement + identity-CAS preserves a foreign same-toolset entry.
cas_scope = make_scope("r07cas", "r07cas")
cas_grant = grant_for("r07cas")
cas_registry_scope = None
owned_entry = None
foreign_entry = None
cleanup_conflict = None
stale_restore = None

try:
    with controller(cas_scope, cas_grant) as (cas_tool_name, cas_running):
        cas_registry_scope = registry_module.current_session_tool_scope()
        owned_entry = registry.snapshot_registration(cas_tool_name, scope=cas_registry_scope)
        assert owned_entry is not None
        def foreign_handler(args):
            return json.dumps({"foreign": True})
        foreign_schema = {
            "name": cas_tool_name,
            "description": "synthetic foreign replacement",
            "parameters": {
                "type": "object", "additionalProperties": False,
                "properties": {}, "required": []
            }
        }
        registry.register(
            name=cas_tool_name, toolset="jarvis_m04_document",
            schema=foreign_schema, handler=foreign_handler,
            scope=cas_registry_scope, override=False
        )
        foreign_entry = registry.snapshot_registration(cas_tool_name, scope=cas_registry_scope)
        assert foreign_entry is not None and foreign_entry is not owned_entry
        assert foreign_entry.handler is foreign_handler
        stale_restore = registry.restore_registration(
            cas_tool_name, current=owned_entry, previous=None, scope=cas_registry_scope
        )
        assert stale_restore is False
        assert registry.snapshot_registration(cas_tool_name, scope=cas_registry_scope) is foreign_entry
except core.Refusal as exc:
    cleanup_conflict = str(exc)

assert cleanup_conflict == "NATIVE_DOCUMENT_CLEANUP_CONFLICT"
assert registry.snapshot_registration(cas_tool_name, scope=cas_registry_scope) is foreign_entry
registry.deregister(cas_tool_name, scope=cas_registry_scope)
assert registry.snapshot_registration(cas_tool_name, scope=cas_registry_scope) is None

# Manifest-pinned source identity and all synthetic boundaries are emitted for the receipt.
store.close()
result = {
    "status": "PASS_SCOPE_M03_M04_HERMES_M06_CAS_WITH_CROSS_THREAD_FAIL_CLOSED_LIMIT",
    "runtime": {"python": sys.version.split()[0], "platform": sys.platform},
    "source_git_blobs": {k: v["git_blob"] for k, v in source_pins.items()},
    "source_sha256": {k: v["sha256"] for k, v in source_pins.items()},
    "source_bytes": {k: v["bytes"] for k, v in source_pins.items()},
    "tests": {
        "M03_LeaseScope_to_M04_controller_callback": "PASS",
        "M04_controller_generated_private_native_scope_mode_0700": "PASS",
        "actual_Hermes_registry_nested_scope_isolation": "PASS",
        "M04_native_binder_nominal_document_read": "PASS",
        "M06_find_many_verification": "PASS",
        "unknown_argument_refused_before_transport": "PASS",
        "duplicate_find_many_refused_before_transport": "PASS",
        "bool_index_refused_before_transport": "PASS",
        "bare_thread_refused_without_session_context": "PASS",
        "context_propagated_thread": "EXPECTED_FAIL_CLOSED_SQLITE_THREAD_AFFINITY",
        "escaped_handler_refused_after_close": "PASS",
        "M03_project_STOP_revocation_sticky_no_extra_GET": stop_status,
        "native_registry_stale_identity_CAS_preserves_foreign_entry": "PASS",
        "binder_cleanup_conflict_preserves_foreign_entry": cleanup_conflict,
    },
    "nominal_receipt": nominal_receipt,
    "transport": "synthetic GET JSON double; no network or credential",
    "transport_constructions": transport_stats["constructed"],
    "synthetic_get_calls": len(transport_stats["calls"]),
    "thread_context_scope_propagated": propagated_scope == outer_registry_scope,
    "thread_callback_error": callback_error,
    "thread_dispatch_result": propagated_result,
    "limitations": [
        "The ContextVar scope propagates to a worker thread, but the exact M03 Store-backed LeaseScope uses the default SQLite thread affinity; is_running raises ProgrammingError and M04 fails closed before transport. Whether the admitted Hermes runtime dispatches on another thread remains UNKNOWN."
    ],
    "native_registry": "exact pinned tools.registry.py + tools.arg_validation.py; no full Hermes package import",
    "M03": "exact candidate Store/LeaseScope; direct synthetic Store.claim, not Supervisor",
    "M04": "exact unmerged controller-owned registry-scope candidate",
    "M06": "exact unmerged CAS binder candidate + main verifier modules",
    "claim_status": "UNKNOWN",
    "authority_granted": False,
    "not_tested": [
        "Supervisor lease publication/wiring",
        "trusted request origin",
        "objective_version binding",
        "full JARVIS/Hermes package import or maintained package suites",
        "real GitHub GET, credential, network, real project, Oracle, Quant",
        "model, runtime, iPhone, activation or promotion",
        "hostile arbitrary in-process code outside the supported controller API",
    ],
}
print(json.dumps(result, ensure_ascii=False, indent=2))