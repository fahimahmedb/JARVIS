"""Read immutable synthetic Git objects; no writes, fetches or task admission."""
from __future__ import annotations
import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from .core import SAFE_NAME, OPS, CAPS, MAX_BYTES, Refusal, digest
from .model import strict_json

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


@dataclass(frozen=True)
class SourceTask:
    spec: dict
    blob: str
    data: bytes

@dataclass(frozen=True)
class Snapshot:
    project: str
    commit: str
    manifest_blob: str
    tasks: tuple[SourceTask,...]

class GitMemory:
    def __init__(self,workspace:Path,repo_name:str,expected_project:str):
        if not SAFE_NAME.fullmatch(repo_name) or not SAFE_NAME.fullmatch(expected_project):
            raise Refusal("INVALID_MEMORY_SCOPE")
        root=Path(workspace)
        repo=root/repo_name
        gitdir=repo/".git"
        if root.is_symlink() or repo.is_symlink() or gitdir.is_symlink() or not gitdir.is_dir() or repo.resolve().parent!=root.resolve():
            raise Refusal("REPOSITORY_NOT_ADMITTED")
        if (gitdir/"objects/info/alternates").exists() or any((gitdir/"objects/pack").glob("*.promisor")):
            raise Refusal("EXTERNAL_OBJECT_STORE_REFUSED")
        self.gitdir=gitdir.resolve()
        self.project=expected_project
        # Immutable object-database reads are content-addressed and may be reused
        # within this reader's lifetime; mutable refs are never cached.
        self._objects={}
        # The repository is a local synthetic fixture, not arbitrary untrusted .git config.
        raw=(self.gitdir/"config").read_text(errors="replace").lower()
        if "partialclone" in raw or "promisor" in raw or "[include" in raw:
            raise Refusal("EXTERNAL_GIT_CONFIG_REFUSED")
    def _git(self,*args,limit=MAX_BYTES+4096):
        cacheable=args and args[0] in {"ls-tree","cat-file"}
        key=(args,limit)
        if cacheable and key in self._objects:
            return self._objects[key]
        env={"PATH":os.defpath,"LANG":"C","LC_ALL":"C","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_NO_REPLACE_OBJECTS":"1","GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1"}
        try:
            p=subprocess.run(["git","--no-replace-objects","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","--git-dir="+str(self.gitdir),*args],capture_output=True,env=env,timeout=5,check=True)
        except (OSError,subprocess.SubprocessError) as exc:
            raise Refusal("GIT_READ_FAILED") from exc
        if len(p.stdout)>limit:
            raise Refusal("GIT_OUTPUT_LIMIT")
        if cacheable and len(self._objects)<4096:
            self._objects[key]=p.stdout
        return p.stdout
    def head(self):
        ref=self.gitdir/"refs"/"heads"/"main"
        try:
            if not ref.is_symlink() and ref.is_file():
                raw=ref.read_bytes()
                if len(raw)==41 and raw.endswith(b"\n"):
                    candidate=raw[:-1].decode("ascii")
                    if HEX40.fullmatch(candidate):
                        return candidate
        except (OSError,UnicodeError):
            pass
        sha=self._git("rev-parse","--verify","refs/heads/main^{commit}",limit=100).decode().strip()
        if not HEX40.fullmatch(sha):
            raise Refusal("GIT_SHA1_REQUIRED")
        return sha
    def assert_current(self,snapshot):
        if snapshot.project!=self.project or self.head()!=snapshot.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")
    def _blob(self,commit,name,limit,*,nested=False):
        if not HEX40.fullmatch(commit) or not (_document_path(name) if nested else SAFE_NAME.fullmatch(name)):
            raise Refusal("INVALID_OBJECT_PATH")
        raw=self._git("ls-tree","-z",commit,"--",name,limit=4096)
        entries=raw.split(b"\0")
        if len(entries)!=2 or entries[-1]!=b"":
            raise Refusal("MISSING_OR_AMBIGUOUS_BLOB")
        meta,actual=entries[0].split(b"\t",1)
        mode,kind,oid=meta.decode().split()
        if actual.decode()!=name or mode not in {"100644","100755"} or kind!="blob" or not HEX40.fullmatch(oid):
            raise Refusal("NON_REGULAR_GIT_BLOB")
        n=int(self._git("cat-file","-s",oid,limit=100))
        if not 0<=n<=limit:
            raise Refusal("GIT_BLOB_TOO_LARGE")
        data=self._git("cat-file","blob",oid,limit=limit)
        check=hashlib.sha1(("blob "+str(len(data))+"\0").encode()+data).hexdigest()
        if len(data)!=n or check!=oid:
            raise Refusal("GIT_OBJECT_IDENTITY_MISMATCH")
        return oid,data
    def read_document(self, grant: DocumentGrant, path: str) -> PinnedDocument:
        """Read a controller-granted text blob in a trusted synthetic repository."""
        if type(grant) is not DocumentGrant or grant.project != self.project:
            raise Refusal("DOCUMENT_PROJECT_NOT_GRANTED")
        if not _document_path(path) or path not in dict(grant.sources):
            raise Refusal("DOCUMENT_PATH_NOT_GRANTED")
        if self.head() != grant.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")
        oid, data = self._blob(grant.commit, path, MAX_BYTES, nested=True)
        doc=pinned_document_from_bytes(grant,path,oid,data)
        if self.head() != grant.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")
        return doc

    def snapshot(self, *, expected_commit: str | None = None):
        head=self.head()
        # Never inspect content from a revision the caller did not request.
        if expected_commit is not None and head!=expected_commit:
            raise Refusal("SOURCE_SCOPE_OR_HEAD_MISMATCH")
        manifest,raw=self._blob(head,"jarvis.json",65536)
        value=strict_json(raw)
        if not isinstance(value,dict) or set(value)!={"project","tasks"} or value["project"]!=self.project or not isinstance(value["tasks"],list) or len(value["tasks"])>20:
            raise Refusal("INVALID_PROJECT_MANIFEST")
        seen=set()
        tasks=[]
        for t in value["tasks"]:
            if not isinstance(t,dict) or set(t)!=FIELDS:
                raise Refusal("INVALID_TASK_CONTRACT")
            if not isinstance(t["op"],str) or t["op"] not in OPS or not isinstance(t["capability"],str) or t["capability"] not in CAPS or not isinstance(t["name"],str) or not SAFE_NAME.fullmatch(t["name"]) or t["name"]=="jarvis.json" or not isinstance(t["source_sha"],str) or not HEX64.fullmatch(t["source_sha"]) or not isinstance(t["label"],str) or len(t["label"].encode())>512 or type(t["priority"]) is not int or not -1000<=t["priority"]<=1000:
                raise Refusal("INVALID_TASK_CONTRACT")
            if t["op"]=="sha256":
                if not isinstance(t["expected"],str) or not HEX64.fullmatch(t["expected"]):
                    raise Refusal("INVALID_EXPECTED_HASH")
            elif type(t["expected"]) is not int or t["expected"]<0:
                raise Refusal("INVALID_EXPECTED_COUNT")
            ident=(t["op"],t["name"],t["source_sha"])
            if ident in seen:
                raise Refusal("DUPLICATE_TASK_CONTRACT")
            seen.add(ident)
            oid,data=self._blob(head,t["name"],MAX_BYTES)
            if digest(data)!=t["source_sha"]:
                raise Refusal("CANONICAL_SOURCE_HASH_MISMATCH")
            tasks.append(SourceTask(dict(t),oid,data))
        result=Snapshot(self.project,head,manifest,tuple(tasks))
        self.assert_current(result)
        return result
