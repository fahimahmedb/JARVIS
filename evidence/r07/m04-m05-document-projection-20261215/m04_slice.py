# Source-pinned function slice; unrelated module definitions/imports omitted.
# jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601: lines 28-47
#   MAX_BYTES, SAFE_NAME, digest, Refusal.
# jarvis/memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56: lines 18-196
#   document path/grant, pinned bytes, pages/coverage, query validation/search.
# jarvis/hermes_document.py blob e77afaed5b0722eb708af82a577d1851cda19d8b: lines 26-86
#   _request and document_result. Executed as an isolated function-level slice;
#   GitMemory, registry, transport and native binding are not invoked.
import hashlib, re
from dataclasses import dataclass

# Exact required definitions from jarvis/core.py (source-pinned in the receipt).
MAX_BYTES = 1024 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

class Refusal(RuntimeError):
    pass

# Exact document contract helpers from jarvis/memory.py.
HEX40=re.compile(r"[0-9a-f]{40}\Z")
HEX64=re.compile(r"[0-9a-f]{64}\Z")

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

DOCUMENT_SEGMENT_BYTES = 16384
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

def valid_document_query(query):
    return (isinstance(query,str) and 1 <= len(query) <= 128
            and not any(ord(c)<32 or ord(c)==127 for c in query)
            and not any(0xd800<=ord(c)<=0xdfff for c in query))

def document_matches(doc: PinnedDocument, query: str, limit: int = 3) -> dict:
    """Literal search of a verified document; one match per line, bounded excerpts."""
    if (type(doc) is not PinnedDocument or not valid_document_query(query)
            or type(limit) is not int or not 1<=limit<=20):
        raise Refusal("DOCUMENT_SEARCH_INVALID")
    hits, count, offset = [], 0, 0
    for number,line in enumerate("".join(s.text for s in doc.segments).split("\n"),1):
        col=line.find(query)
        if col>=0:
            count+=1
            hits.append((number,line,col,offset))
            if len(hits)>limit:
                hits.pop(0)
        offset+=len(line.encode("utf-8"))+1
    selected=hits
    hits=[]
    for number,line,col,offset in selected:
        start=max(0,col-60)
        end=min(len(line),start+240)
        begin_byte=offset+len(line[:start].encode("utf-8"))
        end_byte=begin_byte+len(line[start:end].encode("utf-8"))
        pages=[i for i,seg in enumerate(doc.segments)
               if seg.start<end_byte and seg.end>begin_byte]
        hits.append({"line":number,"column":col+1,
                     "excerpt_start_column":start+1,
                     "excerpt":line[start:end],
                     "excerpt_truncated":start>0 or end<len(line),
                     "start_byte":begin_byte,"end_byte":end_byte,
                     "pages":pages})
    return {"query":query,"matching_lines":count,"shown":len(hits),
            "omitted":count-len(hits),
            "selection":"LAST_MATCHING_LINES_IN_FILE_ORDER",
            "matches":hits}

# Exact M04 request and projection functions from jarvis/hermes_document.py.
def _request(grant, args):
    if (type(grant) is not DocumentGrant or type(args) is not dict
            or set(args) not in ({"path","commit","index"},{"path","commit","find"},
                                 {"path","commit","find_many"})):
        raise Refusal("DOCUMENT_REQUEST_INVALID")
    path=args["path"]
    if not isinstance(path,str) or path not in dict(grant.sources) or args["commit"]!=grant.commit:
        raise Refusal("DOCUMENT_REQUEST_SCOPE")
    if "find" in args:
        if not valid_document_query(args["find"]):
            raise Refusal("DOCUMENT_REQUEST_INVALID")
    elif "find_many" in args:
        q=args["find_many"]
        if (type(q) is not list or not 1<=len(q)<=4 or any(not valid_document_query(x) for x in q)
                or len(set(q))!=len(q)):
            raise Refusal("DOCUMENT_REQUEST_INVALID")
    elif type(args["index"]) is not int or not 0<=args["index"]<MAX_DOCUMENT_SEGMENTS:
        raise Refusal("DOCUMENT_REQUEST_INVALID")
    return path

def document_result(grant, args, reader, is_running):
    """Controller-owned projection. Only this side needs the complete verified blob."""
    path=_request(grant,args)
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    doc=reader(grant,path)
    if (type(doc) is not PinnedDocument or (doc.project,doc.commit,doc.path,doc.blob)
            !=(grant.project,grant.commit,path,dict(grant.sources)[path])):
        raise Refusal("DOCUMENT_IDENTITY")
    pages=[document_page(doc,i) for i in range(max(1,len(doc.segments)))]
    verified=verify_document_pages(grant,path,pages)
    if any(a.end-a.start+len(b.text[0].encode("utf-8"))<=DOCUMENT_SEGMENT_BYTES
           for a,b in zip(verified.segments,verified.segments[1:])):
        verified=pinned_document_from_bytes(grant,path,verified.blob,
                    b"".join(seg.text.encode("utf-8") for seg in verified.segments))
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    if "index" in args:
        result=document_page(verified,args["index"])
    else:
        result={"commit":verified.commit,"path":path,"source_blob":verified.blob,
                "source_sha256":verified.sha256,"source_bytes":verified.size,
                "segment_count":len(verified.segments),"controller_coverage":"COMPLETE_VERIFIED",
                "model_coverage":"EXCERPTS_ONLY",
                "search_semantics":"CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE"}
        if "find" in args:
            result["search"]=document_matches(verified,args["find"],3)
        else:
            result["searches"]=[]
            for q in args["find_many"]:
                if is_running() is not True:
                    raise Refusal("DOCUMENT_REVOKED")
                result["searches"].append(document_matches(verified,q,3))
    if is_running() is not True:
        raise Refusal("DOCUMENT_REVOKED")
    return result
