"""One bounded synthetic planning/execution cycle; model is advisory only."""
from __future__ import annotations
import os
import tempfile
from pathlib import Path
from .core import Store, Refusal, digest, canonical, read_fixture
from .memory import DocumentGrant, GitMemory, verify_document_pages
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

    def admit_next(self):
        state=self.store.status()
        if state["global_stop"]:
            return {"status":"STOP","blocks":[]}
        projects={p["id"]:p for p in state["projects"]}
        existing={t["id"]:t for t in state["tasks"]}
        if any(t["status"] in {"PENDING","LEASED"} and not projects[t["project"]]["stopped"] for t in existing.values()):
            return {"status":"EXISTING_WORK","blocks":[]}
        candidates=[]
        blocks=[]
        for memory in self.memories:
            project=projects.get(memory.project,{"stopped":0,"last_served":0})
            if project["stopped"]:
                continue
            try:
                snap=memory.snapshot()
            except (Refusal,OSError,ValueError) as exc:
                blocks.append({"project":memory.project,"reason":str(exc)})
                continue
            for source in snap.tasks:
                spec=source.spec
                ident=task_id(snap.project,spec)
                origin=origin_for(snap,source)
                old=existing.get(ident)
                if old:
                    old_origin=self.store.provenance(ident)
                    if (old["expected"]!=canonical(spec["expected"]) or old["capability"]!=spec["capability"]
                        or old_origin is None or any(old_origin.get(k)!=origin[k] for k in ("kind","source_name","source_sha","source_blob"))):
                        blocks.append({"project":memory.project,"reason":"CONFLICTING_EXISTING_ADMISSION","task_id":ident})
                    continue
                rank=(project["last_served"],-spec["priority"])
                candidates.append((rank,ident,memory,snap,source))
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
            result=self.store.submit(snap.project,**spec,origin=origin_for(snap,source),observed_event_count=state["event_count"])
        except (Refusal,OSError,ValueError) as exc:
            return {"status":"BLOCK","reason":str(exc),"blocks":blocks}
        if result["task_id"]!=ident:
            raise Refusal("TASK_ID_MISMATCH")
        return {"status":"ADMITTED" if result["status"]=="PENDING" else result["status"],"task_id":ident,"origin":origin_for(snap,source),"blocks":blocks}

    def _observe_document_claim(self, lease, observer):
        """Derive a single-source synthetic grant from the existing active claim.

        This does not admit a real project or create a credential or new lease.
        The observer is trusted in-process DEV code, not a model/tool argument.
        """
        memory = next((m for m in self.memories
                       if isinstance(m, GitMemory) and m.project == lease["project"]), None)
        if memory is None:
            raise Refusal("DOCUMENT_PROJECT_NOT_ADMITTED")
        scope = self.store.scope_for_lease(lease, expected_project=memory.project)
        origin = self.store.provenance(lease["id"])
        if type(origin) is not dict or origin.get("kind") != "git-synthetic":
            raise Refusal("DOCUMENT_ORIGIN_NOT_BOUND")
        snap = memory.snapshot()
        if (snap.commit, snap.manifest_blob) != (origin.get("commit"), origin.get("manifest_blob")):
            raise Refusal("CANONICAL_HEAD_DRIFT")
        matches = [source for source in snap.tasks
                   if task_id(snap.project, source.spec) == lease["id"]
                   and origin_for(snap, source) == origin]
        if len(matches) != 1:
            raise Refusal("DOCUMENT_ORIGIN_NOT_BOUND")
        source = matches[0]
        grant = DocumentGrant(snap.project, snap.commit,
                              ((source.spec["name"], source.blob),))
        memory.assert_current(snap)
        if scope.is_running() is not True:
            raise Refusal("DOCUMENT_SCOPE_REVOKED")
        pages = observer(grant, (dict(lease), scope.is_running))
        if scope.is_running() is not True:
            raise Refusal("DOCUMENT_SCOPE_REVOKED")
        doc = verify_document_pages(grant, source.spec["name"], pages)
        raw = b"".join(segment.text.encode("utf-8") for segment in doc.segments)
        if doc.sha256 != lease["source_sha"]:
            raise Refusal("DOCUMENT_SOURCE_HASH_MISMATCH")
        memory.assert_current(snap)
        if scope.is_running() is not True:
            raise Refusal("DOCUMENT_SCOPE_REVOKED")
        result = doc.sha256 if lease["op"] == "sha256" else len(raw.splitlines())
        return {"result": result, "source_sha256": doc.sha256, "source_bytes": doc.size}

    def cycle(self, *, document_observer=None):
        """Bounded synthetic cycle; optional trusted document observation.

        No document observer is configured by the default/native runtime path.
        The observer returns complete ordered document pages, not an asserted
        result. Existing coverage verification reconstructs the pinned bytes;
        Store.finish independently reobserves the local fixture. Neither proves
        native transport authenticity or a real document mission.
        """
        if document_observer is not None and not callable(document_observer):
            raise Refusal("DOCUMENT_OBSERVER_INVALID")
        admission=self.admit_next()
        # A failed plan never creates work. Already-admitted work stays under Store control.
        if document_observer is None:
            execution=self.store.run_once(owner="supervisor-worker")
            return {"admission":admission,"execution":execution}
        detail = {"status": "NOT_EXECUTED"}
        def observe_claim(lease):
            try:
                proposal = self._observe_document_claim(lease, document_observer)
            except Refusal as exc:
                detail.update(status="REFUSED", reason=str(exc))
                raise
            except (OSError, ValueError, TypeError) as exc:
                detail.update(status="REFUSED", reason="DOCUMENT_OBSERVATION_REFUSED")
                raise Refusal("DOCUMENT_OBSERVATION_REFUSED") from exc
            detail.update(status="PAGES_VERIFIED")
            return proposal
        execution = self.store.run_once(owner="supervisor-worker", _observe_claim=observe_claim)
        return {"admission":admission,"execution":execution,"document_observation":detail}
