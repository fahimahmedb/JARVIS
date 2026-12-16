from __future__ import annotations

import hashlib
import json
import sys
import textwrap
import time
import types
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

M03_LEASE_SCOPE = '''@dataclass(frozen=True)
class LeaseScope:
    """Typed, in-process project scope backed by one exact active lease."""

    _store: Any
    task_id: str
    project: str
    _owner: str
    _generation: int

    def is_running(self) -> bool:
        try:
            row = self._store._active(
                {"id": self.task_id, "owner": self._owner, "generation": self._generation},
                time.time(),
            )
        except Refusal:
            return False
        return row["project"] == self.project
'''

M03_SUPERVISOR_METHOD = '''    def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0,
                             available=("local",)):
        """Claim only within a trusted grant's project and return M04's guard.

        Trusted in-process controller path only. The caller retains the exact
        lease for renew/finish and passes only the callback to M04. Never expose
        the grant, lease, or callback as model/tool arguments.
        """
        if type(grant) is not DocumentGrant:
            raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
        if not any(isinstance(memory, GitMemory) and memory.project == grant.project
                   for memory in self.memories):
            raise Refusal("DOCUMENT_PROJECT_NOT_ADMITTED")
        lease = self.store.claim(owner, seconds=seconds, available=available,
                                 allowed_projects=(grant.project,))
        if lease is None:
            return None
        scope = self.store.scope_for_lease(lease, expected_project=grant.project)
        return lease, scope.is_running
'''

M04_ADAPTER = '''@contextmanager
def guarded_native_document_controller_from_claim(
        supervisor, native, *, repo, grant, claim, gh, home, token,
        max_calls, wall_seconds, timeout=12.0):
    """Consume only a real M03 LeaseScope claim bound to this DocumentGrant.

    The trusted caller obtains claim = supervisor.claim_document_scope(grant)
    and retains the lease for its existing renew/finish lifecycle. This adapter
    verifies the exact LeaseScope type, Store, project, task, owner and generation
    before opening the native M04 reader. The lease is never a model/tool argument.
    """
    if type(grant) is not DocumentGrant:
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    if claim is None:
        raise Refusal("DOCUMENT_SCOPE_NOT_CLAIMED")
    if type(claim) is not tuple or len(claim) != 2:
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")
    lease, is_running = claim
    scope = getattr(is_running, "__self__", None)
    store = getattr(supervisor, "store", None)
    if (type(lease) is not dict or store is None or scope is None
            or not callable(is_running)):
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")
    try:
        from .core import LeaseScope
    except ImportError:
        raise Refusal("DOCUMENT_SCOPE_TYPE_UNAVAILABLE") from None
    if (type(scope) is not LeaseScope
            or getattr(scope, "_store", None) is not store
            or getattr(scope, "project", None) != grant.project
            or getattr(scope, "task_id", None) != lease.get("id")
            or getattr(scope, "_owner", None) != lease.get("owner")
            or getattr(scope, "_generation", None) != lease.get("generation")
            or lease.get("project") != grant.project
            or not isinstance(lease.get("id"), str)
            or not isinstance(lease.get("owner"), str)
            or type(lease.get("generation")) is not int
            or getattr(is_running, "__func__", None) is not LeaseScope.is_running):
        raise Refusal("DOCUMENT_CONTROLLER_SCOPE_INVALID")
    with guarded_native_document_controller(
            native, repo=repo, grant=grant, gh=gh, home=home, token=token,
            max_calls=max_calls, wall_seconds=wall_seconds,
            is_running=is_running, timeout=timeout) as (tool_name, running):
        yield tool_name, running
'''

class Refusal(RuntimeError):
    pass

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple[tuple[str, str], ...]

class GitMemory:
    def __init__(self, project: str):
        self.project = project

# Execute the exact M03 LeaseScope source slice in jarvis.core.
pkg = types.ModuleType("jarvis")
pkg.__path__ = []
sys.modules["jarvis"] = pkg
core = types.ModuleType("jarvis.core")
sys.modules["jarvis.core"] = core
core.Refusal = Refusal
core.Any = Any
core.time = time
core.dataclass = dataclass
exec(compile(M03_LEASE_SCOPE, "jarvis/core.py:LeaseScope", "exec"), core.__dict__)

# Install only the imports required by the exact M04 adapter function.
memory = types.ModuleType("jarvis.memory")
memory.DocumentGrant = DocumentGrant
sys.modules["jarvis.memory"] = memory

m04 = types.ModuleType("jarvis.m04_controller")
m04.__package__ = "jarvis"
m04.Refusal = Refusal
m04.DocumentGrant = DocumentGrant
m04.contextmanager = contextmanager
binder_calls = []

@contextmanager
def fake_native_controller(native, **kwargs):
    binder_calls.append(kwargs)
    assert kwargs["is_running"]() is True
    yield "jarvis_read_document", kwargs["is_running"]

m04.guarded_native_document_controller = fake_native_controller
exec(compile(M04_ADAPTER, "jarvis/m04_controller.py:guarded_native_document_controller_from_claim", "exec"), m04.__dict__)

# Execute the exact M03 Supervisor method slice with a minimal Store fixture.
class StoreFixture:
    def __init__(self):
        self.counter = 0
        self.leases = {}
    def claim(self, owner, *, seconds, available, allowed_projects):
        assert len(allowed_projects) == 1
        self.counter += 1
        project = allowed_projects[0]
        lease = {"id": f"{project}-task-{self.counter}", "project": project,
                 "owner": owner, "generation": 1}
        self.leases[lease["id"]] = lease
        return lease
    def scope_for_lease(self, lease, *, expected_project):
        assert self.leases[lease["id"]] == lease
        assert expected_project == lease["project"]
        return core.LeaseScope(self, lease["id"], lease["project"], lease["owner"], lease["generation"])
    def _active(self, identity, now):
        lease = self.leases.get(identity["id"])
        if lease is None or any(lease.get(k) != identity.get(k) for k in ("id", "owner", "generation")):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return {"project": lease["project"]}

class Supervisor:
    def __init__(self, store, memories):
        self.store, self.memories = store, tuple(memories)

supervisor_globals = {"DocumentGrant": DocumentGrant, "GitMemory": GitMemory, "Refusal": Refusal}
exec(compile("class _ClaimMethod:\n" + textwrap.indent(textwrap.dedent(M03_SUPERVISOR_METHOD), "    "),
             "m03/supervisor.py:claim_document_scope", "exec"), supervisor_globals)
ClaimMethod = supervisor_globals["_ClaimMethod"]
Supervisor.claim_document_scope = ClaimMethod.claim_document_scope

store = StoreFixture()
supervisor = Supervisor(store, [GitMemory("P1"), GitMemory("P2")])
grant_p1 = DocumentGrant("P1", "a" * 40, (("doc.md", "b" * 40),))
grant_p2 = DocumentGrant("P2", "c" * 40, (("doc.md", "d" * 40),))
claim_p1 = supervisor.claim_document_scope(grant_p1)
claim_p2 = supervisor.claim_document_scope(grant_p2)
claim_p1_second = supervisor.claim_document_scope(grant_p1)

base_options = dict(supervisor=supervisor, native=object(), repo="fixture/project",
                    gh=object(), home=object(), token="synthetic-only",
                    max_calls=1, wall_seconds=1.0)

# Positive control: exact lease/callback/grant identity reaches the binder stub.
with m04.guarded_native_document_controller_from_claim(
    **base_options, grant=grant_p1, claim=claim_p1
) as (tool_name, running):
    assert tool_name == "jarvis_read_document"
    assert running() is True
assert len(binder_calls) == 1

# New inverse counterexample: P1 lease + P2 callback + P1 grant must refuse pre-binder.
try:
    with m04.guarded_native_document_controller_from_claim(
        **base_options, grant=grant_p1, claim=(claim_p1[0], claim_p2[1])
    ):
        raise AssertionError("cross-project callback/lease mismatch unexpectedly entered binder")
except Refusal as exc:
    inverse_project_mismatch = str(exc)
assert inverse_project_mismatch == "DOCUMENT_CONTROLLER_SCOPE_INVALID"
assert len(binder_calls) == 1

# Same-project but different task callback must also refuse: project equality alone is insufficient.
try:
    with m04.guarded_native_document_controller_from_claim(
        **base_options, grant=grant_p1, claim=(claim_p1[0], claim_p1_second[1])
    ):
        raise AssertionError("same-project wrong-lease callback unexpectedly entered binder")
except Refusal as exc:
    same_project_task_mismatch = str(exc)
assert same_project_task_mismatch == "DOCUMENT_CONTROLLER_SCOPE_INVALID"
assert len(binder_calls) == 1

# Verify the exact source-slice identities recorded by GitHub.
def sha256(text):
    return hashlib.sha256(text.encode()).hexdigest()
assert sha256(textwrap.dedent(M03_SUPERVISOR_METHOD)) == "48fd20ef7a26483136874f9dd3ecacfdcc96404d111f62ff972dd22bb37dbafe"
lease_scope_sha256 = sha256(M03_LEASE_SCOPE)
assert lease_scope_sha256 == "73a54e03f1ee392be718dfcf86bc8e571e70fd0151f350d57691da99bffd72b8"
adapter_slice_sha256 = sha256(M04_ADAPTER)
assert adapter_slice_sha256 == "a2f94de208cd17f5a1735e4c59c46d56f9886ece6f853b453694de2a636a6ffd"
print("PASS exact same-claim P1 reaches binder stub")
print("PASS P1 lease + P2 callback + P1 grant refused before binder")
print("PASS P1 lease + second P1 task callback + P1 grant refused before binder")

print(json.dumps({
    "status": "PASS_SCOPE_M04_STRICT_ADAPTER_REJECTS_INVERSE_CALLBACK_MISBINDING",
    "runtime": {"python": sys.version.split()[0], "platform": sys.platform},
    "source_pins": {
        "m03_supervisor_method_sha256": sha256(textwrap.dedent(M03_SUPERVISOR_METHOD)),
        "m03_lease_scope_slice_sha256": lease_scope_sha256,
        "m04_adapter_function_slice_sha256": adapter_slice_sha256,
        "m03_supervisor_blob": "1abc6f00e0433c47b7ce999c20a2a374989b14cb",
        "m03_core_blob": "8d94f837c7c40f39e9478fda6715012883c5c6fe",
        "m04_controller_blob": "066ddd668232ce908fad63fd4a716c544bed9034"
    },
    "cases": {
        "exact_p1_lease_callback_grant": "PASS_BINDER_STUB_ENTERED",
        "p1_lease_p2_callback_p1_grant": inverse_project_mismatch,
        "p1_lease_second_p1_task_callback_p1_grant": same_project_task_mismatch
    },
    "binder_entries": len(binder_calls),
    "limitations": [
        "Exact M03 LeaseScope and Supervisor method source slices and exact M04 adapter function executed.",
        "Store, DocumentGrant, GitMemory and native binder are fixtures/stubs; no SQLite or Hermes registry.",
        "M04 branch core.py is main's pre-LeaseScope source; the exact M03 LeaseScope type was loaded as a source-derived import seam.",
        "No maintained package test, scheduler callsite, network, credentials, real project, Oracle, Quant or runtime."
    ]
}, ensure_ascii=False, indent=2))
