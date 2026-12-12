"""Scoped deterministic worker; grant is not an authenticated principal."""
from dataclasses import dataclass
from .core import Store, Refusal, SAFE_NAME, CAPS, observe

@dataclass(frozen=True)
class WorkerGrant:
    worker_id:str
    role:str
    projects:frozenset[str]
    capabilities:frozenset[str]
    def __post_init__(self):
        if (not isinstance(self.worker_id,str) or not SAFE_NAME.fullmatch(self.worker_id)
                or self.role not in ("builder","assistant")
                or not isinstance(self.projects,frozenset) or not 1<=len(self.projects)<=10
                or not all(isinstance(p,str) and SAFE_NAME.fullmatch(p) and p.startswith("synthetic-") for p in self.projects)
                or not isinstance(self.capabilities,frozenset) or not self.capabilities or not self.capabilities<=CAPS):
            raise Refusal("INVALID_WORKER_GRANT")

class Worker:
    def __init__(self,store:Store,grant:WorkerGrant):
        self.store=store; self.grant=grant
    def run_once(self):
        lease=self.store.claim(self.grant.worker_id,available=tuple(sorted(self.grant.capabilities)),
                               allowed_projects=self.grant.projects)
        if lease is None:
            return {"status":"STOP" if self.store.status()["global_stop"] else "IDLE_NO_SCOPED_WORK"}
        if lease["project"] not in self.grant.projects or lease["capability"] not in self.grant.capabilities:
            raise Refusal("WORKER_SCOPE_INVARIANT")
        try:proposal=observe(self.store.fixtures,lease["op"],lease["input"])
        except (Refusal,OSError):proposal=None
        return self.store.finish(lease,proposal)
