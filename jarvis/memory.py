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
        # The repository is a local synthetic fixture, not arbitrary untrusted .git config.
        raw=(self.gitdir/"config").read_text(errors="replace").lower()
        if "partialclone" in raw or "promisor" in raw or "[include" in raw:
            raise Refusal("EXTERNAL_GIT_CONFIG_REFUSED")
    def _git(self,*args,limit=MAX_BYTES+4096):
        env={"PATH":os.defpath,"LANG":"C","LC_ALL":"C","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","GIT_NO_REPLACE_OBJECTS":"1","GIT_TERMINAL_PROMPT":"0","GIT_NO_LAZY_FETCH":"1"}
        try:
            p=subprocess.run(["git","--no-replace-objects","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","--git-dir="+str(self.gitdir),*args],capture_output=True,env=env,timeout=5,check=True)
        except (OSError,subprocess.SubprocessError) as exc:
            raise Refusal("GIT_READ_FAILED") from exc
        if len(p.stdout)>limit:
            raise Refusal("GIT_OUTPUT_LIMIT")
        return p.stdout
    def head(self):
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
        if oid != dict(grant.sources)[path]:
            raise Refusal("DOCUMENT_BLOB_MISMATCH")
        try:
            data.decode("utf-8")
        except UnicodeError as exc:
            raise Refusal("DOCUMENT_NOT_UTF8") from exc
        segments = []
        start = 0
        while start < len(data):
            end = min(start + 16384, len(data))
            while end < len(data) and data[end] & 0xC0 == 0x80:
                end -= 1
            segments.append(TextSegment(start, end, data[start:end].decode("utf-8")))
            start = end
        if self.head() != grant.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")
        return PinnedDocument(self.project, grant.commit, path, oid,
                              digest(data), len(data), tuple(segments))

    def snapshot(self):
        head=self.head()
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
