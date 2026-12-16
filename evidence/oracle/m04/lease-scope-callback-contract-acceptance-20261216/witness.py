from dataclasses import dataclass
from threading import Event
import time

class Refusal(Exception):
    pass

class StoreFixture:
    def __init__(self):
        self.active = True
        self.project = "JARVIS"
        self.owner = "worker"
        self.generation = 7

    def _active(self, lease, now):
        if (not self.active or lease["owner"] != self.owner
                or lease["generation"] != self.generation):
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return {"project": self.project}

@dataclass(frozen=True)
class LeaseScope:
    _store: object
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

def m04_running_guard(is_running):
    if not callable(is_running):
        raise Refusal("DOCUMENT_CONTROLLER_CONFIG_INVALID")
    revoked = Event()
    def running():
        if revoked.is_set():
            return False
        try:
            allowed = is_running() is True
        except Exception:
            allowed = False
        if not allowed:
            revoked.set()
        return not revoked.is_set()
    return running

# 1. M03's bound LeaseScope.is_running satisfies M04's callable contract.
store = StoreFixture()
scope = LeaseScope(store, "task-1", "JARVIS", "worker", 7)
running = m04_running_guard(scope.is_running)
assert callable(scope.is_running) and running() is True

# 2. A lease revocation is sticky in M04 even if the fixture is later resumed.
store.active = False
assert running() is False
store.active = True
assert running() is False

# 3. DB project drift is returned as False by LeaseScope and latched by M04.
store2 = StoreFixture()
scope2 = LeaseScope(store2, "task-2", "JARVIS", "worker", 7)
running2 = m04_running_guard(scope2.is_running)
store2.project = "OTHER"
assert running2() is False
store2.project = "JARVIS"
assert running2() is False

# 4. Exceptions and non-bool truthy values fail closed at the M04 boundary.
for callback in (lambda: (_ for _ in ()).throw(RuntimeError("synthetic")), lambda: 1):
    guard = m04_running_guard(callback)
    assert guard() is False
    assert guard() is False

print("PASS_M03_LEASE_SCOPE_CALLBACK_ACCEPTED_BY_M04")
print("PASS_LEASE_REVOCATION_STAYS_STICKY_AFTER_RESUME")
print("PASS_DATABASE_PROJECT_DRIFT_FAILS_CLOSED")
print("PASS_EXCEPTION_AND_NON_BOOL_FAIL_CLOSED")
print("PASS_5_ASSERTIONS")
