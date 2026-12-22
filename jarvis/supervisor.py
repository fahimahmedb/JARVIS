"""One bounded synthetic planning/execution cycle; model is advisory only."""
from __future__ import annotations
import os
import tempfile
from pathlib import Path
from .core import Store, Refusal, digest, canonical, read_fixture
from .memory import DocumentGrant, GitMemory, HEX64, verify_document_pages
from .model import DeterministicBackend, validate_proposal

def cache_name(spec):
    return digest(canonical([spec["name"],spec["source_sha"]]).encode())+".fixture"

def task_id(project,spec):
    return digest(canonical([project,spec["op"],cache_name(spec),spec["source_sha"]]).encode())

def origin_for(snap,source):
    return {"kind":"git-synthetic","commit":snap.commit,"manifest_blob":snap.manifest_blob,
            "source_blob":source.blob,"source_name":source.spec["name"],"source_sha":source.spec["source_sha"]}

def stage(cache, source):
    name=cache_name(source.spec)
    root=Path(cache)
    if root.is_symlink() or not root.is_dir():
        raise Refusal("CACHE_NOT_ADMITTED")
    rootfd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        # Publish only a completely written, fsynced file, without replacing an existing entry.
        # A crash before link can leave an inert dot-prefixed temporary file, not a bad final cache.
        if not (root/name).exists():
            fd,tmp=tempfile.mkstemp(prefix=".stage-",dir=root)
            try:
                with os.fdopen(fd,"wb") as stream:
                    stream.write(source.data)
                    stream.flush()
                    os.fsync(stream.fileno())
                try:
                    os.link(tmp,root/name,follow_symlinks=False)
                except FileExistsError:
                    pass
            finally:
                os.unlink(tmp)
        if digest(read_fixture(root,name))!=source.spec["source_sha"]:
            raise Refusal("CACHE_HASH_MISMATCH")
        return name
    finally:
        os.close(rootfd)

class Supervisor:
    def __init__(self,store:Store,memories:list[GitMemory],backend=None):
        if not 1<=len(memories)<=10 or len({m.project for m in memories})!=len(memories):
            raise Refusal("INVALID_PROJECT_CATALOG")
        self.store=store
        self.memories=tuple(memories)
        self.backend=backend if backend is not None else DeterministicBackend()

    def claim_document_scope(self, grant, *, owner="supervisor-worker", seconds=30.0,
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

    def document_scope_for_lease(self, lease):
        """Derive a single-source synthetic grant from an already active lease.

        Trusted in-process DEV path only; not a new admission or authorization.
        The caller retains the original lease lifecycle and M04 callback contract.
        """
        if type(lease) is not dict:
            raise Refusal("INVALID_LEASE_SCOPE")
        scope = self.store.scope_for_lease(lease, expected_project=lease.get("project"))
        memory = next((m for m in self.memories
                       if isinstance(m, GitMemory) and m.project == scope.project), None)
        if memory is None:
            raise Refusal("DOCUMENT_PROJECT_NOT_ADMITTED")
        origin = self.store.provenance(scope.task_id)
        if origin is None:
            raise Refusal("DOCUMENT_LEASE_ORIGIN_UNAVAILABLE")
        snap = memory.snapshot()
        matches = [source for source in snap.tasks
                   if task_id(snap.project, source.spec) == scope.task_id
                   and origin_for(snap, source) == origin]
        if len(matches) != 1:
            raise Refusal("DOCUMENT_LEASE_ORIGIN_MISMATCH")
        source = matches[0]
        grant = DocumentGrant(scope.project, snap.commit,
                              ((source.spec["name"], source.blob),))
        memory.assert_current(snap)
        if not scope.is_running():
            raise Refusal("STALE_OR_STOPPED_LEASE")
        return grant, (lease, scope.is_running)

    def admit_next(self, *, _allowed_projects=None, _available=None, _fixture_eligible=None,
                   _fixture_reservations=None):
        # The fixture caller can withhold work that has an unmet dependency.
        # This is not a rank override, grant or dispatch by ID. The default
        # and deployed paths do not send a filter.
        if _fixture_eligible is not None and (
                type(_fixture_eligible) is not frozenset or not 1 <= len(_fixture_eligible) <= 200
                or any(type(i) is not str or not HEX64.fullmatch(i) for i in _fixture_eligible)
                or _allowed_projects != tuple(m.project for m in self.memories)
                or _available != ("local",) or not self.store._created_here
                or type(self.backend) is not DeterministicBackend):
            raise Refusal("FIXTURE_SELECTION_REFUSED")
        if _fixture_reservations is not None and (
                type(_fixture_reservations) is not dict or _fixture_eligible is None
                or set(_fixture_reservations) != _fixture_eligible
                or any(type(v) is not str or HEX64.fullmatch(v) is None for v in _fixture_reservations.values())):
            raise Refusal("FIXTURE_QUEUE_RESERVATIONS_REFUSED")
        state=self.store.status()
        if state["global_stop"]:
            return {"status":"STOP","blocks":[]}
        projects={p["id"]:p for p in state["projects"]}
        existing={t["id"]:t for t in state["tasks"]}
        reserved_catalog = set(self.store._fixture_catalog()) if _fixture_reservations is None else set()
        # Document-only: carry durable, unresolved dispositions into this snapshot.
        # They are not candidates and never authorize a retry, even after RESUME.
        unresolved = {}
        if _allowed_projects is not None and _available is not None:
            unresolved = {
                t["id"]: {"project": t["project"], "task_id": t["id"], "reason": t["reason"]}
                for t in existing.values()
                if t["status"] == "BLOCK" and t["reason"] in {
                    "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED", "STOP_EFFECT_OUTCOME_UNKNOWN",
                    "DOCUMENT_BUNDLE_CITATION_REQUIRED", "DOCUMENT_BUNDLE_EFFECT_OUTCOME_UNKNOWN",
                    "DOCUMENT_REVIEW_OR_CONSUMPTION_UNKNOWN", "DOCUMENT_REVIEW_PRE_EFFECT_REFUSED"}
                and t["project"] in _allowed_projects and t["capability"] in _available
                and not projects[t["project"]]["stopped"] and t["project"] not in reserved_catalog
            }
        if any(t["status"] in {"PENDING","LEASED"} and t["project"] not in reserved_catalog
               and not projects[t["project"]]["stopped"]
               and (_allowed_projects is None or t["project"] in _allowed_projects)
               and (_available is None or t["capability"] in _available) for t in existing.values()):
            return {"status":"EXISTING_WORK","blocks":list(unresolved.values())}
        candidates=[]
        blocks=[]
        for memory in self.memories:
            project=projects.get(memory.project,{"stopped":0,"last_served":0})
            if project["stopped"] or memory.project in reserved_catalog:
                continue
            try:
                snap=memory.snapshot()
            except (Refusal,OSError,ValueError) as exc:
                blocks.append({"project":memory.project,"reason":str(exc)})
                continue
            for source in snap.tasks:
                spec=source.spec
                if _available is not None and spec["capability"] not in _available:
                    continue
                ident=task_id(snap.project,spec)
                if _fixture_eligible is not None and ident not in _fixture_eligible:
                    continue
                origin=origin_for(snap,source)
                old=existing.get(ident)
                if old:
                    old_origin=self.store.provenance(ident)
                    if (old["expected"]!=canonical(spec["expected"]) or old["capability"]!=spec["capability"]
                        or old_origin is None or any(old_origin.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob"))):
                        unresolved.pop(ident, None)  # Keep the more specific conflict only.
                        blocks.append({"project":memory.project,"reason":"CONFLICTING_EXISTING_ADMISSION","task_id":ident})
                    continue
                rank=(project["last_served"],-spec["priority"])
                candidates.append((rank,ident,memory,snap,source))
        blocks.extend(unresolved.values())
        if not candidates:
            return {"status":"BLOCK" if blocks else "IDLE_NO_ADMISSIBLE_WORK","blocks":blocks}
        candidates.sort(key=lambda x:(x[0],x[1]))
        tier=[c for c in candidates if c[0]==candidates[0][0]][:20]
        catalog=[{"task_id":c[1],"label":c[4].spec["label"]} for c in tier]
        try:
            proposal=validate_proposal(self.backend.propose(catalog),catalog)
        except (Refusal,OSError,ValueError,TypeError) as exc:
            return {"status":"BLOCK","reason":"MODEL_PROPOSAL_REFUSED","blocks":blocks+[{"reason":str(exc)}]}
        if proposal["decision"]=="PARK":
            return {"status":"PARK","reason":"BACKEND_ABSTAINED","blocks":blocks}
        _,ident,memory,snap,source=next(c for c in tier if c[1]==proposal["task_id"])
        try:
            memory.assert_current(snap)
            name=stage(self.store.fixtures,source)
            memory.assert_current(snap)
            spec=dict(source.spec)
            spec["name"]=name
            reservation = {} if _fixture_reservations is None else {
                "_fixture_queue_sha256": _fixture_reservations[ident],
                "_fixture_catalog_projects": tuple(sorted(_allowed_projects))}
            result=self.store.submit(snap.project,**spec,origin=origin_for(snap,source),
                                     observed_event_count=state["event_count"],**reservation)
        except (Refusal,OSError,ValueError) as exc:
            return {"status":"BLOCK","reason":str(exc),"blocks":blocks}
        if result["task_id"]!=ident:
            raise Refusal("TASK_ID_MISMATCH")
        return {"status":"ADMITTED" if result["status"]=="PENDING" else result["status"],"task_id":ident,"origin":origin_for(snap,source),"blocks":blocks}

    def _prepare_document_claim(self, lease, observer):
        """Trusted synthetic preparation; no reader invocation here."""
        grant, claim = self.document_scope_for_lease(lease)
        memory = next(m for m in self.memories
                      if isinstance(m, GitMemory) and m.project == grant.project)
        _, running = claim
        expected_sha, expected_op = lease["source_sha"], lease["op"]
        if memory.head() != grant.commit or running() is not True:
            raise Refusal("DOCUMENT_SCOPE_REVOKED")

        def read():
            if running() is not True:
                raise Refusal("DOCUMENT_SCOPE_REVOKED")
            pages = observer(grant, claim)
            if running() is not True:
                raise Refusal("DOCUMENT_SCOPE_REVOKED")
            doc = verify_document_pages(grant, grant.sources[0][0], pages)
            raw = b"".join(segment.text.encode("utf-8") for segment in doc.segments)
            if doc.sha256 != expected_sha:
                raise Refusal("DOCUMENT_SOURCE_HASH_MISMATCH")
            if memory.head() != grant.commit:
                raise Refusal("CANONICAL_HEAD_DRIFT")
            if running() is not True:
                raise Refusal("DOCUMENT_SCOPE_REVOKED")
            result = doc.sha256 if expected_op == "sha256" else len(raw.splitlines())
            return {"result": result, "source_sha256": doc.sha256, "source_bytes": doc.size}
        return read

    def cycle(self, *, document_observer=None, fixture_mission=None, authorized_documents=None,
              owner_approval=None):
        """Dispatch the configured document or legacy path through this Store.

        An explicit authenticated controller is required for the document
        route. The default CLI/scheduler still only admits legacy work.
        """
        if authorized_documents is not None:
            from .authorized_documents import AuthorizedDocumentSchedule, AuthorizedDocuments
            if (document_observer is not None or fixture_mission is not None
                    or type(authorized_documents) not in (AuthorizedDocuments, AuthorizedDocumentSchedule)):
                raise Refusal("DOCUMENT_ROUTE_CONFLICT")
            if type(authorized_documents) is AuthorizedDocumentSchedule:
                if owner_approval is not None:
                    raise Refusal("DOCUMENT_ROUTE_CONFLICT")
                authorized = authorized_documents.cycle(self.store)
            else:
                authorized = authorized_documents.cycle(self.store, owner_approval)
            if (authorized["execution"]["status"] == "IDLE_NO_ADMISSIBLE_WORK"
                    and "reason" not in authorized["execution"]):
                # Empty, not contended, document lane. Continue ordinary
                # queued work without staging a new legacy catalog fixture.
                authorized["execution"] = self.store.run_once(owner="supervisor-worker")
            return authorized
        if owner_approval is not None:
            raise Refusal("DOCUMENT_RUNTIME_NOT_CONFIGURED")
        if fixture_mission is not None:
            if document_observer is not None:
                raise Refusal("DOCUMENT_ROUTE_CONFLICT")
            from .document_service import run_fixture_cycle
            return run_fixture_cycle(self, fixture_mission)
        if document_observer is not None and not callable(document_observer):
            raise Refusal("DOCUMENT_OBSERVER_INVALID")
        allowed_projects = tuple(m.project for m in self.memories) if document_observer is not None else None
        available = ("local",)
        admission = (self.admit_next() if allowed_projects is None else
                     self.admit_next(_allowed_projects=allowed_projects, _available=available))
        # A failed plan never creates work. Already-admitted work stays under Store control.
        if document_observer is None:
            execution=self.store.run_once(owner="supervisor-worker")
            return {"admission":admission,"execution":execution}
        detail = {"status": "NOT_EXECUTED"}
        def prepare_claim(lease):
            try:
                read = self._prepare_document_claim(lease, document_observer)
            except (Refusal, OSError, ValueError, TypeError) as exc:
                detail.update(status="PRE_EFFECT_REFUSED", reason=str(exc))
                raise
            def observe_claim():
                try:
                    proposal = read()
                except Refusal as exc:
                    detail.update(status="REFUSED", reason=str(exc))
                    raise
                except (OSError, ValueError, TypeError) as exc:
                    detail.update(status="REFUSED", reason="DOCUMENT_OBSERVATION_REFUSED")
                    raise Refusal("DOCUMENT_OBSERVATION_REFUSED") from exc
                detail.update(status="PAGES_VERIFIED")
                return proposal
            return observe_claim
        execution = self.store.run_once(owner="supervisor-worker", available=available, _prepare_claim=prepare_claim,
                                        _allowed_projects=allowed_projects)
        return {"admission":admission,"execution":execution,"document_observation":detail}
