import base64
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXPECTED_GIT = {
    "jarvis/core.py": "8d94f837c7c40f39e9478fda6715012883c5c6fe",
    "jarvis/model.py": "7bb5dae15b35432b3efdf552f57cdeb5cb0722b4",
    "jarvis/supervisor.py": "1abc6f00e0433c47b7ce999c20a2a374989b14cb",
    "jarvis/memory.py": "74fe8113f3512d58450d3342d33ed8cdaebd8d56",
    "jarvis/github_document.py": "b0af82fd88e9c737f3ecbb53300bdbfd6a35e1be",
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

scratch = ROOT / "scratch"
scratch.mkdir(exist_ok=True)
default_home = scratch / "hermes-home-default"
default_home.mkdir(mode=0o700, exist_ok=True)
os.environ["HERMES_HOME"] = str(default_home.resolve())

tools_pkg = types.ModuleType("tools")
tools_pkg.__path__ = [str(ROOT / "tools")]
sys.modules["tools"] = tools_pkg
jarvis_pkg = types.ModuleType("jarvis")
jarvis_pkg.__path__ = [str(ROOT / "jarvis")]
sys.modules["jarvis"] = jarvis_pkg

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
supervisor_module = load("jarvis.supervisor", "jarvis/supervisor.py")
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
citations = guards._load("citations")
assert citations.quote_in_evidence("alpha beta gamma", "prefix alpha beta gamma suffix")

# M03 Supervisor-owned claim, private local SQLite plus two synthetic GitMemory repositories.
fixtures = scratch / "fixtures"
fixtures.mkdir(mode=0o700, exist_ok=True)
queue_data = b"r07 live GH synthetic queue\n"
(fixtures / "queue.txt").write_bytes(queue_data)
store = core.Store(scratch / "store.sqlite", fixtures, create=True)
queue_sha = hashlib.sha256(queue_data).hexdigest()
store.submit("r07livegh", "line_count", "queue.txt", len(queue_data.splitlines()),
             queue_sha, label="R07 synthetic admitted project", priority=1, capability="local")
store.submit("r07other", "line_count", "queue.txt", len(queue_data.splitlines()),
             queue_sha, label="R07 higher-priority non-granted project", priority=100, capability="local")

workspace = scratch / "workspace"
workspace.mkdir(mode=0o700, exist_ok=True)
git_env = {
    "PATH": os.defpath, "LANG": "C", "LC_ALL": "C",
    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_AUTHOR_NAME": "R07 Synthetic", "GIT_AUTHOR_EMAIL": "r07@example.invalid",
    "GIT_COMMITTER_NAME": "R07 Synthetic", "GIT_COMMITTER_EMAIL": "r07@example.invalid",
    "GIT_TERMINAL_PROMPT": "0",
}
def init_git_memory(project):
    repo_dir = workspace / project
    repo_dir.mkdir(mode=0o700, exist_ok=True)
    (repo_dir / "jarvis.json").write_text(json.dumps({"project": project, "tasks": []}), encoding="utf-8")
    subprocess.run(["git", "-C", str(repo_dir), "init", "-b", "main"],
                   check=True, env=git_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "-C", str(repo_dir), "add", "jarvis.json"],
                   check=True, env=git_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "-C", str(repo_dir), "-c", "user.name=R07 Synthetic",
                    "-c", "user.email=r07@example.invalid", "-c", "commit.gpgsign=false",
                    "commit", "-m", "synthetic GitMemory fixture"],
                   check=True, env=git_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return memory.GitMemory(workspace, project, project)

memory_target = init_git_memory("r07livegh")
memory_other = init_git_memory("r07other")
supervisor = supervisor_module.Supervisor(store, [memory_target, memory_other])

# Synthetic Git objects served by a local fake gh executable, not by network or real gh.
repo = "owner/repo"
commit = "b" * 40
path = "fixture.md"
data = (b"# Fixture\n"
        b"alpha beta gamma delta.\n"
        b"second alpha line.\n"
        b"beta gamma delta.\n")
def git_oid(kind, payload):
    return hashlib.sha1(kind.encode() + b" " + str(len(payload)).encode() + b"\0" + payload).hexdigest()
blob_oid = git_oid("blob", data)
tree_data = b"100644 " + path.encode() + b"\0" + bytes.fromhex(blob_oid)
tree_oid = git_oid("tree", tree_data)
api = {
    "ref.json": {"ref": "refs/heads/main", "object": {"type": "commit", "sha": commit}},
    "commit.json": {"sha": commit, "tree": {"sha": tree_oid}},
    "tree.json": {"sha": tree_oid, "truncated": False, "tree": [
        {"path": path, "mode": "100644", "type": "blob", "sha": blob_oid, "size": len(data)}
    ]},
    "blob.json": {"sha": blob_oid, "size": len(data), "encoding": "base64",
                  "content": base64.b64encode(data).decode("ascii")},
}
api_dir = scratch / "api"
api_dir.mkdir(mode=0o700, exist_ok=True)
for name, payload in api.items():
    (api_dir / name).write_text(json.dumps(payload), encoding="utf-8")

home_dir = scratch / "safe-home"
home_dir.mkdir(mode=0o700, exist_ok=True)
config_dir = home_dir / "gh"
config_dir.mkdir(mode=0o700, exist_ok=True)
fake_bin = scratch / "fake-bin"
fake_bin.mkdir(mode=0o700, exist_ok=True)
calls_file = scratch / "fake-gh-calls.log"
fake_gh = fake_bin / "gh"
fake_script = f'''#!/bin/sh
endpoint=
for arg in "$@"; do endpoint="$arg"; done
if [ "$HOME" != "{home_dir.resolve()}" ] || [ "$GH_CONFIG_DIR" != "{config_dir.resolve()}" ] || [ "$GH_TOKEN" != "synthetic-only" ]; then
  printf '%s\\n' "SYNTHETIC_ENV_MISMATCH" >&2
  exit 41
fi
printf '%s\\n' "$endpoint" >> "{calls_file}"
case "$endpoint" in
  "repos/owner/repo/git/ref/heads/main") /bin/cat "{api_dir}/ref.json" ;;
  "repos/owner/repo/git/commits/{commit}") /bin/cat "{api_dir}/commit.json" ;;
  "repos/owner/repo/git/trees/{tree_oid}") /bin/cat "{api_dir}/tree.json" ;;
  "repos/owner/repo/git/blobs/{blob_oid}") /bin/cat "{api_dir}/blob.json" ;;
  *) printf '%s\\n' '{{"error":"UNKNOWN_SYNTHETIC_ENDPOINT"}}'; exit 42 ;;
esac
'''
fake_gh.write_text(fake_script, encoding="utf-8")
os.chmod(fake_gh, 0o700)
assert fake_gh.is_file() and os.access(fake_gh, os.X_OK)
assert stat.S_IMODE(os.stat(home_dir).st_mode) == 0o700
assert stat.S_IMODE(os.stat(config_dir).st_mode) == 0o700

native = types.SimpleNamespace(
    registry=registry,
    session_tool_scope=registry_module.session_tool_scope,
    current_session_tool_scope=registry_module.current_session_tool_scope,
)
grant = memory.DocumentGrant("r07livegh", commit, ((path, blob_oid),))
lease, is_running = supervisor.claim_document_scope(
    grant, owner="r07-supervisor-worker", seconds=300, available=("local",)
)
assert lease is not None and lease["project"] == grant.project
assert is_running() is True
assert set({"path": path, "commit": commit, "find_many": ["alpha", "beta"]}) == {"path", "commit", "find_many"}
def controller():
    return m04_controller.guarded_native_document_controller(
        native, repo=repo, grant=grant,
        gh=str(fake_gh.resolve()), home=str(home_dir.resolve()),
        token="synthetic-only", max_calls=8, wall_seconds=10.0,
        is_running=is_running
    )

def search_args():
    return {"path": path, "commit": commit, "find_many": ["alpha", "beta"]}

def verify_result(result):
    doc = memory.pinned_document_from_bytes(grant, path, blob_oid, data)
    pages = [memory.document_page(doc, i) for i in range(max(1, len(doc.segments)))]
    return m06.verify_find_many_receipt(
        grant, path, ["alpha", "beta"], "alpha", "alpha beta gamma", pages,
        result, lambda g, p: g == grant and p == path and is_running()
    )

# 1. Exact GhReadOnlyGet candidate -> actual GitHubDocumentReader -> native Hermes registry -> M06.
tool_name = None
registry_scope = None
owned_entry = None
nominal_receipt = None
with controller() as (tool_name, running):
    registry_scope = registry_module.current_session_tool_scope()
    assert registry_scope and Path(registry_scope).is_absolute()
    assert stat.S_IMODE(os.stat(registry_scope).st_mode) == 0o700
    owned_entry = registry.snapshot_registration(tool_name, scope=registry_scope)
    assert owned_entry is not None
    nominal = json.loads(registry.dispatch(tool_name, search_args()))
    assert nominal.get("controller_coverage") == "COMPLETE_VERIFIED"
    assert nominal.get("model_coverage") == "EXCERPTS_ONLY"
    assert len(nominal.get("searches", [])) == 2
    nominal_receipt = verify_result(nominal)
    assert nominal_receipt["claim_status"] == "UNKNOWN"
    assert nominal_receipt["authority_granted"] is False
    assert nominal_receipt["quote_visible_in_verified_excerpt"] is True

    # Schema/argument refusals happen before fake gh is launched.
    calls_before = calls_file.read_text().splitlines()
    unknown = json.loads(registry.dispatch(tool_name, {**search_args(), "extra": 1}))
    assert "NOT invoked" in unknown.get("error", "") and "extra" in unknown.get("error", "")
    assert calls_file.read_text().splitlines() == calls_before
    duplicate = json.loads(registry.dispatch(tool_name, {
        "path": path, "commit": commit, "find_many": ["alpha", "alpha"]
    }))
    assert duplicate == {"error": "DOCUMENT_READ_REFUSED"}
    assert calls_file.read_text().splitlines() == calls_before

    calls_before_stop = calls_file.read_text().splitlines()
    store.stop("r07livegh")
    assert is_running() is False
    store.stop("r07livegh", value=False)
    assert is_running() is False
    assert running() is False
    stopped = json.loads(registry.dispatch(tool_name, search_args()))
    assert stopped == {"error": "DOCUMENT_READ_REFUSED"}
    assert calls_file.read_text().splitlines() == calls_before_stop
    stop_status = "PASS_SUPERVISOR_CALLBACK_STICKY_STOP_NO_EXTRA_POPEN"

assert registry.snapshot_registration(tool_name, scope=registry_scope) is None
assert not Path(registry_scope).exists()
after_close = calls_file.read_text().splitlines()
escaped = json.loads(owned_entry.handler(search_args()))
assert escaped == {"error": "DOCUMENT_READ_REFUSED"}
assert calls_file.read_text().splitlines() == after_close

# 2. Negative filesystem guards must refuse before launching the synthetic gh executable.
unsafe_parent = scratch / "unsafe-parent"
unsafe_parent.mkdir(mode=0o700, exist_ok=True)
os.chmod(unsafe_parent, 0o777)
unsafe_home = unsafe_parent / "home"
unsafe_home.mkdir(mode=0o700, exist_ok=True)
(unsafe_home / "gh").mkdir(mode=0o700, exist_ok=True)
calls_before_guards = calls_file.read_text().splitlines()
unsafe_error = None
try:
    github_document.GhReadOnlyGet(
        repo, str(fake_gh.resolve()), str(unsafe_home.resolve()), "synthetic-only",
        max_calls=2, wall_seconds=1.0, is_running=lambda: True
    )
except core.Refusal as exc:
    unsafe_error = str(exc)
assert unsafe_error == "GH_PRIVATE_HOME_REQUIRED"
assert calls_file.read_text().splitlines() == calls_before_guards

nonempty_home = scratch / "nonempty-home"
nonempty_home.mkdir(mode=0o700, exist_ok=True)
nonempty_cfg = nonempty_home / "gh"
nonempty_cfg.mkdir(mode=0o700, exist_ok=True)
(nonempty_cfg / "hosts.yml").write_text("github.com: {}\n", encoding="utf-8")
nonempty_error = None
try:
    github_document.GhReadOnlyGet(
        repo, str(fake_gh.resolve()), str(nonempty_home.resolve()), "synthetic-only",
        max_calls=2, wall_seconds=1.0, is_running=lambda: True
    )
except core.Refusal as exc:
    nonempty_error = str(exc)
assert nonempty_error == "GH_CONFIG_NOT_EMPTY"
assert calls_file.read_text().splitlines() == calls_before_guards

store.close()
fake_calls = calls_file.read_text().splitlines()
assert len(fake_calls) == 5, fake_calls
result = {
    "status": "PASS_M03_SUPERVISOR_M04_GH_READONLY_GET_HERMES_M06",
    "runtime": {"python": sys.version.split()[0], "platform": sys.platform},
    "source_git_blobs": {k: v["git_blob"] for k, v in source_pins.items()},
    "source_sha256": {k: v["sha256"] for k, v in source_pins.items()},
    "source_bytes": {k: v["bytes"] for k, v in source_pins.items()},
    "tests": {
        "M03_Supervisor_claim_document_scope": "PASS",
        "M03_project_scoped_claim_excludes_higher_priority_other_project": "PASS",
        "M03_callback_consumed_by_M04_controller": "PASS",
        "M03_project_STOP_revocation_sticky_no_extra_Popen": stop_status,
        "M04_GhReadOnlyGet_candidate_real_class": "PASS",
        "synthetic_gh_executable_Popen_no_network": "PASS",
        "private_HOME_and_GH_CONFIG_DIR_mode_0700": "PASS",
        "actual_GitHubDocumentReader_to_M06_receipt": "PASS",
        "unknown_arguments_refused_before_Popen": "PASS",
        "duplicate_find_many_refused_before_Popen": "PASS",
        "unsafe_world_writable_parent_refused_before_Popen": unsafe_error,
        "nonempty_GH_CONFIG_DIR_refused_before_Popen": nonempty_error,
        "escaped_handler_refused_after_close": "PASS",
    },
    "nominal_receipt": nominal_receipt,
    "synthetic_gh_process_invocations": len(fake_calls),
    "synthetic_endpoints": fake_calls,
    "transport": "GhReadOnlyGet candidate executed a scratch-only fake gh script; fake script served local JSON; no real gh, network, or credential",
    "M03": "exact candidate Supervisor.claim_document_scope call site; Store.claim and scope_for_lease are reached through Supervisor; two local synthetic GitMemory repositories; no Supervisor.cycle/model execution",
    "M04": "exact controller-owned scope candidate plus exact GH_CONFIG_DIR parent-chain guard candidate",
    "M06": "exact unmerged CAS binder candidate plus main verifier modules",
    "Hermes": "exact pinned tools.registry.py and tools.arg_validation.py; no full package import",
    "supervisor_lease_project": lease["project"],
    "supervisor_catalogue_projects": [memory_target.project, memory_other.project],
    "claim_status": "UNKNOWN",
    "authority_granted": False,
    "not_tested": [
        "Supervisor.cycle/model proposal/approval and full task lifecycle",
        "trusted request origin or objective_version binding; DocumentGrant provenance was a synthetic fixture",
        "real gh binary, real GitHub network, token or credentials",
        "full JARVIS/Hermes package import or maintained package suites",
        "real project, Oracle, Quant, model, runtime, iPhone, endurance, activation or promotion",
    ],
}
print(json.dumps(result, ensure_ascii=False, indent=2))