"""Reassemble only the known approved synthetic capsule. Never run or extract it."""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import sys

CAPSULE_SHA256="fc2bfff3d9a20bbb66ffa32d17075ae28c9ba6d518ab97a04e2d734ddfc3fd64"
CAPSULE_BYTES=116818
LENGTHS=(32000,32000,32000,32000,27760)
OUT="capsule.verified.tar.gz"


def need(ok,msg):
    if not ok:
        raise ValueError(msg)


def identity(st):
    return st.st_dev,st.st_ino,st.st_size,st.st_ctime_ns,st.st_mtime_ns


def read_part(fd,i,expected):
    name=f"capsule-part-{i}.b64"
    with os.fdopen(os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK|os.O_CLOEXEC,dir_fd=fd),"rb") as buf:
        before=os.fstat(buf.fileno())
        need(stat.S_ISREG(before.st_mode) and before.st_uid==os.geteuid() and before.st_nlink==1
             and before.st_mode&0o022==0 and before.st_size in (expected,expected+1),
             "INVALID_CAPSULE_TRANSPORT_PART")
        fragment=buf.read(expected+2)
        after=os.fstat(buf.fileno())
        listed=os.stat(name,dir_fd=fd,follow_symlinks=False)
        need(identity(before)==identity(after)==identity(listed)
             and len(fragment)==before.st_size,"CAPSULE_TRANSPORT_PART_CHANGED")
    if len(fragment)==expected+1:
        need(fragment.endswith(b"\n"),"INVALID_CAPSULE_TRANSPORT_EOL")
        fragment=fragment[:-1]
    return fragment


def assemble(stage):
    root=Path(stage)
    need(root.is_absolute() and root.resolve(strict=True)==root,"STAGING_PATH_MUST_BE_CANONICAL")
    flags=os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW|os.O_CLOEXEC
    fd=os.open(root,flags)
    try:
        mode=os.fstat(fd)
        need(mode.st_uid==os.geteuid() and mode.st_mode&0o077==0,"STAGING_ROOT_MUST_BE_PRIVATE")
        packed=b"".join(read_part(fd,i,n) for i,n in enumerate(LENGTHS))
        try:
            raw=base64.b64decode(packed,validate=True)
        except ValueError:
            raise ValueError("CAPSULE_TRANSPORT_TEXT_INVALID") from None
        need(base64.b64encode(raw)==packed and len(raw)==CAPSULE_BYTES
             and hashlib.sha256(raw).hexdigest()==CAPSULE_SHA256,"CAPSULE_TRANSPORT_PIN_MISMATCH")
        try:
            out=os.open(OUT,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
        except FileExistsError:
            raise ValueError("CAPSULE_OUTPUT_ALREADY_EXISTS") from None
        with os.fdopen(out,"wb") as file:
            st=os.fstat(file.fileno())
            try:
                need(file.write(raw)==len(raw),"CAPSULE_OUTPUT_SHORT")
                file.flush()
                os.fsync(file.fileno())
                listed=os.stat(OUT,dir_fd=fd,follow_symlinks=False)
                need((st.st_dev,st.st_ino)==(listed.st_dev,listed.st_ino),"CAPSULE_OUTPUT_REPLACED")
                os.fsync(fd)
            except Exception:
                try:
                    listed=os.stat(OUT,dir_fd=fd,follow_symlinks=False)
                    if (st.st_dev,st.st_ino)==(listed.st_dev,listed.st_ino):
                        os.unlink(OUT,dir_fd=fd)
                except OSError:
                    pass
                raise
        return {"result":"STAGED_CAPSULE_BYTES_VERIFIED","capsule_sha256":CAPSULE_SHA256,
                "capsule_bytes":CAPSULE_BYTES,"parts_verified":len(LENGTHS),"capsule_extracted":False,"unit_started":False}
    finally:
        os.close(fd)


if __name__=="__main__":
    try:
        need(len(sys.argv)==2,"EXACT_STAGING_PATH_REQUIRED")
        print(json.dumps(assemble(sys.argv[1]),sort_keys=True))
    except (ValueError,OSError) as exc:
        print(json.dumps({"result":"TRANSPORT_REJECT","reason":str(exc) if isinstance(exc,ValueError) else "STAGING_IO_REFUSED",
                          "unit_started":False,"capsule_extracted":False},sort_keys=True))
        raise SystemExit(2)
