"""Independent Ed25519 verification for the local DEV producer/recipient contract.

The caller supplies a trusted public-key path before receiving any claims.
This file verifies exact bytes only and grants no OS, Store, or business
authority. Constructor pins the public key in memory; no private key needed.
"""
from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile

MAX_PAYLOAD=128*1024
OPENSSL="/usr/bin/openssl"
DER_PREFIX=bytes.fromhex("302a300506032b6570032100")
PEM=re.compile(rb"-----BEGIN PUBLIC KEY-----\r?\n([A-Za-z0-9+/=\r\n]+)\r?\n-----END PUBLIC KEY-----\r?\n?\Z")

def _ed25519_public_der(path):
    p=Path(path).absolute()
    if p.resolve(strict=True)!=p:
        raise ValueError("public key must be canonical, without links")
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as src:
        before=os.fstat(src.fileno())
        if (not stat.S_ISREG(before.st_mode) or before.st_uid not in (0,os.geteuid())
                or before.st_mode&0o022 or not 0<before.st_size<=4096):
            raise ValueError("untrusted public-key file")
        raw=src.read(4097)
        after=os.fstat(src.fileno())
    fp=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_ctime_ns,s.st_mtime_ns)
    if len(raw)!=before.st_size or fp(before)!=fp(after) or fp(after)!=fp(p.lstat()):
        raise ValueError("public key changed while reading")
    if pem:=PEM.fullmatch(raw):
        raw=base64.b64decode(pem.group(1).replace(b"\n",b"").replace(b"\r",b""),validate=True)
    if len(raw)!=len(DER_PREFIX)+32 or not raw.startswith(DER_PREFIX):
        raise ValueError("expected an Ed25519 SubjectPublicKeyInfo public key")
    return raw

def make_verifier(public_key_path):
    """Return bool verifier pinned to this exact public key, not path or JSON."""
    der=_ed25519_public_der(public_key_path)
    def verify(payload,signature):
        if (type(payload) is not bytes or not 0<len(payload)<=MAX_PAYLOAD
                or type(signature) is not bytes or len(signature)!=64):
            return False
        try:
            with tempfile.TemporaryDirectory(prefix="jarvis-ed25519-verify-") as directory:
                private=Path(directory)
                files={"public.der":der,"claims.bytes":payload,"signature.bytes":signature}
                for name,content in files.items():
                    fd=os.open(private/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
                    with os.fdopen(fd,"wb") as file:
                        file.write(content)
                proc=subprocess.run([OPENSSL,"pkeyutl","-verify","-rawin","-pubin","-keyform","DER",
                                     "-inkey",str(private/"public.der"),"-in",str(private/"claims.bytes"),
                                     "-sigfile",str(private/"signature.bytes")],
                                    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                                    env={"PATH":"/usr/bin:/bin","LC_ALL":"C","OPENSSL_CONF":"/dev/null"},
                                    check=False,timeout=3)
                return proc.returncode==0
        except (OSError,ValueError,subprocess.SubprocessError):
            return False
    verify.public_key_sha256=hashlib.sha256(der).hexdigest()
    return verify
