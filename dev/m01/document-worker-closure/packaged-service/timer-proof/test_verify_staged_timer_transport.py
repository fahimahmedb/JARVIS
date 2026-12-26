"""Test bytes of the earlier sealed synthetic capsule, with no extraction."""
import base64
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

import verify_staged_timer_transport as p

archive=Path(sys.argv[1]).read_bytes()
assert len(archive)==p.CAPSULE_BYTES and hashlib.sha256(archive).hexdigest()==p.CAPSULE_SHA256
raw=base64.b64encode(archive)
count=0


def scenario(change=lambda *_:None,reason=None,flags=0o700):
    global count
    with tempfile.TemporaryDirectory(prefix="m01-transport-stage-") as work:
        root=Path(work)/"stage"
        root.mkdir(mode=flags)
        root.chmod(flags)  # exercise the actual requested fixture mode, despite umask
        offset=0
        for i,k in enumerate(p.LENGTHS):
            root.joinpath(f"capsule-part-{i}.b64").write_bytes(raw[offset:offset+k]+(b"\n" if i%2 else b""))
            offset+=k
        place=change(root,Path(work)) or root
        old=root.joinpath(p.OUT)
        old_exists=old.is_file()
        prior=old.read_bytes() if old_exists else None
        try:
            received=p.assemble(place)
        except (ValueError,OSError) as error:
            assert reason is not None,(reason,error)
            if reason=="STAGING_IO_REFUSED":
                assert isinstance(error,OSError),(reason,error)
            else:
                assert reason==str(error),(reason,error)
            if old_exists:
                assert root.joinpath(p.OUT).read_bytes()==prior
            else:
                assert not root.joinpath(p.OUT).exists()
        else:
            assert reason is None,(reason,received)
            assert received["capsule_bytes"]==p.CAPSULE_BYTES and received["parts_verified"]==5
            assert not received["capsule_extracted"] and not received["unit_started"]
            assert root.joinpath(p.OUT).read_bytes()==archive
            assert (root.joinpath(p.OUT).stat().st_mode&0o777)==0o600
        count+=1


def part(root,i):
    return root/f"capsule-part-{i}.b64"


scenario()
def swap(root,_):
    a=part(root,0).read_bytes()
    b=part(root,2).read_bytes()
    part(root,0).write_bytes(b)
    part(root,2).write_bytes(a)
scenario(swap,reason="CAPSULE_TRANSPORT_PIN_MISMATCH")
def corrupt(root,_):
    p0=part(root,0)
    p0.write_bytes(b"!"+p0.read_bytes()[1:])
scenario(corrupt,reason="CAPSULE_TRANSPORT_TEXT_INVALID")
def truncated(root,_):
    p0=part(root,0)
    p0.write_bytes(p0.read_bytes()[:-1])
scenario(truncated,reason="INVALID_CAPSULE_TRANSPORT_PART")
def surplus(root,_):
    p0=part(root,0)
    p0.write_bytes(p0.read_bytes()+b"x")
scenario(surplus,reason="INVALID_CAPSULE_TRANSPORT_EOL")
def writable(root,_):
    part(root,0).chmod(0o622)
scenario(writable,reason="INVALID_CAPSULE_TRANSPORT_PART")
def linked(root,work):
    f=part(root,0)
    real=work/"outside"
    real.write_bytes(f.read_bytes())
    f.unlink()
    f.symlink_to(real)
scenario(linked,reason="STAGING_IO_REFUSED")
def hardlinked(root,work):
    os.link(part(root,0),work/"second-name")
scenario(hardlinked,reason="INVALID_CAPSULE_TRANSPORT_PART")
def existing(root,_):
    root.joinpath(p.OUT).write_bytes(b"do not replace")
scenario(existing,reason="CAPSULE_OUTPUT_ALREADY_EXISTS")
def alias(root,work):
    a=work/"ancestor-alias"
    a.symlink_to(root,target_is_directory=True)
    return a
scenario(alias,reason="STAGING_PATH_MUST_BE_CANONICAL")
scenario(reason="STAGING_ROOT_MUST_BE_PRIVATE",flags=0o755)
print(json.dumps({"assertions":count,"known_synthetic_capsule_sha256":p.CAPSULE_SHA256,
                  "oracle_contacted":False,"unit_started":False,"capsule_extracted":False},sort_keys=True))
