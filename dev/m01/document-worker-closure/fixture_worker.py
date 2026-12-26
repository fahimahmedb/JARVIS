#!/usr/bin/env python3
"""One-shot native JARVIS document worker for a staged, synthetic DEV fixture.

No installer, producer credentials, remote route, production configuration or
real project admission. Use -IBS in a trusted staged Python closure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys

CONFIG_KEYS={"schema","uid","database_device_inode","owner_key_sha256",
             "recipient_key_sha256","audience","request","max_file_bytes"}
HEX=re.compile("[0-9a-f]{64}")
FIXTURE_PROJECT="JARVIS"
FIXTURE_SCOPE={"owner":"fixture-owner","recipient":"fixture-recipient","repository":"fixture/jarvis-documents"}
FIXTURE_BYTES=(9306,9702,661023,13688,1219,559,565)
FIXTURE_QUERIES=(2,2,2,2,4,3,4)
SIZE_RESERVE=32*1024*1024


class InvalidConfig(RuntimeError):
    pass


def require(condition,reason):
    if not condition:
        raise InvalidConfig(reason)


def private_path(p,uid,*,directory=False):
    require(p.is_absolute() and p.resolve(strict=True)==p,"NONCANONICAL_PATH")
    s=p.lstat()
    kind=stat.S_ISDIR(s.st_mode) if directory else stat.S_ISREG(s.st_mode) and s.st_nlink==1
    require(kind and s.st_uid==uid and s.st_mode & 0o077==0,"PRIVATE_PATH_IDENTITY")
    return s


def unique_pairs(items):
    result={}
    for key,value in items:
        require(key not in result,"DUPLICATE_CONFIGURATION_KEY")
        result[key]=value
    return result


def read_config(path,expected):
    require(type(expected) is str and HEX.fullmatch(expected),"CONFIG_PIN_REQUIRED")
    signature=private_path(path,os.geteuid())
    require(0<signature.st_size<=32768,"CONFIG_SIZE")
    # Read a bounded snapshot of the same regular file checked above.
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC)
    with os.fdopen(fd,"rb") as f:
        opened=os.fstat(f.fileno())
        require((opened.st_dev,opened.st_ino)==(signature.st_dev,signature.st_ino)
                 and stat.S_ISREG(opened.st_mode),"CONFIG_REPLACED")
        raw=f.read(32769)
    require(hashlib.sha256(raw).hexdigest()==expected,"CONFIG_PIN_MISMATCH")
    cfg=json.loads(raw,object_pairs_hook=unique_pairs)
    require(type(cfg) is dict and cfg.keys()==CONFIG_KEYS and cfg["schema"]=="JARVIS-M01-DOC-WORKER-DEV/1"
            and cfg["uid"]==os.geteuid() and type(cfg["uid"]) is int and cfg["uid"]>0,
            "DEV_CONFIGURATION_REQUIRED")
    request=cfg["request"]
    require(type(request) is dict and all(request.get(k)==v for k,v in FIXTURE_SCOPE.items())
            and cfg["audience"]=="jarvis-document-dev:worker-1","SYNTHETIC_REQUEST_REQUIRED")
    documents=request.get("files")
    require(type(documents) is list and len(documents)==len(FIXTURE_BYTES),"SYNTHETIC_DOCUMENT_SET_REQUIRED")
    for i,(doc,n,queries) in enumerate(zip(documents,FIXTURE_BYTES,FIXTURE_QUERIES,strict=True)):
        start=b"alpha alpha\n"
        content=start+b"z"*(n-len(start)-1)+b"\n"
        oid=hashlib.sha1(b"blob "+str(n).encode()+b"\x00"+content).hexdigest()
        require(doc==dict(path=f"fixture-{i}.txt",blob_oid=oid,sha256=hashlib.sha256(content).hexdigest(),
                          terms=["alpha",*(f"not-found-{j}" for j in range(queries-1))]),
                "SYNTHETIC_DOCUMENT_SET_REQUIRED")
    return cfg


def controller(state,cfg):
    from dev.m01.document_ed25519 import make_verifier
    from dev.m04.git_document_fixture import make_local_git_adapter,make_local_git_size_inspector
    from jarvis.authorized_document_reader import check_file_limit
    from jarvis.authorized_documents import AuthorizedDocuments,DocumentSizePolicy
    uid=os.geteuid()
    db=state/"native.db"
    s=private_path(db,uid)
    require(type(cfg["database_device_inode"]) is list and
            [s.st_dev,s.st_ino]==cfg["database_device_inode"],"DATABASE_PIN_MISMATCH")
    private_path(state/"fixtures",uid,directory=True)
    mirror=state/"git-bare"
    private_path(mirror,uid,directory=True)
    if os.path.lexists(db.with_suffix(".scheduler.lock")):
        private_path(db.with_suffix(".scheduler.lock"),uid)
    require(shutil.disk_usage(state).free>=SIZE_RESERVE,"STATE_STORAGE_MARGIN_LOW")
    producer=make_verifier(state/"owner.public.pem")
    receiver=make_verifier(state/"recipient.public.pem")
    require(producer.public_key_sha256==cfg["owner_key_sha256"] and
            receiver.public_key_sha256==cfg["recipient_key_sha256"] and
            producer.public_key_sha256!=receiver.public_key_sha256,"TRUST_KEY_PIN_MISMATCH")
    req=cfg["request"]
    limit=check_file_limit(cfg["max_file_bytes"])
    inspect=make_local_git_size_inspector(mirror,req["repository"],req["commit"],bare=True)
    policy=DocumentSizePolicy(inspect,max_file_bytes=limit)

    def scoped_reader(request,running):
        return make_local_git_adapter(mirror,request["repository"],request["commit"],running,bare=True,
                                      max_file_bytes=limit)
    return AuthorizedDocuments(project=FIXTURE_PROJECT,request=req,audience=cfg["audience"],
        db_path=db,db_identity=(s.st_dev,s.st_ino),service_uid=uid,trusted_owner_verify=producer,
        trusted_recipient_verify=receiver,reader_factory=scoped_reader,size_policy=policy)


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=("check","wake"))
    cli.add_argument("--dev-state",type=Path,required=True)
    cli.add_argument("--configuration-sha256",required=True)
    args=cli.parse_args(argv)
    os.umask(0o077)
    try:
        require(sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
                and os.geteuid()>0,"ISOLATED_NONROOT_PYTHON_REQUIRED")
        # No PYTHONPATH, no CWD package imports. The staged script and app
        # closure are independently pinned by the release runner.
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from jarvis.daemon import serve
        from jarvis.supervisor import Supervisor
        state=args.dev_state
        private_path(state,os.geteuid(),directory=True)
        cfg=read_config(state/"worker.json",args.configuration_sha256)
        runtime=controller(state,cfg)

        class NoLegacyCatalog:
            project="unused-fixtures"
            def snapshot(self):
                raise InvalidConfig("LEGACY_CATALOG_NOT_ALLOWED")

        if args.action=="check":
            print('{"status":"DEV_CONFIGURATION_CHECKED","worker_launched":false}')
            return 0
        # Signed admission was performed by an independent process. Wait
        # neither for a producer nor for a terminal; reap after one wake.
        result=serve(state/"native.db",state/"fixtures",0.1,1,1,
                     step=lambda store: Supervisor(store,[NoLegacyCatalog()]).cycle(authorized_documents=runtime))
        print(json.dumps({k:result[k] for k in ("phase","reason","wake","verified","blocked","last_result")},
                         sort_keys=True))
        return 0
    except (InvalidConfig,ValueError,OSError) as exc:
        # Do not print filesystem paths, configuration, or data.
        print(json.dumps({"status":"DEV_WORKER_REFUSED",
                          "reason":str(exc) if isinstance(exc,InvalidConfig) else "INVALID_SCOPE_OR_STATE"}))
        return 2
    except (RuntimeError,ImportError):
        print('{"status":"DEV_WORKER_REFUSED","reason":"NATIVE_CONTROLLER_REFUSED"}')
        return 2


if __name__=="__main__":
    raise SystemExit(main())
