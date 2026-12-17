"""M05 DEV · Prepare both phases of the same pinned M03 negative-result test."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys


HERE=Path(__file__).resolve().parent
S=runpy.run_path(str(HERE/"render_m03_literal_absence.py"))
BLOBS={"absence":"2ab0747f1c6ad6b084dcbecd22392d5cb5f60ae4","withheld":"c247e4f7e756accc545fe8b5ae0910b3f6f9db07"}


def blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def from_git():
    env=dict(PATH=os.defpath,LANG="C.UTF-8",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
             GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1",GIT_ALLOW_PROTOCOL="")
    base=["git","--no-replace-objects","-c","protocol.allow=never","cat-file"]
    out={}
    for name,pin in BLOBS.items():
        size=subprocess.check_output([*base,"-s",pin],cwd=HERE.parents[1],env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        if not size.strip().isdigit() or not 1<=int(size)<=16384:
            raise ValueError("Unexpected M03 fixture size")
        data=subprocess.check_output([*base,"blob",pin],cwd=HERE.parents[1],env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        if len(data)!=int(size) or blob(data)!=pin:
            raise ValueError("Fixture content mismatch")
        out[name]=data
    return out


def bundle(readings):
    if type(readings) is not dict or set(readings)!=set(BLOBS) or any(
        type(data) is not bytes or not 1<=len(data)<=16_384 or blob(data)!=BLOBS[name]
        for name,data in readings.items()
    ):
        raise ValueError("The pair has not been verified")
    before,after=(S["read"](readings[k]) for k in ("absence","withheld"))
    task=before["execution"]["task_id"]
    if after["admission"]["task_id"]!=task or after["execution"]["task_id"]!=task:
        raise ValueError("The two stages do not belong to the same task")
    fixtures={}
    for name,mode in (("absence","history"),("withheld","withheld")):
        html=S["render"](readings[name],mode,S["PIN"])
        fixtures[name]=dict(html=html,git_blob=blob(html.encode("utf-8")))
    return dict(schema="M05-GENERATED-WEBKIT/1",fixtures=fixtures)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stdin-pair",action="store_true",help="Receive the same two raw artefacts as a JSON object.")
    a=p.parse_args()
    try:
        if a.stdin_pair:
            data=sys.stdin.buffer.read(33_793)
            if not 0<len(data)<=33_792:
                raise ValueError("Invalid pair size")
            values=json.loads(data.decode("utf-8"))
            read={k:v.encode("utf-8") for k,v in values.items()}
        else:
            read=from_git()
        result=bundle(read)
    except (ValueError,TypeError,KeyError,AttributeError,OSError,RecursionError,subprocess.SubprocessError):
        sys.exit("Recette refusée : les deux témoins exacts du même essai sont nécessaires.")
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    main()
