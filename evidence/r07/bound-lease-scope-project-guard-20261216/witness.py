"""R07 contract prototype: bind M04 callback to the exact M03 LeaseScope project.

M03 LeaseScope and Supervisor method are source-derived from pinned blobs.
Store, DocumentGrant and GitMemory are typed fixtures. proposed_m04_guard is a
minimal proposed check, not current product code. No network or credentials.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, FrozenInstanceError
from typing import Any

CHECKS: list[str] = []
TRANSPORTS = 0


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


class Store:
    pass


# M03 core.py blob 8d94f837c7c40f39e9478fda6715012883c5c6fe, lines 50-68.
@dataclass(frozen=True)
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


class StoreFixture(Store):
    def __init__(self, project: str):
        self.project = project
        self.active = True
        self.claimed = None

    def claim(self, owner, seconds=30.0, available=("local",), *, now=None, allowed_projects=None):
        if allowed_projects != (self.project,):
            raise Refusal("PROJECT_SCOPE_MISMATCH")
        self.claimed = {"id": "a" * 64, "project": self.project,
                        "owner": owner, "generation": 1}
        return self.claimed

    def scope_for_lease(self, lease, expected_project: str) -> LeaseScope:
        if lease is not self.claimed or expected_project != self.project:
            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
        return LeaseScope(self, lease["id"], lease["project"],
                          lease["owner"], lease["generation"])

    def _active(self, identity, now):
        if not self.active or identity != {
            "id": self.claimed["id"], "owner": self.claimed["owner"],
            "generation": self.claimed["generation"]
        }:
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return {"project": self.project}


# M03 supervisor.py blob 1abc6f00e0433c47b7ce999c20a2a374989b14cb, lines 48-74.
class Supervisor:
    def __init__(self, store: Store, memories: list[GitMemory], backend=None):
        if not 1 <= len(memories) <= 10 or len({m.project for m in memories}) != len(memories):
            raise Refusal("INVALID_PROJECT_CATALOG")
        self.store = store
        self.memories = tuple(memories)
        self.backend = backend

    def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0,
                             available=("local",)):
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


# Proposed M04 guard only; not present in the current M04 candidate source.
def proposed_m04_guard(grant, is_running):
    if type(grant) is not DocumentGrant or not callable(is_running):
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    scope = getattr(is_running, "__self__", None)
    if type(scope) is not LeaseScope or scope.project != grant.project:
        raise Refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE")
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    return scope


def construct_transport(grant, callback):
    global TRANSPORTS
    proposed_m04_guard(grant, callback)
    TRANSPORTS += 1
    return object()


def check(name, condition):
    if not condition:
        raise AssertionError(name)
    CHECKS.append(name)
    print("PASS", name)


def expect_refusal(code, fn):
    try:
        fn()
    except Refusal as exc:
        return str(exc) == code
    return False


def grant(project: str, commit: str = "c" * 40) -> DocumentGrant:
    return DocumentGrant(project, commit, (("README.md", "d" * 40),))


if __name__ == "__main__":
    store = StoreFixture("p1")
    supervisor = Supervisor(store, [GitMemory("p1"), GitMemory("p2")])
    g1 = grant("p1")
    lease, callback = supervisor.claim_document_scope(g1, owner="r07-contract")
    bound = getattr(callback, "__self__", None)
    check("M03 Supervisor returns a bound LeaseScope method", type(bound) is LeaseScope)
    check("bound LeaseScope project equals the grant project", bound.project == g1.project)
    check("same-grant path passes and creates transport once", construct_transport(g1, callback) is not None and TRANSPORTS == 1)

    # Counterexample from R07 #7758184067: p1 callback paired with p2 grant.
    before = TRANSPORTS
    check("p1 callback plus p2 grant is refused before transport",
          expect_refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE",
                         lambda: construct_transport(grant("p2"), callback))
          and TRANSPORTS == before)

    # The M04 project-binding candidate's independent project tuple does not bind this callback.
    m03_status_scope = ("fixture-root", "p2")
    check("separate m03_scope tuple alone would pass its project comparison while callback is p1",
          m03_status_scope[1] == grant("p2").project and bound.project == "p1")

    # A caller-owned lambda or unrelated callable is not an M03 LeaseScope method.
    before = TRANSPORTS
    check("caller-owned lambda is refused before transport",
          expect_refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE",
                         lambda: construct_transport(g1, lambda: True))
          and TRANSPORTS == before)

    class ScopeLike:
        project = "p1"
    class CallableWithSelf:
        __self__ = ScopeLike()
        def __call__(self): return True
    check("lookalike callable is refused by exact LeaseScope type check",
          expect_refusal("DOCUMENT_CONTROLLER_PROJECT_SCOPE",
                         lambda: construct_transport(g1, CallableWithSelf())))

    store.active = False
    before = TRANSPORTS
    check("stopped M03 lease is refused before transport",
          expect_refusal("DOCUMENT_REVOKED", lambda: construct_transport(g1, callback))
          and TRANSPORTS == before)

    # Challenge: LeaseScope is publicly constructible, so this check is not provenance/authentication.
    class AlwaysActiveStore:
        def _active(self, identity, now):
            return {"project": "p2"}
    forged_scope = LeaseScope(AlwaysActiveStore(), "f" * 64, "p2", "fixture", 1)
    check("forged in-process LeaseScope can pass: proposed guard is not an authenticity proof",
          proposed_m04_guard(grant("p2"), forged_scope.is_running) is forged_scope)

    # Project-only binding is intentional: it does not attest commit/source freshness.
    same_project_other_snapshot = grant("p1", commit="e" * 40)
    store.active = True
    check("same-project different snapshot still passes (explicit limit)",
          construct_transport(same_project_other_snapshot, callback) is not None)

    try:
        bound.project = "p2"
    except FrozenInstanceError:
        frozen = True
    else:
        frozen = False
    check("LeaseScope project is frozen against accidental mutation", frozen)

    print(f"RESULT {len(CHECKS)}/{len(CHECKS)} PASS")
    print("LIMIT proposed M04 check only; Store/Grant/GitMemory are fixtures; no package or transport execution")
