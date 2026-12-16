from __future__ import annotations
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

# Exact source-slice pins from JARVIS main, verified through GitHub:
# jarvis/core.py      c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601
# jarvis/memory.py    74fe8113f3512d58450d3342d33ed8cdaebd8d56
# jarvis/hermes_document.py e77afaed5b0722eb708af82a577d1851cda19d8b
MAX_BYTES = 1024 * 1024
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
HEX64 = re.compile(r"[0-9a-f]{64}\Z")

def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

class Refusal(RuntimeError):
    pass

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
    """Exact M04 memory.py source slice."""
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
    """Exact M04 memory.py source slice."""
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
    """Exact M04 memory.py source slice."""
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

# Exact M04 hermes_document.py source slice.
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
    """Exact M04 hermes_document.py source slice."""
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

def make_projection(source: bytes, queries: list[str], label: str):
    commit = "a" * 40
    path = "fixture.md"
    oid = hashlib.sha1(("blob " + str(len(source)) + chr(0)).encode() + source).hexdigest()
    grant = DocumentGrant("m05fixture", commit, ((path, oid),))
    reader = lambda g, p: pinned_document_from_bytes(g, p, oid, source)
    calls = 0
    def running():
        nonlocal calls
        calls += 1
        return True
    projection = document_result(grant, {"path":path,"commit":commit,"find_many":queries}, reader, running)
    return projection, calls, oid

if __name__ == "__main__":
    # ASCII fixture: excerpt crosses the canonical 16 KiB page boundary.
    line2 = "x" * 16341 + "z" * 59 + " " + "BLOCK_LATE"
    source = ("0123456789\n" + line2 + "\n" + "FINAL PASS_FIXTURE" + "\n").encode("utf-8")
    assert len(source) == 16442, len(source)
    projection, calls, oid = make_projection(source, ["BLOCK_LATE", "PASS_FIXTURE", "ABSENT"], "ascii")
    assert projection["source_bytes"] == 16442
    assert projection["segment_count"] == 2
    assert projection["searches"][0]["matches"][0]["line"] == 2
    assert projection["searches"][0]["matches"][0]["column"] == 16402
    assert projection["searches"][0]["matches"][0]["start_byte"] == 16352
    assert projection["searches"][0]["matches"][0]["end_byte"] == 16422
    assert projection["searches"][0]["matches"][0]["pages"] == [0, 1]
    assert projection["searches"][1]["matches"][0]["line"] == 3
    assert projection["searches"][1]["matches"][0]["start_byte"] == 16423
    assert projection["searches"][1]["matches"][0]["end_byte"] == 16441
    assert projection["searches"][1]["matches"][0]["pages"] == [1]
    assert projection["searches"][2]["matching_lines"] == 0
    assert calls == 6, calls

    # Legacy single-find response is deliberately distinct and has no searches list.
    commit = "a" * 40
    path = "fixture.md"
    legacy_oid = hashlib.sha1(("blob " + str(len(source)) + chr(0)).encode() + source).hexdigest()
    grant = DocumentGrant("m05fixture", commit, ((path, legacy_oid),))
    reader = lambda g, p: pinned_document_from_bytes(g, p, legacy_oid, source)
    legacy = document_result(grant, {"path":path,"commit":commit,"find":"BLOCK_LATE"}, reader, lambda:True)
    assert "search" in legacy and "searches" not in legacy

    # Duplicate find_many requests are refused before any reader call.
    reads = 0
    def forbidden_reader(g,p):
        global reads
        reads += 1
        return pinned_document_from_bytes(g,p,legacy_oid,source)
    try:
        document_result(grant, {"path":path,"commit":commit,"find_many":["BLOCK_LATE","BLOCK_LATE"]}, forbidden_reader, lambda:True)
        raise AssertionError("duplicate queries unexpectedly accepted")
    except Refusal as exc:
        assert str(exc) == "DOCUMENT_REQUEST_INVALID"
    assert reads == 0

    Path("projection.json").write_text(json.dumps(projection, ensure_ascii=False), encoding="utf-8")
    Path("legacy-find.json").write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({
        "result":"PASS_M04_PRODUCER_SOURCE_SLICE",
        "source_bytes":len(source),"source_blob":oid,"source_sha256":digest(source),
        "segment_count":projection["segment_count"],"reader_running_checks":calls,
        "queries":[{"query":q["query"],"matching_lines":q["matching_lines"],"shown":q["shown"],"omitted":q["omitted"],"first_hit":q["matches"][0] if q["matches"] else None} for q in projection["searches"]],
        "legacy_find_shape":"search_only",
        "duplicate_find_many":"DOCUMENT_REQUEST_INVALID",
        "duplicate_reader_calls":reads
    },ensure_ascii=False,indent=2))
