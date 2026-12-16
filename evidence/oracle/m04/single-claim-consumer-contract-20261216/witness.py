#!/usr/bin/env python3
"""Source-slice contract witness for the M04 single-claim consumer boundary."""
import hashlib
import json
import sys
import time
import types
from dataclasses import dataclass
from contextlib import contextmanager

class Refusal(RuntimeError):
    pass

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple

M03_LEASE_SCOPE = "@dataclass(frozen=True)\nclass LeaseScope:\n    \"\"\"Typed, in-process project scope backed by one exact active lease.\"\"\"\n\n    _store: Any\n    task_id: str\n    project: str\n    _owner: str\n    _generation: int\n\n    def is_running(self) -> bool:\n        try:\n            row = self._store._active(\n                {\"id\": self.task_id, \"owner\": self._owner, \"generation\": self._generation},\n                time.time(),\n            )\n        except Refusal:\n            return False\n        return row[\"project\"] == self.project\n"

M04_ADAPTER = "@contextmanager\ndef guarded_native_document_controller_from_claim(\n        supervisor, native, *, repo, grant, claim, gh, home, token,\n        max_calls, wall_seconds, timeout=12.0):\n    \"\"\"Consume an already-claimed M03 LeaseScope pair bound to this grant.\n\n    `claim` is the exact `(lease, scope.is_running)` pair derived from the\n    existing M03 execution lease, e.g. via\n    `Store.scope_for_lease(lease, expected_project=grant.project)`.\n    Do not acquire a second lease here: this adapter never calls `Store.claim`,\n    `renew` or `finish`; the trusted caller retains the same lease for its\n    existing lifecycle. The lease is never a model/tool argument.\n    \"\"\"\n    if type(grant) is not DocumentGrant:\n        raise Refusal(\"DOCUMENT_CONTROLLER_CONFIG_INVALID\")\n    if claim is None:\n        raise Refusal(\"DOCUMENT_SCOPE_NOT_CLAIMED\")\n    if type(claim) is not tuple or len(claim) != 2:\n        raise Refusal(\"DOCUMENT_CONTROLLER_SCOPE_INVALID\")\n    lease, is_running = claim\n    scope = getattr(is_running, \"__self__\", None)\n    store = getattr(supervisor, \"store\", None)\n    if (type(lease) is not dict or store is None or scope is None\n            or not callable(is_running)):\n        raise Refusal(\"DOCUMENT_CONTROLLER_SCOPE_INVALID\")\n    try:\n        from .core import LeaseScope\n    except ImportError:\n        raise Refusal(\"DOCUMENT_SCOPE_TYPE_UNAVAILABLE\") from None\n    if (type(scope) is not LeaseScope\n            or getattr(scope, \"_store\", None) is not store\n            or getattr(scope, \"project\", None) != grant.project\n            or getattr(scope, \"task_id\", None) != lease.get(\"id\")\n            or getattr(scope, \"_owner\", None) != lease.get(\"owner\")\n            or getattr(scope, \"_generation\", None) != lease.get(\"generation\")\n            or lease.get(\"project\") != grant.project\n            or not isinstance(lease.get(\"id\"), str)\n            or not isinstance(lease.get(\"owner\"), str)\n            or type(lease.get(\"generation\")) is not int\n            or getattr(is_running, \"__func__\", None) is not LeaseScope.is_running):\n        raise Refusal(\"DOCUMENT_CONTROLLER_SCOPE_INVALID\")\n    with guarded_native_document_controller(\n            native, repo=repo, grant=grant, gh=gh, home=home, token=token,\n            max_calls=max_calls, wall_seconds=wall_seconds,\n            is_running=is_running, timeout=timeout) as (tool_name, running):\n        yield tool_name, running\n"

pkg = types.ModuleType("jarvis")
pkg.__path__ = []
sys.modules["jarvis"] = pkg

core = types.ModuleType("jarvis.core")
core.Refusal, core.Any, core.time, core.dataclass = Refusal, object, time, dataclass
sys.modules["jarvis.core"] = core
exec(compile(M03_LEASE_SCOPE, "jarvis/core.py:LeaseScope", "exec"), core.__dict__)

memory = types.ModuleType("jarvis.memory")
memory.DocumentGrant = DocumentGrant
sys.modules["jarvis.memory"] = memory

m04 = types.ModuleType("jarvis.m04_controller")
m04.__package__ = "jarvis"
m04.Refusal, m04.DocumentGrant, m04.contextmanager = Refusal, DocumentGrant, contextmanager
binder_calls = []

@contextmanager
def fake_native_controller(native, **kwargs):
    binder_calls.append(kwargs)
    assert kwargs["is_running"]() is True
    yield "jarvis_read_document", kwargs["is_running"]

m04.guarded_native_document_controller = fake_native_controller
sys.modules["jarvis.m04_controller"] = m04
exec(compile(M04_ADAPTER, "jarvis/m04_controller.py:guarded_native_document_controller_from_claim", "exec"), m04.__dict__)

class StoreFixture:
    def __init__(self):
        self.claim_calls = 0
        self.renew_calls = 0
        self.finish_calls = 0
        self.leases = {}

    def claim(self, owner, *, allowed_projects):
        self.claim_calls += 1
        project = allowed_projects[0]
        lease = {
            "id": f"{self.claim_calls:064x}",
            "project": project,
            "owner": owner,
            "generation": 1,
        }
        self.leases[lease["id"]] = lease
        return lease

    def scope_for_lease(self, lease, *, expected_project):
        assert self.leases[lease["id"]] is lease
        assert expected_project == lease["project"]
        return core.LeaseScope(
            self, lease["id"], lease["project"], lease["owner"], lease["generation"]
        )

    def renew(self, lease):
        self.renew_calls += 1
        return lease

    def finish(self, lease):
        self.finish_calls += 1

    def _active(self, identity, now):
        lease = self.leases.get(identity["id"])
        if lease is None or any(
            lease.get(k) != identity.get(k) for k in ("id", "owner", "generation")
        ):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return {"project": lease["project"]}

def adapter_call(supervisor, grant, claim):
    return m04.guarded_native_document_controller_from_claim(
        supervisor, object(), repo="fixture/repo", grant=grant, claim=claim,
        gh=object(), home=object(), token="synthetic-only",
        max_calls=1, wall_seconds=1.0,
    )

store = StoreFixture()
supervisor = types.SimpleNamespace(store=store)
grant = DocumentGrant("P1", "a" * 40, (("docs/fixture.md", "b" * 40),))

lease = store.claim("supervisor-worker", allowed_projects=("P1",))
scope = store.scope_for_lease(lease, expected_project=grant.project)
claim = (lease, scope.is_running)
with adapter_call(supervisor, grant, claim) as (tool_name, running):
    assert tool_name == "jarvis_read_document"
    assert running() is True
assert (store.claim_calls, store.renew_calls, store.finish_calls) == (1, 0, 0)
assert len(binder_calls) == 1

grant_other = DocumentGrant("P2", "c" * 40, (("docs/fixture.md", "d" * 40),))
try:
    with adapter_call(supervisor, grant_other, claim):
        raise AssertionError("wrong project unexpectedly bound")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID"
else:
    raise AssertionError("wrong project was not refused")
assert len(binder_calls) == 1

other_supervisor = types.SimpleNamespace(store=StoreFixture())
try:
    with adapter_call(other_supervisor, grant, claim):
        raise AssertionError("foreign Store unexpectedly bound")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID"
else:
    raise AssertionError("foreign Store was not refused")
assert len(binder_calls) == 1

try:
    with adapter_call(supervisor, grant, (lease, lambda: True)):
        raise AssertionError("caller-owned lambda unexpectedly bound")
except Refusal as exc:
    assert str(exc) == "DOCUMENT_CONTROLLER_SCOPE_INVALID"
else:
    raise AssertionError("caller-owned lambda was not refused")
assert len(binder_calls) == 1

result = {
    "status": "PASS_SCOPE_M04_SINGLE_CLAIM_CONSUMER_CONTRACT_4_OF_4",
    "python": sys.version.split()[0],
    "source_sha256": {
        "m03_LeaseScope": hashlib.sha256(M03_LEASE_SCOPE.encode()).hexdigest(),
        "m04_adapter_updated_docstring": hashlib.sha256(M04_ADAPTER.encode()).hexdigest(),
    },
    "cases": [
        "preexisting lease tuple accepted; no second claim/renew/finish",
        "different project grant refused before binder",
        "different Store refused before binder",
        "caller-owned lambda refused before binder",
    ],
    "store_calls_after_positive_case": {
        "claim": store.claim_calls,
        "renew": store.renew_calls,
        "finish": store.finish_calls,
    },
    "binder_calls_total": len(binder_calls),
    "limitations": [
        "Exact source-slice execution only; no full package checkout.",
        "Store fixture models an already-created Store.run_once lease; no real SQLite Store or Supervisor.cycle callsite.",
        "Native binder is a stub; no Hermes registry, package suite, runtime, network, credentials or project.",
    ],
}
print(json.dumps(result, ensure_ascii=False, indent=2))
