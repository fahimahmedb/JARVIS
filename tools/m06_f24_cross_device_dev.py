#!/usr/bin/env python3
"""F24 R7 DEV: staged ciphertext for a real second-device roundtrip.

Only fixed synthetic fixture. Temporary key/reference kept in a dedicated
private tmpfs directory, never serialized with the bundle, no real OWNER key.
The transport controller must prove the remote storage and remove both scratches.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import m06_f24_durable_dev as durable

PREFIX = "m06-cross-key-"
FILES = {"backup.gpg":2*1024*1024,"receipt.json":65536}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def key_root(path):
    path = Path(path)
    assert path.parent == Path("/dev/shm") and re.fullmatch(PREFIX+r"[a-zA-Z0-9_]+",path.name)
    s = path.lstat()
    assert not path.is_symlink() and path.is_dir() and s.st_uid==os.getuid() and s.st_mode&0o777==0o700
    return path


def cleanup(path):
    root=key_root(path)
    assert {p.name for p in root.iterdir()} <= {"fixture-key","receipt-sha256"}
    for name in ("fixture-key","receipt-sha256"):
        p=root/name
        if p.exists():
            assert not p.is_symlink() and p.is_file() and p.stat().st_uid==os.getuid()
            p.unlink()
    root.rmdir()
    print("OWN_KEY_SCRATCH_CLEANED",not root.exists(),flush=True)


def produce():
    root=Path(tempfile.mkdtemp(prefix=PREFIX,dir="/dev/shm"))
    key_root(root)
    key=secrets.token_urlsafe(32).encode()
    try:
        with tempfile.TemporaryDirectory(prefix="m06-f24-durable-",dir="/dev/shm") as temp:
            scratch=Path(temp)
            assert durable.worker(scratch,"produce",key)==0
            data={n:(scratch/"retained"/n).read_bytes() for n in FILES}
            assert all(0<len(v)<=FILES[n] for n,v in data.items())
            durable.durable_write(root/"fixture-key",key)
            durable.durable_write(root/"receipt-sha256",sha(data["receipt.json"]).encode())
        assert not scratch.exists()
        assert {p.name for p in root.iterdir()}=={"fixture-key","receipt-sha256"}
        print("KEY_ROOT="+str(root),flush=True)
        print("PRODUCER_ARCHIVE_SHA256="+sha(data["backup.gpg"]),flush=True)
        print("PRODUCER_RECEIPT_SHA256="+sha(data["receipt.json"]),flush=True)
        print("PRODUCER_SOURCE_AND_ARCHIVE_ABSENT",not scratch.exists(),flush=True)
        print("CROSS_BUNDLE="+json.dumps({n:base64.b64encode(v).decode() for n,v in data.items()},sort_keys=True),flush=True)
    except BaseException:
        cleanup(root)
        raise


def recover(path,bundle):
    root=key_root(path)
    try:
        assert set(bundle)==set(FILES)
        data={n:base64.b64decode(v,validate=True) for n,v in bundle.items()}
        assert all(0<len(v)<=FILES[n] for n,v in data.items())
        key=(root/"fixture-key").read_bytes()
        assert sha(data["receipt.json"])==(root/"receipt-sha256").read_text()
        with tempfile.TemporaryDirectory(prefix="m06-f24-durable-",dir="/dev/shm") as temp:
            scratch=Path(temp)
            retained=scratch/"retained"
            retained.mkdir(mode=0o700)
            for n,v in data.items():
                durable.durable_write(retained/n,v)
            assert durable.worker(scratch,"nominal",key)==0
            assert all((retained/n).read_bytes()==v for n,v in data.items())
            print("RECOVERED_ARCHIVE_SHA256="+sha(data["backup.gpg"]),flush=True)
            print("RECOVERED_RECEIPT_SHA256="+sha(data["receipt.json"]),flush=True)
        assert not scratch.exists()
        print("PASS_F24_CROSS_DEVICE_RECOVERY_DEV",flush=True)
    finally:
        cleanup(root)
