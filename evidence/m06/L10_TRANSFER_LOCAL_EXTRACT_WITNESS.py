#!/usr/bin/env python3
"""Local DEV extract witness, NOT full Mac campaign or authenticated transport.
Exact source slices with explicit imports and native-loader adapter; no Git, model
or network. Independent boundary fixture; does not replay the pending Mac run.
"""
from __future__ import annotations
import base64,hashlib,json,re,sys,types
from typing import Any
from dataclasses import dataclass
from urllib.parse import urlsplit,quote as urlquote

OPS = {"sha256", "line_count"}
CAPS = {"local", "mac"}
MAX_ATTEMPTS = 3
MAX_BYTES = 1024 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Refusal(RuntimeError):
    pass


HEX40=re.compile(r"[0-9a-f]{40}\Z")
HEX64=re.compile(r"[0-9a-f]{64}\Z")
FIELDS={"op","name","expected","source_sha","label","priority","capability"}

# Controller-owned grant for a trusted synthetic Git repository.
# Not a credential, runtime tool registration or real-project admission.
def _document_path(path):
    return (isinstance(path, str) and 0 < len(path) <= 512
            and all(SAFE_NAME.fullmatch(part) for part in path.split("/")))

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple[tuple[str, str], ...]

    def __post_init__(self):
        if (not isinstance(self.project, str) or not SAFE_NAME.fullmatch(self.project)
                or not isinstance(self.commit, str) or not HEX40.fullmatch(self.commit)
                or type(self.sources) is not tuple or not 1 <= len(self.sources) <= 20):
            raise Refusal("INVALID_DOCUMENT_GRANT")
        seen = set()
        for item in self.sources:
            if (type(item) is not tuple or len(item) != 2 or not _document_path(item[0])
                    or not isinstance(item[1], str) or not HEX40.fullmatch(item[1])
                    or item[0] in seen):
                raise Refusal("INVALID_DOCUMENT_GRANT")
            seen.add(item[0])

@dataclass(frozen=True)
class TextSegment:
    start: int
    end: int
    text: str

@dataclass(frozen=True)
class PinnedDocument:
    project: str
    commit: str
    path: str
    blob: str
    sha256: str
    size: int
    segments: tuple[TextSegment, ...]

# Consumer-side coverage proof. No assertion about live HEAD, model attention or
# tool identity follows from reconstructing a pinned Git blob.
DOCUMENT_SEGMENT_BYTES = 16384
# A UTF-8 boundary can move a cut back by at most three bytes.
MAX_DOCUMENT_SEGMENTS = (MAX_BYTES + DOCUMENT_SEGMENT_BYTES - 4) // (DOCUMENT_SEGMENT_BYTES - 3)
DOCUMENT_PAGE_FIELDS = frozenset({"commit","path","source_blob","source_sha256","source_bytes",
                                  "segment_count","index","start","end","segment_sha256","text"})

def pinned_document_from_bytes(grant: DocumentGrant, path: str, oid: str, data: bytes) -> PinnedDocument:
    """One bounded page representation for local Git and admitted object transports."""
    if (type(grant) is not DocumentGrant or not _document_path(path)
            or path not in dict(grant.sources) or dict(grant.sources)[path] != oid):
        raise Refusal("DOCUMENT_BLOB_MISMATCH")
    if type(data) is not bytes or len(data)>MAX_BYTES:
        raise Refusal("GIT_BLOB_TOO_LARGE")
    actual=hashlib.sha1(("blob "+str(len(data))+chr(0)).encode()+data).hexdigest()
    if actual!=oid:
        raise Refusal("GIT_OBJECT_IDENTITY_MISMATCH")
    try:
        data.decode("utf-8")
    except UnicodeError as exc:
        raise Refusal("DOCUMENT_NOT_UTF8") from exc
    segments=[]
    start=0
    while start<len(data):
        end=min(start+DOCUMENT_SEGMENT_BYTES,len(data))
        while end<len(data) and data[end]&0xC0==0x80:
            end-=1
        segments.append(TextSegment(start,end,data[start:end].decode("utf-8")))
        start=end
    return PinnedDocument(grant.project,grant.commit,path,oid,digest(data),
                          len(data),tuple(segments))

def document_page(doc: PinnedDocument, index: int) -> dict:
    """Shared page contract for existing local and native tool adapters."""
    if type(doc) is not PinnedDocument or type(index) is not int or index < 0:
        raise Refusal("DOCUMENT_SCOPE_OR_INDEX_MISMATCH")
    count = len(doc.segments)
    if count == 0 and index == 0:
        start, end, content = 0, 0, ""
    elif index < count:
        seg = doc.segments[index]
        start, end, content = seg.start, seg.end, seg.text
    else:
        raise Refusal("DOCUMENT_SCOPE_OR_INDEX_MISMATCH")
    return {"commit":doc.commit,"path":doc.path,"source_blob":doc.blob,
            "source_sha256":doc.sha256,"source_bytes":doc.size,
            "segment_count":count,"index":index,"start":start,"end":end,
            "segment_sha256":digest(content.encode("utf-8")),"text":content}

def verify_document_pages(grant: DocumentGrant, path: str, pages) -> PinnedDocument:
    """Reconstruct only a complete ordered document matching the controller grant."""
    if (type(grant) is not DocumentGrant or not _document_path(path)
            or path not in dict(grant.sources)):
        raise Refusal("DOCUMENT_COVERAGE_SCOPE")
    if type(pages) not in (tuple,list) or not 1 <= len(pages) <= MAX_DOCUMENT_SEGMENTS:
        raise Refusal("DOCUMENT_COVERAGE_COUNT")
    blob = dict(grant.sources)[path]
    segments = []
    raw = bytearray()
    identity = None
    for i, page in enumerate(pages):
        if type(page) is not dict or set(page) != DOCUMENT_PAGE_FIELDS:
            raise Refusal("DOCUMENT_COVERAGE_SCHEMA")
        if (page["commit"],page["path"],page["source_blob"]) != (grant.commit,path,blob):
            raise Refusal("DOCUMENT_COVERAGE_SCOPE")
        size,count,sha = page["source_bytes"],page["segment_count"],page["source_sha256"]
        if (type(size) is not int or not 0 <= size <= MAX_BYTES
                or type(count) is not int or not 0 <= count <= MAX_DOCUMENT_SEGMENTS
                or not isinstance(sha,str) or not HEX64.fullmatch(sha)):
            raise Refusal("DOCUMENT_COVERAGE_SCHEMA")
        if identity is None:
            identity = (size,count,sha)
        if identity != (size,count,sha) or len(pages) != max(1,count):
            raise Refusal("DOCUMENT_COVERAGE_COUNT")
        index,start,end,content = page["index"],page["start"],page["end"],page["text"]
        if (type(index) is not int or index != i or type(start) is not int
                or type(end) is not int or start != len(raw) or not isinstance(content,str)
                or len(content) > DOCUMENT_SEGMENT_BYTES):
            raise Refusal("DOCUMENT_COVERAGE_OFFSETS")
        try:
            chunk = content.encode("utf-8")
        except UnicodeError as exc:
            raise Refusal("DOCUMENT_COVERAGE_UTF8") from exc
        if (len(chunk) > DOCUMENT_SEGMENT_BYTES or end != start+len(chunk) or end > size
                or (count == 0 and (size != 0 or chunk)) or (count > 0 and not chunk)):
            raise Refusal("DOCUMENT_COVERAGE_OFFSETS")
        if page["segment_sha256"] != digest(chunk):
            raise Refusal("DOCUMENT_COVERAGE_SEGMENT_HASH")
        raw.extend(chunk)
        if count:
            segments.append(TextSegment(start,end,content))
    data = bytes(raw)
    size,count,sha = identity
    actual_blob = hashlib.sha1(("blob "+str(len(data))+chr(0)).encode()+data).hexdigest()
    if len(data) != size or digest(data) != sha or actual_blob != blob:
        raise Refusal("DOCUMENT_COVERAGE_IDENTITY")
    return PinnedDocument(grant.project,grant.commit,path,blob,sha,size,tuple(segments))

def _normalize_ws(text: str) -> str:
    """Collapse all whitespace runs to single spaces for verbatim matching."""
    return " ".join((text or "").split())


# Markdown artifacts that retrieval tools inject into otherwise-identical prose.
# ``web_extract`` returns markdown, so the most citation-worthy sentences are
# exactly the ones carrying inline links and emphasis around terms:
#   "including _[ERAP1](https://…/erap1/)_, _[IL1A](…)_, have also been…"
# reads identically to the page a human sees.  Matching has to see through that
# markup, or the skill pushes the agent toward weaker evidence fragments.
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\((?:[^()\s]|\([^()]*\))*\)")
_MD_NOISE_RE = re.compile(r"[*_`~]|\\(?=[^\w\s])")


def _match_key(text: str) -> str:
    """Canonicalize text for verbatim comparison.

    Whitespace-, case-, and markdown-insensitive: inline links collapse to
    their label, emphasis/code markers and backslash escapes are dropped.  The
    stored quote keeps whatever the caller passed, so the rendered evidence
    block shows clean prose rather than extractor artifacts.
    """
    collapsed = _MD_LINK_RE.sub(r"\1", text or "")
    return _normalize_ws(_MD_NOISE_RE.sub("", collapsed)).casefold()


def quote_in_evidence(quote: str, evidence: str) -> bool:
    """True when ``quote`` appears verbatim in the fetched ``evidence`` text,
    ignoring whitespace, case, and markdown markup on either side."""
    q = _match_key(quote)
    return bool(q) and q in _match_key(evidence)



core_refusal=Refusal
# Native quote matcher exact slice, isolated in a simple namespace.
native=types.SimpleNamespace(quote_in_evidence=quote_in_evidence)
class QuoteRefusal(ValueError): pass
def require(ok,reason):
    if not ok: raise QuoteRefusal(reason)
def _load(name):
    assert name=="citations"
    return native

@dataclass(frozen=True)
class SourceEvidence:
    """Text bytes and digest from an independently trusted acquisition receipt."""
    url:str
    text_sha256:str
    text_bytes:bytes
def verify_bound_quote(source_id,quote,trusted_sources,ledger_urls):
    require(type(source_id) is int and source_id>0 and source_id in trusted_sources and source_id in ledger_urls,"SOURCE_NOT_ADMITTED")
    require(isinstance(quote,str) and 3<=len(quote.split()) and len(quote)<=2000,"QUOTE_SIZE")
    src=trusted_sources[source_id]
    require(isinstance(src,SourceEvidence) and isinstance(src.url,str) and src.url==ledger_urls[source_id],"SOURCE_URL_MISMATCH")
    url=urlsplit(src.url)
    require(url.scheme in ("https","http") and bool(url.hostname) and url.username is None and url.password is None,"SOURCE_URL")
    require(isinstance(src.text_bytes,bytes) and 0<len(src.text_bytes)<=4*1024*1024 and isinstance(src.text_sha256,str) and bool(re.fullmatch(r"[a-f0-9]{64}",src.text_sha256)) and hashlib.sha256(src.text_bytes).hexdigest()==src.text_sha256,"EVIDENCE_BYTES_MISMATCH")
    try:text=src.text_bytes.decode("utf-8")
    except UnicodeError:raise Refusal("EVIDENCE_UTF8")
    require(_load("citations").quote_in_evidence(quote,text),"QUOTE_NOT_IN_BOUND_TEXT")
    return {"source_id":source_id,"url":src.url,"text_sha256":src.text_sha256,"quote":quote,"scope":"BOUND_TEXT_ONLY"}

def inspect_receipt(memory: GitMemory, grant: DocumentGrant, path: str, quote: str):
    """Return one exact contextual quotation from the granted current receipt.

    Reject ambiguity rather than infer a verdict. The caller must enforce
    current admission/revocation at use; HEAD checks alone are not authorization.
    """
    if not isinstance(quote, str) or not quote or "\n" in quote or "\r" in quote:
        raise Refusal("ONE_LINE_QUOTE_REQUIRED")
    doc = memory.read_document(grant, path)
    raw = "".join(seg.text for seg in doc.segments).encode("utf-8")
    # Synthetic URI identifies the exact object; never fetched.
    uri = "https://fixture.invalid/" + urlquote(doc.project, safe="") + "/blob/" + doc.commit + "/" + urlquote(doc.path, safe="/")
    evidence = SourceEvidence(uri, doc.sha256, raw)
    bound = verify_bound_quote(1, quote, {1: evidence}, {1: uri})
    text = raw.decode("utf-8")
    if text.count(quote) != 1:
        raise Refusal("QUOTE_NOT_EXACT_OR_AMBIGUOUS")
    lines = text.splitlines()
    matches = [(i, line) for i, line in enumerate(lines, 1) if quote in line]
    if len(matches) != 1 or len(matches[0][1].encode("utf-8")) > 4096:
        raise Refusal("QUOTE_CONTEXT_NOT_BOUNDED")
    number, context = matches[0]
    memory.assert_current(doc)
    return {
        **bound, "project": doc.project, "commit": doc.commit, "path": doc.path,
        "blob": doc.blob, "line": number, "context": context,
        "claim_status": "UNKNOWN", "authority_granted": False,
    }

def inspect_transferred_receipt(grant, path, quote, pages, is_current):
    """Reuse exact coverage and citation guards; check authority before and after.

    is_current(grant, path) must enforce current HEAD AND scope/STOP externally.
    It is controller-owned, not a worker-supplied boolean. A race after return
    needs the normal controller's final admission gate. No action authorized.
    """
    if type(grant) is not DocumentGrant or not callable(is_current):
        raise Refusal("TRANSFER_CONTROLLER_REQUIRED")

    def current():
        try:
            ok = is_current(grant, path) is True
        except Exception:
            ok = False
        if not ok:
            raise Refusal("TRANSFER_AUTHORITY_NOT_CURRENT")

    class ReceivedPages:
        def read_document(self, requested, requested_path):
            if requested != grant or requested_path != path:
                raise Refusal("TRANSFER_SCOPE")
            current()
            return verify_document_pages(grant, path, pages)

        def assert_current(self, document):
            if (document.project, document.commit, document.path, document.blob) != (
                    grant.project, grant.commit, path, dict(grant.sources).get(path)):
                raise Refusal("TRANSFER_SCOPE")
            current()

    current()
    result = inspect_receipt(ReceivedPages(), grant, path, quote)
    current()
    return {**result, "controller_coverage": "COMPLETE_VERIFIED",
            "claim_status": "UNKNOWN", "authority_granted": False}


def main():
    assert sys.flags.isolated and __debug__
    # Quote crosses page boundary but the complete line is short.
    quote="source transfer verified"
    raw=("x"*16360+"\nDECISION: not "+quote+"\n").encode()
    oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    grant=DocumentGrant("synthetic-a","a"*40,(("receipt.md",oid),))
    doc=pinned_document_from_bytes(grant,"receipt.md",oid,raw)
    pages=[document_page(doc,i) for i in range(len(doc.segments))]
    assert len(pages)==2 and quote not in pages[0]["text"] and quote not in pages[1]["text"]
    def current(g,p): return g==grant and p=="receipt.md"
    result=inspect_transferred_receipt(grant,"receipt.md",quote,pages,current)
    assert result["context"]=="DECISION: not "+quote and result["authority_granted"] is False
    assert result["claim_status"]=="UNKNOWN" and result["controller_coverage"]=="COMPLETE_VERIFIED"
    print("CROSS_PAGE_CONTEXT_PASS",oid,doc.sha256,flush=True)
    # Worker replays a same-object page under an unauthorized project.
    other=DocumentGrant("synthetic-b",grant.commit,grant.sources)
    for name,g,guard,expected in [
        ("other_project",other,current,"TRANSFER_AUTHORITY_NOT_CURRENT"),
        ("non_boolean_guard",grant,lambda *_:1,"TRANSFER_AUTHORITY_NOT_CURRENT"),
    ]:
        try:inspect_transferred_receipt(g,"receipt.md",quote,pages,guard)
        except core_refusal as e:assert str(e)==expected;print(name,"REFUSED",str(e),flush=True)
        else:raise AssertionError(name)
    calls=0
    def revoked(g,p):
        nonlocal calls
        calls+=1
        return calls<4 and current(g,p)
    try:inspect_transferred_receipt(grant,"receipt.md",quote,pages,revoked)
    except core_refusal as e:assert str(e)=="TRANSFER_AUTHORITY_NOT_CURRENT" and calls==4
    else:raise AssertionError("late revoked accepted")
    print("LATE_REVOKED_REFUSED",calls,flush=True)
    print("PASS_SCOPE_M06_TRANSFER_EXTRACT_LOCAL=4/4",flush=True)
if __name__=="__main__":main()
