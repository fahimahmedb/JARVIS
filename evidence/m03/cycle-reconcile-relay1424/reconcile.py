"""Deterministic evidence-only reconstruction from pinned UTF-8 Git blobs."""
import hashlib
import re

def blob(s):
    b=s.encode()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()

def patch_exact(s,p):
    lines=s.splitlines(keepends=True)
    for h in re.split(r"(?m)^@@ ",p)[1:]:
        header,body=h.split("\n",1)
        m=re.match(r"-(\d+),(\d+) \+(\d+),(\d+) @@",header)
        assert m,header
        old=[];new=[]
        for line in body.splitlines(keepends=True):
            if line.startswith(("--- ","+++ ")):break
            assert line[0] in " +-",repr(line)
            if line[0] in " -":old.append(line[1:])
            if line[0] in " +":new.append(line[1:])
        assert len(old)==int(m[2]) and len(new)==int(m[4]),header
        inds=[i for i in range(len(lines)-len(old)+1) if lines[i:i+len(old)]==old]
        assert len(inds)==1,(header,inds)
        i=inds[0];lines[i:i+len(old)]=new
    return "".join(lines)

def replace_once(s,old,new):
    assert s.count(old)==1,old[:200]
    return s.replace(old,new,1)

def build(D):
    for name,(h,s) in D.items():
        assert blob(s)==h,(name,blob(s),h)
    print("INPUT_BLOBS_VERIFIED",len(D),flush=True)
    core=D["bridge_core"][1]
    core=patch_exact(core,D["f84936e590f625d967c75014aff4b6e45da11db9"][1].split("--- bridge/tests")[0])
    assert blob(core)=="c6aae2733e9ed87d83a8399b0289ae9362a8f5b2"
    core=patch_exact(core,D["a389aeecdaad23733a5ddaa9943ddff1d6a85b2b"][1])
    assert blob(core)=="d15f2904097cacf778d1f7acc77739e145cb089e"
    core=patch_exact(core,D["1743b468295663196943b0d060c203e34d951845"][1])
    assert blob(core)=="c58608ef268d9bf78d1b3b317ec8d99cf7753f9c"
    sup=patch_exact(D["bridge_supervisor"][1],D["f62bcbd7a21a8be9183f8d1cb02586f0baa77017"][1].split("--- prior/tests")[0])
    assert blob(sup)=="463a3c73d102f26c35d958deac1e64f4b396d72e"
    old_core=D["cycle_core"][1]
    old_sup=D["cycle_supervisor"][1]
    assert blob(old_core)=="6ee851cedb498dce873345b23a62550961ce6610"
    assert blob(old_sup)=="a2d1f7049a74037612a70315e46b7fba0257bb63"
    # Preserve combined quarantine reporting exactly. Insert a trusted pre-effect
    # preparation stage; only it can select the pre-effect terminal reason.
    core=replace_once(core,'    def run_once(self, owner="local-worker", available=("local",)):\n        lease = self.claim(owner, available=available)',
        '    def run_once(self, owner="local-worker", available=("local",), *, _prepare_claim=None):\n        if _prepare_claim is not None and not callable(_prepare_claim):\n            raise Refusal("DOCUMENT_OBSERVER_INVALID")\n        lease = self.claim(owner, available=available)')
    core=replace_once(core,'''        try:
            proposal = observe(self.fixtures, lease["op"], lease["input"])
        except (Refusal, OSError):
            proposal = None
        try:
            return self.finish(lease, proposal)''','''        try:
            if _prepare_claim is None:
                try:
                    proposal = observe(self.fixtures, lease["op"], lease["input"])
                except (Refusal, OSError):
                    proposal = None
            else:
                try:
                    observer = _prepare_claim(dict(lease))
                    if not callable(observer):
                        raise Refusal("DOCUMENT_OBSERVER_INVALID")
                except (Refusal, OSError, ValueError, TypeError):
                    # Only the trusted preparation phase can attest no observer was invoked.
                    with self.tx():
                        row = self._active(lease, time.time())
                        if row["project"] != lease["project"]:
                            raise Refusal("M03_SCOPE_GRANT_MISMATCH")
                        return self._terminal(row, "BLOCK", "DOCUMENT_SCOPE_PRE_EFFECT_REFUSED")
                try:
                    proposal = observer()
                except (Refusal, OSError):
                    proposal = None
            return self.finish(lease, proposal)''')
    sup=replace_once(sup,"from .memory import DocumentGrant, GitMemory\n","from .memory import DocumentGrant, GitMemory, verify_document_pages\n")
    # Reuse derived-grant producer rather than repeat grant derivation.
    # Reuse the concurrent coverage/independent fixture contract.
    prepare='''    def _prepare_document_claim(self, lease, observer):
        """Trusted synthetic preparation; no reader invocation here."""
        grant, claim = self.document_scope_for_lease(lease)
        memory = next(m for m in self.memories
                      if isinstance(m, GitMemory) and m.project == grant.project)
        _, running = claim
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
            if doc.sha256 != lease["source_sha"]:
                raise Refusal("DOCUMENT_SOURCE_HASH_MISMATCH")
            if memory.head() != grant.commit:
                raise Refusal("CANONICAL_HEAD_DRIFT")
            if running() is not True:
                raise Refusal("DOCUMENT_SCOPE_REVOKED")
            result = doc.sha256 if lease["op"] == "sha256" else len(raw.splitlines())
            return {"result": result, "source_sha256": doc.sha256, "source_bytes": doc.size}
        return read

'''
    cycle=old_sup[old_sup.index("    def cycle("):]
    cycle=replace_once(cycle,'''        def observe_claim(lease):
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
        execution = self.store.run_once(owner="supervisor-worker", _observe_claim=observe_claim)''','''        def prepare_claim(lease):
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
        execution = self.store.run_once(owner="supervisor-worker", _prepare_claim=prepare_claim)''')
    sup=sup[:sup.index("    def cycle(")]+prepare+cycle
    return core,sup
