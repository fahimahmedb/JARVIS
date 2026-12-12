"""Ephemeral loopback OWNER authentication; not an internet identity service."""
from __future__ import annotations
import base64
import hashlib
import hmac
import os
import re
import secrets
import stat
from .core import Refusal,canonical

KEY_NAME="owner.key"
KEY_PATTERN=re.compile(rb"[0-9a-f]{64}\n\Z")

def init_key(workspace):
    path=workspace.root/KEY_NAME
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,"wb") as stream:
        stream.write(secrets.token_hex(32).encode()+b"\n")
        stream.flush();os.fsync(stream.fileno())
    return path

def read_key(workspace):
    fd=os.open(workspace.root/KEY_NAME,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)!=0o600 or info.st_size!=65:
            raise Refusal("OWNER_KEY_PERMISSIONS")
        value=stream.read(66)
    if not KEY_PATTERN.fullmatch(value):
        raise Refusal("OWNER_KEY_FORMAT")
    return value.rstrip(b"\n")

class OwnerAuth:
    def __init__(self,key):
        if not isinstance(key,bytes) or not re.fullmatch(rb"[0-9a-f]{64}",key):
            raise Refusal("OWNER_KEY_FORMAT")
        self.key=key
        self.instance=secrets.token_hex(16)
    def authorized(self,values):
        if not isinstance(values,list) or len(values)!=1 or not values[0].startswith("Basic ") or len(values[0])>256:
            return False
        try:
            raw=base64.b64decode(values[0][6:],validate=True)
        except (ValueError,TypeError):
            return False
        return hmac.compare_digest(raw,b"owner:"+self.key)
    def token(self,action,project,event_count):
        message=canonical([self.instance,action,project,event_count]).encode()
        return hmac.new(self.key,message,hashlib.sha256).hexdigest()
    def verify(self,token,action,project,event_count):
        return isinstance(token,str) and re.fullmatch(r"[a-f0-9]{64}",token) is not None and hmac.compare_digest(token,self.token(action,project,event_count))
