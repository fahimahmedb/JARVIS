"""M05 DEV · Reproduce the private-response fixture without any network listener."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


HERE=Path(__file__).resolve().parent
OBJECTS={
    "witness":"ad9fe10849c23631a4f4daf523c901b433ba463c",
    "capsule":"61b47dc05d48df3b2439a1923b2a383a1e6e08fd",
}


def local_objects():
    env=dict(PATH=os.defpath,LANG="C.UTF-8",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
             GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1",GIT_ALLOW_PROTOCOL="")
    base=["git","--no-replace-objects","-c","protocol.allow=never","cat-file"]
    out={}
    for name,pin in OBJECTS.items():
        size=subprocess.check_output([*base,"-s",pin],cwd=HERE.parents[1],env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        if not size.strip().isdigit() or not 1<=int(size)<=32768:
            raise ValueError(f"Unexpected fixture size: {name}")
        raw=subprocess.check_output([*base,"blob",pin],cwd=HERE.parents[1],env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        digest=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        if len(raw)!=int(size) or digest!=pin:
            raise ValueError(f"Unexpected fixture content: {name}")
        out[name]=raw.decode("utf-8")
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--webkit-only",action="store_true")
    args=p.parse_args()
    pair=local_objects()
    flags=["--with-capsule"]
    if args.webkit_only:
        flags.append("--webkit-only")
    result=subprocess.run([sys.executable,"-ISB",str(HERE/"test_mobile_readback_response.py"),*flags],
                          input=json.dumps(pair,ensure_ascii=False).encode(),capture_output=True,timeout=20)
    if result.returncode:
        raise ValueError("The offline replay failed")
    sys.stdout.buffer.write(result.stdout)


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
        sys.exit("Recette refusée : les artefacts exacts ou le banc DEV ne sont pas disponibles.")
