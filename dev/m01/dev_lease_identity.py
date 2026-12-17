"""DEV only: bind the fixture Store and one actual scheduler lease outside SQLite."""
from __future__ import annotations

from contextlib import closing
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import stat
import time

from jarvis.core import Refusal, canonical

HEXD = re.compile(r"[0-9a-f]{64}\Z")
CONTROLLER = "dev-controller-private.json"

def need(ok):
    if not ok:
        raise Refusal("DEV_CONTROLLER_IDENTITY_INVALID")

def private_context(root):
    root=Path(root)
    need(root.is_absolute() and root.resolve(strict=True)==root)
    ds, file=root.stat(), root/"proof.sqlite"
    fs=file.lstat()
    need(ds.st_uid==fs.st_uid==os.geteuid() and stat.S_IMODE(ds.st_mode)==0o700 and stat.S_ISREG(fs.st_mode))
    return fs.st_dev,fs.st_ino

def establish(root):
    """Call once from the depositor controller on a new private fixture DB."""
    st_dev, st_ino=private_context(root)
    key=secrets.token_bytes(32)
    store_id=hmac.new(key,canonical({"scope":"DEV_STORE","dev":st_dev,"inode":st_ino}).encode(),"sha256").hexdigest()
    with os.fdopen(os.open(Path(root)/CONTROLLER,os.O_NOFOLLOW|os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as out:
        out.write(canonical({"key_hex":key.hex(),"dev":st_dev,"inode":st_ino,"store_instance_id":store_id}))
    return store_id

def issue_fixture_lease_identity(root, lease):
    """Use only against the dict received in the trusted scheduler callback."""
    st_dev,st_ino=private_context(root)
    side=Path(root)/CONTROLLER
    with os.fdopen(os.open(side,os.O_NOFOLLOW|os.O_NONBLOCK|os.O_RDONLY),"r",encoding="ascii") as src:
        own=os.fstat(src.fileno())
        need(own.st_uid==os.geteuid() and stat.S_ISREG(own.st_mode) and stat.S_IMODE(own.st_mode)==0o600
             and 0<own.st_size<1024)
        control=json.load(src)
    need(type(control) is dict and control.keys()=={"key_hex","dev","inode","store_instance_id"} and
         (control["dev"],control["inode"])==(st_dev,st_ino) and
         all(type(control[name]) is str and HEXD.fullmatch(control[name]) for name in ("key_hex","store_instance_id")))
    key=bytes.fromhex(control["key_hex"])
    store_id=hmac.new(key,canonical({"scope":"DEV_STORE","dev":st_dev,"inode":st_ino}).encode(),"sha256").hexdigest()
    need(hmac.compare_digest(store_id,control["store_instance_id"]))
    need(type(lease) is dict and type(lease.get("id")) is str and HEXD.fullmatch(lease["id"])
         and type(lease.get("generation")) is int and 1<=lease["generation"]<=2**31-1
         and lease.get("status")=="LEASED" and lease.get("owner")=="native-mock-dev-worker")
    # Re-read the current row on the exact controller-bound DB before handing the
    # context across components. The final Store transaction still fences STOP.
    with closing(sqlite3.connect((Path(root)/"proof.sqlite").as_uri()+"?mode=ro",uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        row=db.execute("""SELECT t.status,t.owner,t.generation,t.lease_until,c.stopped,p.stopped
                          FROM tasks t JOIN projects p ON p.id=t.project
                          CROSS JOIN control c WHERE t.id=? AND c.id=1""",(lease["id"],)).fetchone()
    need(row==("LEASED",lease["owner"],lease["generation"],lease["lease_until"],0,0)
         and type(lease["lease_until"]) in (int,float) and lease["lease_until"]>time.time())
    payload={"scope":"DEV_LEASE","store_instance_id":store_id,
             "task":lease["id"],"generation":lease["generation"],"owner":lease["owner"],
             "lease_until":lease["lease_until"]}
    lease_id=hmac.new(key,canonical(payload).encode(),"sha256").hexdigest()
    return {"store_instance_id":store_id,"lease_instance_id":lease_id}
