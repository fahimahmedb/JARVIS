"""M05 DEV · Pack the two exact M04 projections for the offline viewer test."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/"render_m04_documentary_brief.py"))
BLOBS={"l06":"7372be6f8b653fec8f33273decc198a35fad4642","readback":"3c8e66c98f59ded3adf2e489f8bd5c991521390b"}


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def run():
    env=dict(PATH=os.defpath,LANG="C.UTF-8",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
             GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1",GIT_ALLOW_PROTOCOL="")
    base=["git","--no-replace-objects","-c","protocol.allow=never","cat-file"]
    out={}
    for case,pin in BLOBS.items():
        size=subprocess.check_output([*base,"-s",pin],cwd=HERE.parents[1],env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        if not size.strip().isdigit() or not 1<=int(size)<=16384:
            raise ValueError("Invalid M04 fixture size")
        raw=subprocess.check_output([*base,"blob",pin],cwd=HERE.parents[1],env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        if len(raw)!=int(size) or git_blob(raw)!=pin:
            raise ValueError("Fixture content mismatch")
        html=S["render"](raw,case,S["PIN"][case])
        out[case]=dict(html=html,git_blob=git_blob(html.encode("utf-8")))
    return dict(schema="M05-GENERATED-WEBKIT/1",fixtures=out)


if __name__=="__main__":
    try:
        print(json.dumps(run(),ensure_ascii=False))
    except (ValueError,TypeError,KeyError,OSError,RecursionError,subprocess.SubprocessError):
        sys.exit("Brief non affiché : les deux variantes épinglées ne sont pas présentes.")
