"""M04 object reader: explicit GitHub Git Data GETs, no clone, write or fallback.

The controller owns the transport and grant. This code cannot establish that the
credential is read-only or admit real-project access. No credential is discovered,
created, persisted or exposed to the native model.
"""
from __future__ import annotations

import base64
import hashlib
import os
import re
import selectors
import stat
import struct
import subprocess
import sys
import time
import threading
from collections import OrderedDict
from types import MappingProxyType
from pathlib import Path
from .core import Refusal, MAX_BYTES
from .model import strict_json
from .memory import DocumentGrant, HEX40, _document_path, pinned_document_from_bytes

REPO=re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z")
MAX_TREE_ENTRIES=4096
MAX_TREE_DEPTH=16
MAX_RESPONSE_BYTES=2*1024*1024
# Per-controller, non-persistent cache of content-addressed tree metadata only.
MAX_CACHED_TREES=16
MAX_CACHED_TREE_ENTRIES=4096
MAX_CACHED_TREE_BYTES=1024*1024
MODES={"040000":"tree","100644":"blob","100755":"blob","120000":"blob","160000":"commit"}

def _repo_valid(repo):
    return isinstance(repo,str) and REPO.fullmatch(repo) and repo.split("/")[1] not in {".",".."}

def _sha(value):
    return isinstance(value,str) and HEX40.fullmatch(value) is not None


_ELF_MAX_PROGRAM_HEADERS = 4096
_ELF_MAX_INTERPRETER_BYTES = 4096
_ELF_MAX_INTERPRETER_DEPTH = 4


def _pread_exact(fd, size, offset):
    if (type(size) is not int or type(offset) is not int
            or size < 0 or offset < 0):
        raise ValueError("invalid ELF read span")
    data = os.pread(fd, size, offset)
    if len(data) != size:
        raise ValueError("short ELF read")
    return data


def _elf_interpreter(fd, file_size):
    """Return the single bounded ELF PT_INTERP path, or None for a static ELF."""
    ident = _pread_exact(fd, 16, 0)
    if ident[:4] != b"\x7fELF" or ident[6] != 1:
        raise ValueError("unsupported executable format")
    elf_class, elf_data = ident[4], ident[5]
    if elf_class not in (1, 2) or elf_data not in (1, 2):
        raise ValueError("unsupported ELF class or byte order")
    endian = "<" if elf_data == 1 else ">"

    if elf_class == 2:
        ehsize, phsize = 64, 56
        header = _pread_exact(fd, ehsize, 0)
        e_type = struct.unpack_from(endian + "H", header, 16)[0]
        e_version = struct.unpack_from(endian + "I", header, 20)[0]
        phoff = struct.unpack_from(endian + "Q", header, 32)[0]
        got_ehsize, phentsize, phnum = struct.unpack_from(endian + "HHH", header, 52)
    else:
        ehsize, phsize = 52, 32
        header = _pread_exact(fd, ehsize, 0)
        e_type = struct.unpack_from(endian + "H", header, 16)[0]
        e_version = struct.unpack_from(endian + "I", header, 20)[0]
        phoff = struct.unpack_from(endian + "I", header, 28)[0]
        got_ehsize, phentsize, phnum = struct.unpack_from(endian + "HHH", header, 40)

    if (e_type not in (2, 3) or e_version != 1
            or got_ehsize != ehsize or phentsize != phsize):
        raise ValueError("invalid ELF header")
    if phnum == 0 or phnum == 0xffff or phnum > _ELF_MAX_PROGRAM_HEADERS:
        raise ValueError("unsupported ELF program-header count")
    table_size = phentsize * phnum
    if (phoff < ehsize or phoff > file_size
            or table_size > file_size - phoff):
        raise ValueError("invalid ELF program-header span")
    table = _pread_exact(fd, table_size, phoff)

    interpreter = None
    for index in range(phnum):
        offset = index * phentsize
        p_type = struct.unpack_from(endian + "I", table, offset)[0]
        if p_type != 3:  # PT_INTERP
            continue
        if elf_class == 2:
            p_offset = struct.unpack_from(endian + "Q", table, offset + 8)[0]
            p_filesz = struct.unpack_from(endian + "Q", table, offset + 32)[0]
        else:
            p_offset = struct.unpack_from(endian + "I", table, offset + 4)[0]
            p_filesz = struct.unpack_from(endian + "I", table, offset + 16)[0]
        if (not 2 <= p_filesz <= _ELF_MAX_INTERPRETER_BYTES
                or p_offset > file_size or p_filesz > file_size - p_offset):
            raise ValueError("invalid ELF PT_INTERP span")
        raw = _pread_exact(fd, p_filesz, p_offset)
        terminator = raw.find(b"\0")
        if terminator < 1 or any(raw[terminator:]):
            raise ValueError("invalid ELF PT_INTERP string")
        path = os.fsdecode(raw[:terminator])
        if not Path(path).is_absolute() or interpreter is not None:
            raise ValueError("invalid or duplicate ELF PT_INTERP")
        interpreter = path
    return interpreter


def _trusted_executable(exe, _seen=None, _depth=0):
    """Resolve a trusted Linux ELF executable and every PT_INTERP loader."""
    try:
        if (not sys.platform.startswith("linux") or not hasattr(os, "pread")
                or not hasattr(os, "O_NOFOLLOW") or not exe.is_absolute()
                or _depth > _ELF_MAX_INTERPRETER_DEPTH):
            return None
        seen = set() if _seen is None else _seen
        trusted_uids = {0, os.getuid()}
        resolved = Path("/")
        root_stat = resolved.stat()
        if (not stat.S_ISDIR(root_stat.st_mode) or root_stat.st_uid not in trusted_uids
                or root_stat.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
            return None
        pending = list(exe.parts[1:])
        symlink_count = 0
        while pending:
            part = pending.pop(0)
            if part in {"", "."}:
                continue
            if part == "..":
                resolved = resolved.parent
                continue
            candidate = resolved / part
            s = candidate.lstat()
            if stat.S_ISLNK(s.st_mode):
                if s.st_uid not in trusted_uids:
                    return None
                symlink_count += 1
                if symlink_count > 40:
                    return None
                target = Path(os.readlink(candidate))
                if target.is_absolute():
                    resolved = Path("/")
                    pending = list(target.parts[1:]) + pending
                else:
                    pending = list(target.parts) + pending
                continue
            if pending:
                if (not stat.S_ISDIR(s.st_mode) or s.st_uid not in trusted_uids
                        or ((s.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
                            and not (s.st_mode & stat.S_ISVTX))):
                    return None
                resolved = candidate
                continue
            if (not stat.S_ISREG(s.st_mode) or not os.access(candidate, os.X_OK)
                    or s.st_uid not in trusted_uids
                    or s.st_mode & (stat.S_IWGRP | stat.S_IWOTH | stat.S_ISUID | stat.S_ISGID)):
                return None

            identity = (s.st_dev, s.st_ino)
            if identity in seen:
                return None
            flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | os.O_NOFOLLOW
            fd = os.open(candidate, flags)
            try:
                opened = os.fstat(fd)
                if ((opened.st_dev, opened.st_ino) != identity
                        or not stat.S_ISREG(opened.st_mode)
                        or opened.st_uid not in trusted_uids
                        or opened.st_mode & (stat.S_IWGRP | stat.S_IWOTH
                                             | stat.S_ISUID | stat.S_ISGID)):
                    return None
                interpreter = _elf_interpreter(fd, opened.st_size)
            finally:
                os.close(fd)

            seen.add(identity)
            if (interpreter is not None
                    and _trusted_executable(Path(interpreter), seen, _depth + 1) is None):
                return None
            return candidate
        return None
    except (OSError, RuntimeError, ValueError, struct.error):
        return None
class GitHubDocumentReader:
    """Controller-injected GET transport; scope is fixed to one repository and main."""
    def __init__(self,repo,project,get_json,*,cache_verified_trees=False):
        if (not _repo_valid(repo) or not isinstance(project,str) or not callable(get_json)
                or type(cache_verified_trees) is not bool):
            raise Refusal("GITHUB_READER_SCOPE")
        self.repo,self.project,self._get=repo,project,get_json
        self._cache_verified_trees=cache_verified_trees
        self._tree_cache=OrderedDict()
        self._tree_lock=threading.Lock()
        self._cached_entries=self._cached_bytes=0

    def _object(self,suffix):
        obj=self._get("repos/"+self.repo+"/git/"+suffix)
        if type(obj) is not dict:
            raise Refusal("GITHUB_OBJECT_INVALID")
        return obj

    def head(self):
        ref=self._object("ref/heads/main")
        obj=ref.get("object")
        if (ref.get("ref")!="refs/heads/main" or type(obj) is not dict
                or obj.get("type")!="commit" or not _sha(obj.get("sha"))):
            raise Refusal("GITHUB_REF_INVALID")
        return obj["sha"]

    def _tree(self,oid):
        if not _sha(oid):
            raise Refusal("GITHUB_TREE_INVALID")
        if self._cache_verified_trees:
            with self._tree_lock:
                cached=self._tree_cache.get(oid)
                if cached is not None:
                    return cached[0]
        obj=self._object("trees/"+oid)
        entries=obj.get("tree")
        if (obj.get("sha")!=oid or obj.get("truncated") is not False
                or type(entries) is not list or len(entries)>MAX_TREE_ENTRIES):
            raise Refusal("GITHUB_TREE_INVALID")
        result={}
        raw=[]
        for e in entries:
            if type(e) is not dict:
                raise Refusal("GITHUB_TREE_INVALID")
            name,mode,kind,sha=e.get("path"),e.get("mode"),e.get("type"),e.get("sha")
            if (not isinstance(name,str) or not name or name in {".",".."}
                    or "/" in name or chr(0) in name or name in result
                    or not isinstance(mode,str) or mode not in MODES
                    or kind!=MODES[mode] or not _sha(sha)):
                raise Refusal("GITHUB_TREE_INVALID")
            try:
                encoded=name.encode("utf-8")
            except UnicodeError as exc:
                raise Refusal("GITHUB_TREE_INVALID") from exc
            key=encoded+(b"/" if kind=="tree" else b"")
            part=mode.lstrip("0").encode()+b" "+encoded+bytes([0])+bytes.fromhex(sha)
            raw.append((key,part))
            result[name]=e
        data=b"".join(part for _,part in sorted(raw))
        actual=hashlib.sha1(("tree "+str(len(data))+chr(0)).encode()+data).hexdigest()
        if actual!=oid:
            raise Refusal("GITHUB_TREE_IDENTITY_MISMATCH")
        if not self._cache_verified_trees:
            return result
        # Only the name, mode, type and object id are tree-hash bound. Size is
        # untrusted metadata; the unchanged blob size and hash checks still apply.
        frozen=MappingProxyType({name:MappingProxyType({
            "mode":e["mode"],"type":e["type"],"sha":e["sha"],
            "size":e.get("size") if (type(e.get("size")) is int
                                      and 0<=e["size"]<=MAX_BYTES) else None,
        }) for name,e in result.items()})
        count,nbytes=len(frozen),len(data)
        if count<=MAX_CACHED_TREE_ENTRIES and nbytes<=MAX_CACHED_TREE_BYTES:
            with self._tree_lock:
                if oid not in self._tree_cache:
                    while self._tree_cache and (len(self._tree_cache)>=MAX_CACHED_TREES
                            or self._cached_entries+count>MAX_CACHED_TREE_ENTRIES
                            or self._cached_bytes+nbytes>MAX_CACHED_TREE_BYTES):
                        _,(_,n,b)=self._tree_cache.popitem(last=False)
                        self._cached_entries-=n
                        self._cached_bytes-=b
                    self._tree_cache[oid]=(frozen,count,nbytes)
                    self._cached_entries+=count
                    self._cached_bytes+=nbytes
        return frozen

    def _discard_size_metadata(self,oid,entries):
        # Size is not bound by the Git tree hash. On a size refusal, discard
        # only the observed cached mapping; a later explicit request may
        # fetch fresh metadata. No retry or budget reset in this request.
        if self._cache_verified_trees:
            with self._tree_lock:
                cached=self._tree_cache.get(oid)
                if cached is not None and cached[0] is entries:
                    _,count,nbytes=self._tree_cache.pop(oid)
                    self._cached_entries-=count
                    self._cached_bytes-=nbytes

    def read_document(self,grant: DocumentGrant,path: str):
        if (type(grant) is not DocumentGrant or grant.project!=self.project
                or not _document_path(path) or path not in dict(grant.sources)
                or len(path.split("/"))>MAX_TREE_DEPTH):
            raise Refusal("GITHUB_DOCUMENT_SCOPE")
        if self.head()!=grant.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")
        commit=self._object("commits/"+grant.commit)
        tree=commit.get("tree")
        if commit.get("sha")!=grant.commit or type(tree) is not dict or not _sha(tree.get("sha")):
            raise Refusal("GITHUB_COMMIT_INVALID")
        oid=tree["sha"]
        parts=path.split("/")
        for i,name in enumerate(parts):
            tree_oid=oid
            entries=self._tree(tree_oid)
            entry=entries.get(name)
            if entry is None:
                raise Refusal("GITHUB_DOCUMENT_MISSING")
            oid=entry["sha"]
            if i<len(parts)-1:
                if entry["mode"]!="040000" or entry["type"]!="tree":
                    raise Refusal("GITHUB_DOCUMENT_NONREGULAR")
            elif entry["mode"] not in {"100644","100755"} or entry["type"]!="blob":
                raise Refusal("GITHUB_DOCUMENT_NONREGULAR")
        size=entry.get("size")
        if oid!=dict(grant.sources)[path]:
            raise Refusal("DOCUMENT_BLOB_MISMATCH")
        if type(size) is not int or not 0<=size<=MAX_BYTES:
            self._discard_size_metadata(tree_oid,entries)
            raise Refusal("GIT_BLOB_TOO_LARGE")
        blob=self._object("blobs/"+oid)
        content=blob.get("content")
        if blob.get("sha")==oid and type(blob.get("size")) is int and blob["size"]!=size:
            self._discard_size_metadata(tree_oid,entries)
        if (blob.get("sha")!=oid or type(blob.get("size")) is not int
                or blob["size"]!=size or blob.get("encoding")!="base64"
                or not isinstance(content,str) or len(content)>MAX_RESPONSE_BYTES):
            raise Refusal("GITHUB_BLOB_INVALID")
        try:
            data=base64.b64decode(content.replace("\n","").replace("\r",""),validate=True)
        except (ValueError,UnicodeError) as exc:
            raise Refusal("GITHUB_BLOB_INVALID") from exc
        if len(data)!=size:
            self._discard_size_metadata(tree_oid,entries)
            raise Refusal("GITHUB_BLOB_INVALID")
        doc=pinned_document_from_bytes(grant,path,oid,data)
        if self.head()!=grant.commit:
            raise Refusal("CANONICAL_HEAD_DRIFT")
        return doc

class GhReadOnlyGet:
    """Explicit controller-side gh api adapter. No inherited auth or URL input.

    Requires a private scratch HOME/config, a trusted Linux ELF executable and its
    PT_INTERP chain (root/current UID owned, not group/world writable; sticky
    directories are allowed), an explicit
    token whose read-only scope is verified OUTSIDE this code, and an admitted network
    path. Does not expose a credential to tool arguments.
    """
    def __init__(self,repo,gh,home,token,*,max_calls,wall_seconds,timeout=12.0,is_running=None):
        if (not _repo_valid(repo) or not isinstance(token,str) or not token
                or len(token)>4096 or any(c.isspace() for c in token)
                or type(timeout) not in (int,float) or not 0<timeout<=30
                or type(max_calls) is not int or not 1<=max_calls<=128
                or type(wall_seconds) not in (int,float) or not 0<wall_seconds<=600
                or (is_running is not None and not callable(is_running))):
            raise Refusal("GH_CONTROLLER_CONFIG_INVALID")
        exe=Path(gh)
        root=Path(home)
        cfg=root/"gh"
        if not exe.is_absolute() or not exe.is_file() or not os.access(exe,os.X_OK):
            raise Refusal("GH_EXECUTABLE_UNAVAILABLE")
        trusted_exe = _trusted_executable(exe)
        if trusted_exe is None:
            raise Refusal("GH_EXECUTABLE_UNTRUSTED")
        for p in (root,cfg):
            if (not p.is_absolute() or p.is_symlink() or not p.is_dir()
                    or p.resolve()!=p):
                raise Refusal("GH_PRIVATE_HOME_REQUIRED")
            s=p.stat()
            if s.st_uid!=os.getuid() or stat.S_IMODE(s.st_mode)!=0o700:
                raise Refusal("GH_PRIVATE_HOME_REQUIRED")
        if any(cfg.iterdir()):
            raise Refusal("GH_CONFIG_NOT_EMPTY")
        # Execute the exact canonical path that passed the checks above.
        self._repo,self._gh,self._timeout=repo,str(trusted_exe),timeout
        # Optional only for the historical manual pilot. An admitted controller
        # must supply its real authority/STOP guard, not a model-provided flag.
        self._is_running=is_running
        self._revoked=threading.Event()
        self._budget_lock=threading.Lock()
        self._remaining=max_calls
        self._wall_deadline=time.monotonic()+wall_seconds
        self._env={"PATH":os.defpath,"HOME":str(root),"GH_CONFIG_DIR":str(cfg),
                   "GH_TOKEN":token,"GH_PROMPT_DISABLED":"1",
                   "GH_NO_UPDATE_NOTIFIER":"1","GH_NO_EXTENSION_UPDATE_NOTIFIER":"1",
                   "GIT_TERMINAL_PROMPT":"0","LANG":"C.UTF-8"}

    def _check_running(self):
        if self._is_running is None:
            return
        if self._revoked.is_set():
            raise Refusal("GH_CONTROLLER_REVOKED")
        try:
            allowed=self._is_running() is True
        except Exception:
            allowed=False
        if not allowed:
            self._revoked.set()
        if self._revoked.is_set():
            raise Refusal("GH_CONTROLLER_REVOKED")

    def __call__(self,endpoint):
        prefix="repos/"+self._repo+"/git/"
        if not isinstance(endpoint,str) or not endpoint.startswith(prefix):
            raise Refusal("GH_ENDPOINT_NOT_GRANTED")
        suffix=endpoint[len(prefix):]
        if suffix!="ref/heads/main" and not re.fullmatch(r"(?:commits|trees|blobs)/[0-9a-f]{40}",suffix):
            raise Refusal("GH_ENDPOINT_NOT_GRANTED")
        self._check_running()
        with self._budget_lock:
            now=time.monotonic()
            if self._remaining<=0 or now>=self._wall_deadline:
                raise Refusal("GH_CALL_BUDGET_EXHAUSTED")
            self._remaining-=1
            deadline=min(now+self._timeout,self._wall_deadline)
        args=[self._gh,"api","--hostname","github.com","--method","GET",
              "--header","Accept: application/vnd.github+json",
              "--header","X-GitHub-Api-Version: 2022-11-28",endpoint]
        out=bytearray()
        self._check_running()
        # The authority callback may consume the remaining GET/wall time.
        # Keep the reserved call charged; never spawn on an observed expiry.
        if time.monotonic()>=deadline:
            raise Refusal("GH_GET_TIMEOUT")
        try:
            p=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL,env=self._env)
        except OSError as exc:
            raise Refusal("GH_GET_FAILED") from exc
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout,selectors.EVENT_READ)
                while True:
                    self._check_running()
                    remain=deadline-time.monotonic()
                    if remain<=0:
                        raise Refusal("GH_GET_TIMEOUT")
                    interval=remain if self._is_running is None else min(remain,0.1)
                    if not sel.select(interval):
                        continue
                    self._check_running()
                    chunk=os.read(p.stdout.fileno(),min(65536,MAX_RESPONSE_BYTES+1-len(out)))
                    if not chunk:
                        break
                    out.extend(chunk)
                    if len(out)>MAX_RESPONSE_BYTES:
                        raise Refusal("GH_RESPONSE_LIMIT")
            while True:
                self._check_running()
                remain=deadline-time.monotonic()
                if remain<=0:
                    raise Refusal("GH_GET_TIMEOUT")
                try:
                    code=p.wait(timeout=remain if self._is_running is None else min(remain,0.1))
                    break
                except subprocess.TimeoutExpired:
                    if self._is_running is None:
                        raise
            self._check_running()
            if code!=0:
                raise Refusal("GH_GET_FAILED")
        except subprocess.TimeoutExpired as exc:
            raise Refusal("GH_GET_TIMEOUT") from exc
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=5)
            p.stdout.close()
        if time.monotonic()>=deadline:
            raise Refusal("GH_GET_TIMEOUT")
        try:
            obj=strict_json(out)
        except (Refusal,ValueError,UnicodeError) as exc:
            raise Refusal("GH_RESPONSE_INVALID") from exc
        if type(obj) is not dict:
            raise Refusal("GH_RESPONSE_INVALID")
        self._check_running()
        if time.monotonic()>=deadline:
            raise Refusal("GH_GET_TIMEOUT")
        return obj
