#!/usr/bin/env python3
"""Noninteractive, synthetic L06 service wake; no install, model or external transport."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

FIXTURE=json.loads("{\"repository\":\"fixture/l06-advice\",\"owner\":\"fixture-owner\",\"recipient\":\"fixture-recipient\",\"files\":[{\"path\":\"MANDAT.md\",\"blob_oid\":\"1e0d98b7e470a7913527a55b3fcb9448a62c85f8\",\"sha256\":\"9018b92cfa604400130bd8da9f1dc6817a6fac3ef48b904ef85fd504f81ba6c0\",\"terms\":[\"qualification\",\"outils\"]},{\"path\":\"ROADMAP.md\",\"blob_oid\":\"0ff4965183afc2ca2d2cb5211e5497af3f2d1856\",\"sha256\":\"8b8d2fe711f61a34eee9264a8778330fd576a2fe6acafc92b84b63a02476d0c5\",\"terms\":[\"L06\",\"qualification\"]},{\"path\":\"ETAT.md\",\"blob_oid\":\"f42bc3a3cb4d5f1493bafd4fe24a5100fa568b5f\",\"sha256\":\"0812d7d36abc2deb6234c98e2d43e2f06f8dd37e6ed5e46d6fd527e2f40935cf\",\"terms\":[\"L06\",\"qualification\"]},{\"path\":\"docs/oracle/reuse/CAPABILITES.md\",\"blob_oid\":\"2e5ec8892da794bb149b22618406407683284c1a\",\"sha256\":\"bcd7924283dc8c6ac9d2f010728556a7840151d7b861c7b3f1ff6525410ad849\",\"terms\":[\"qualification\",\"outils\"]},{\"path\":\"docs/lot-06/03_SFD.md\",\"blob_oid\":\"14f1996b77b5bad8718eb6a8fd0a5026b6ca10cc\",\"sha256\":\"64c010cfe43466b8252b3d8cc7acc06330c3f52c23d225f632b40fd212440401\",\"terms\":[\"L06A\",\"L06B\",\"ToolBroker\",\"task.verify\"]},{\"path\":\"evidence/lot-06/DELIVERY.md\",\"blob_oid\":\"3be0ac63ba01e705a18cd8172add369105d9a5b4\",\"sha256\":\"ca57db1c6a25e5fa7865e25ea4f27c9bc603bc99601a0c3fa15df3a8dd20d3a4\",\"terms\":[\"L06A\",\"L06B\",\"qualification L11\"]},{\"path\":\"evidence/lot-06/tests-focused.log\",\"blob_oid\":\"28452f5be3f28dc07ae9c6f82a270748905bab8f\",\"sha256\":\"a984391b181fbb4abac7001e4cc21bc22b662eb8696d551a0d6e25092199b193\",\"terms\":[\"test_grants_and_schema\",\"test_syntax_does_not_execute\",\"Ran 5 tests\",\"OK\"]}]}")
PROFILE="JARVIS-M01-DETACHED-ADVICE-DEV/1"
LIMIT=661023


class Refused(RuntimeError):
    pass


def require(ok,why):
    if not ok:
        raise Refused(why)


def private_path(p,*,directory=False):
    require(p.is_absolute() and p==p.resolve(strict=True),"PATH_NOT_CANONICAL")
    s=p.lstat()
    kind=stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink==1
    require(kind and s.st_uid==os.geteuid() and not (s.st_mode&0o077),"PRIVATE_STATE_REQUIRED")
    return s


def config(root,expected):
    require(type(expected) is str and re.fullmatch("[0-9a-f]{64}",expected),"CONFIG_PIN_REQUIRED")
    private_path(root,directory=True)
    file=root/"worker-input"
    s=private_path(file)
    require(0<s.st_size<=32768,"CONFIG_SIZE_INVALID")
    with os.fdopen(os.open(file,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        opened=os.fstat(f.fileno())
        require((opened.st_dev,opened.st_ino)==(s.st_dev,s.st_ino),"CONFIG_REPLACED")
        raw=f.read(32769)
    require(hashlib.sha256(raw).hexdigest()==expected,"CONFIG_PIN_MISMATCH")
    cfg=json.loads(raw)
    require(type(cfg) is dict and cfg.keys()=={"schema","db_identity","request","producer_key_sha256"}
            and cfg["schema"]==PROFILE,"DEV_CONFIG_REQUIRED")
    req=cfg["request"]
    require(type(req) is dict and all(req.get(k)==v for k,v in FIXTURE.items()),"FIXTURE_SCOPE_MISMATCH")
    return cfg


def wake(root,expected):
    from dev.m01.document_ed25519 import make_verifier
    from dev.m04.git_document_fixture import make_local_git_adapter,make_local_git_size_inspector,make_local_git_exact_loader
    from jarvis.authorized_advice_wake import AdviceWake
    from jarvis.authorized_documents import AuthorizedDocuments,DocumentSizePolicy
    from jarvis.daemon import serve
    from jarvis.supervisor import Supervisor

    cfg=config(root,expected)
    require(not any(os.path.lexists(root/p) for p in ("keys","read-wire","recipient.public.pem","owner.approval")),
            "WORKER_MUST_NOT_HAVE_RECIPIENT_AUTHORITY")
    mirror=root/"mirror.git"
    private_path(root/"fixtures",directory=True)
    database=root/"native.db"
    s=private_path(database)
    require(cfg["db_identity"]==[s.st_dev,s.st_ino],"DATABASE_PIN_MISMATCH")
    owner=make_verifier(root/"owner.public.pem")
    require(owner.public_key_sha256==cfg["producer_key_sha256"],"PRODUCER_KEY_MISMATCH")
    req=cfg["request"]
    def authorized_mirror():
        # This is only reached from the existing M03 admission/lease callbacks.
        # An expired queued grant can be classified even with no mirror present.
        private_path(mirror,directory=True)
        return mirror
    def adapter(bound,running):
        require(bound==req,"REQUEST_SCOPE_CHANGED")
        return make_local_git_adapter(authorized_mirror(),req["repository"],req["commit"],running,bare=True,max_file_bytes=LIMIT)
    def exact(bound):
        require(bound==req,"REQUEST_SCOPE_CHANGED")
        return make_local_git_exact_loader(authorized_mirror(),req["commit"],bare=True,max_file_bytes=LIMIT)
    stage=AdviceWake(checkpoint_dir=root,reader_factory=adapter,load_exact=exact,
         maximum=LIMIT,count_only_if_basis_missing=True)
    inspector=None
    def sz(path,blob):
        nonlocal inspector
        if inspector is None:
            inspector=make_local_git_size_inspector(authorized_mirror(),req["repository"],req["commit"],bare=True)
        return inspector(path,blob)
    controller=AuthorizedDocuments(project="JARVIS",request=req,audience="jarvis-document-dev:worker-1",
        db_path=database,db_identity=(s.st_dev,s.st_ino),service_uid=os.geteuid(),
        trusted_owner_verify=owner,trusted_recipient_verify=lambda *_:False,
        reader_factory=stage.reader_factory,size_policy=DocumentSizePolicy(sz,max_file_bytes=LIMIT))

    class NoLegacyCatalog:
        project="irrelevant-fixture"
        def snapshot(self):
            raise Refused("LEGACY_CATALOG_NOT_ALLOWED")

    observed=[]
    def step(store):
        result=stage.cycle(Supervisor(store,[NoLegacyCatalog()]),controller)
        observed.append(result["companion"])
        return result

    report=serve(database,root/"fixtures",.1,1,1,step=step)
    return dict({x:report[x] for x in ("phase","reason","wake","verified","blocked","last_result")},
                companions=observed,recipient_authority_present=False,is_non_admin=True)


def main():
    os.umask(0o077)
    try:
        require(len(sys.argv)==3 and os.geteuid()>0 and sys.flags.isolated and sys.flags.no_site
            and sys.flags.dont_write_bytecode and os.getpid()==os.getpgrp()
            and not any(os.isatty(fd) for fd in (0,1,2)),"DETACHED_NONADMIN_DEV_PROCESS_REQUIRED")
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        print(json.dumps(wake(Path(sys.argv[1]),sys.argv[2]),sort_keys=True))
    except (OSError,ValueError,RuntimeError) as error:
        print(json.dumps({"status":"DEV_WAKE_REFUSED","reason":str(error) if isinstance(error,Refused) else "NATIVE_OR_IO"}))
        return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
