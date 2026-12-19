"""Local Git fixture loader. Use only a disposable synthetic checkout selected by the tester."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

from jarvis.authorized_document_reader import BoundedDocumentAdapter, MAX_FILE, check_file_limit, hexof, need, path_ok
from jarvis.core import Refusal


def _local_source(repo_path, commit, bare):
    root=Path(repo_path).resolve(strict=True)
    metadata=root if bare is True else root/".git"
    need(type(bare) is bool and root.is_dir() and metadata.is_dir()
         and not metadata.is_symlink() and hexof(commit,40))
    objects=metadata/"objects"
    need(objects.is_dir() and not objects.is_symlink())
    for locator in ("objects/info/alternates","objects/info/http-alternates","commondir"):
        item=metadata/locator
        need(not item.exists() and not item.is_symlink())
    git="/usr/bin/git"
    env=dict(PATH="/usr/bin:/bin",LANG="C.UTF-8",HOME=str(root),GIT_CONFIG_NOSYSTEM="1",
             GIT_CONFIG_GLOBAL=os.devnull,GIT_TERMINAL_PROMPT="0",GIT_NO_REPLACE_OBJECTS="1",
             GIT_NO_LAZY_FETCH="1",GIT_OPTIONAL_LOCKS="0",GIT_PROTOCOL_FROM_USER="0",GIT_ALLOW_PROTOCOL="")
    git_flags=[git,"--no-replace-objects","--literal-pathspecs","--git-dir="+str(metadata)]

    def get(*args):
        try:
            return subprocess.check_output([*git_flags,*args],
                env=env,stderr=subprocess.DEVNULL,timeout=6)
        except (OSError,subprocess.SubprocessError):
            raise Refusal("M04_BOUND_GIT_FIXTURE_REFUSED") from None

    need(get("rev-parse","--is-bare-repository").strip()==(b"true" if bare else b"false")
         and get("rev-parse","--verify",commit+"^{commit}").strip().decode("ascii")==commit)

    def size_exact(path, blob):
        need(path_ok(path) and hexof(blob,40))
        assignment=get("ls-tree","-z","--full-tree",commit,"--",path)
        need(assignment.endswith(b"\x00") and assignment.count(b"\x00")==1)
        fields, encoded_name=assignment[:-1].split(b"\t",1)
        mode,kind,oid=fields.split(b" ",2)
        need(encoded_name==path.encode("utf-8") and mode in (b"100644",b"100755")
             and kind==b"blob" and oid==blob.encode("ascii"))
        size=int(get("cat-file","-s",blob))
        need(size>0)
        return size

    return get,size_exact


def make_local_git_size_inspector(repo_path, declared_repository, commit, *, bare=False):
    """Object metadata after exact commit/path binding; reads no document body."""
    need(type(declared_repository) is str and bool(declared_repository))
    return _local_source(repo_path,commit,bare)[1]


def make_local_git_exact_loader(repo_path, commit, *, bare=False, max_file_bytes=MAX_FILE):
    """DEV only: immutable commit/path loader; does not decide admission."""
    max_file_bytes=check_file_limit(max_file_bytes)
    get,size_exact=_local_source(repo_path,commit,bare)

    def load_exact(path,blob):
        size=size_exact(path,blob)
        need(size<=max_file_bytes)
        raw=get("cat-file","blob",blob)
        need(len(raw)==size)
        return raw

    return load_exact


def make_local_git_adapter(repo_path, declared_repository, commit, is_running, *, bare=False, max_file_bytes=MAX_FILE):
    load_exact=make_local_git_exact_loader(repo_path,commit,bare=bare,max_file_bytes=max_file_bytes)
    return BoundedDocumentAdapter(load_exact,is_running,repo_scope=(declared_repository,commit),
                                  max_file_bytes=max_file_bytes)
