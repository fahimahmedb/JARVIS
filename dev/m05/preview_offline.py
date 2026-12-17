"""JARVIS · generate a readable synthetic view from existing, pinned Git objects.

No model, mobile access, service, network or installation. Required objects
must already be present in a complete trusted private clone. Nothing fetches.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MANIFEST = "4a496d6ca7c282f2bc25eec0e9ad192349b6c493ee6aee8fd872b9f169e3ff6a"
MODES = {"mission":"single", "comparaison":"single", "tournee":"tournee", "copie":"copie"}
COUNTS = {"single":21,"tournee":24,"copie":25}
_ALLOWED = ("jarvis/","tools/","dev/m04/","dev/m05/","dev/m06/","deploy/hermes/upstream-reference/")
_HEX = re.compile("[0-9a-f]{40}")


class Unavailable(Exception):
    pass


def identity(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()


def select(mode):
    p=HERE/"preview-pins.json"
    if p.is_symlink() or not p.is_file() or p.stat().st_size>16_384:
        raise Unavailable("Manifeste absent. Aucun exercice.")
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=MANIFEST:
        raise Unavailable("Manifeste modifié. Aucun exercice.")
    doc=json.loads(raw)
    if doc["schema"]!="M05-PINNED-DEV-PREVIEW/1" or set(doc["views"])!=set(COUNTS):
        raise Unavailable("Sélection non reconnue.")
    group=MODES[mode]
    pins=doc["views"][group]
    if len(pins)!=COUNTS[group]:
        raise Unavailable("Sélection incomplète.")
    for name,pin in pins.items():
        relative=PurePosixPath(name)
        if (relative.is_absolute() or str(relative)!=name or ".." in relative.parts
                or not name.startswith(_ALLOWED) or not name.endswith((".py",".json"))
                or not _HEX.fullmatch(pin)):
            raise Unavailable("Sélection non reconnue.")
    return pins


def _env(tmp):
    # No options, profiles or prompt helpers taken from the ambient shell.
    return dict(PATH=os.defpath, LANG="C.UTF-8", LC_ALL="C.UTF-8", HOME=str(tmp), TMPDIR=str(tmp),
                GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
                GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="",
                GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="protocol.allow", GIT_CONFIG_VALUE_0="never",
                GIT_CONFIG_KEY_1="core.hooksPath", GIT_CONFIG_VALUE_1=os.devnull)


def stage(root, pins, env):
    dotgit=REPO/".git"
    if not dotgit.is_dir() or dotgit.is_symlink():
        raise Unavailable("Clone Git privé complet requis. Aucun téléchargement.")
    base=["git","--no-replace-objects","-c","protocol.allow=never","-c","core.hooksPath="+os.devnull,"cat-file"]
    for name,oid in sorted(pins.items()):
        size=subprocess.run(base+["-s",oid],cwd=REPO,env=env,check=False,stdin=subprocess.DEVNULL,
                            capture_output=True,timeout=10)
        num=size.stdout.strip()
        if size.returncode or not num.isdigit() or not 1<=int(num)<=262_144:
            raise Unavailable(f"Objet Git local indisponible : {name} ({oid}). Aucun téléchargement.")
        result=subprocess.run(base+["blob",oid],cwd=REPO,env=env,check=False,stdin=subprocess.DEVNULL,
                              capture_output=True,timeout=10)
        if result.returncode or len(result.stdout)!=int(num) or identity(result.stdout)!=oid:
            raise Unavailable(f"Objet Git non conforme : {name}. Aucun exercice.")
        dest=root/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as handle:
            handle.write(result.stdout)


def checked(root,pins):
    for name,oid in pins.items():
        file=root/name
        if file.is_symlink() or not file.is_file() or identity(file.read_bytes())!=oid:
            raise Unavailable(f"Composition temporaire modifiée : {name}.")


CHILD = r"""import hashlib,os,sys
def audit(event,args):
    if event.startswith(('socket.','os.system')):raise RuntimeError('No network')
    if event=='subprocess.Popen' and str(args[0]).split('/')[-1]!='git':
        raise RuntimeError('Only local git')
sys.addaudithook(audit)
sys.path.insert(0,os.getcwd())
mode=sys.argv[1]
if mode in ('mission','comparaison'):
    from tools.m03_document_cycle_dev import run
    report,detail,brief=run(compare=True,capture=True)
    if report['service']['authority_granted'] or report['service']['live_mission_finish']!='NOT_EXECUTED':
        raise ValueError('Not a fixture')
    if report['readback']['attempt_id']!=report['service']['attempt_id']:
        raise ValueError('Archive mismatch')
    body=detail if mode=='mission' else brief
    pin=report['service']['html_sha256' if mode=='mission' else 'brief_html_sha256']
    if hashlib.sha256(body.encode('utf-8')).hexdigest()!=pin:raise ValueError('Markup changed')
elif mode=='tournee':
    from dev.m05.render_autonomy import render_batch,run
    body=render_batch(run())
elif mode=='copie':
    from dev.m05.render_recovery import render_recovery,example
    body=render_recovery(example())
else:
    raise ValueError('Unknown preview')
sys.stdout.buffer.write(body.encode('utf-8'))
"""


def render(mode):
    pins=select(mode)
    with tempfile.TemporaryDirectory(prefix="jarvis-m05-preview-") as tmp:
        root=Path(tmp).resolve()
        src=root/"sources"
        src.mkdir()
        env=_env(root)
        stage(src,pins,env)
        checked(src,pins)
        result=subprocess.run([sys.executable,"-ISB","-c",CHILD,mode],cwd=src,env=env,check=False,
                              capture_output=True,stdin=subprocess.DEVNULL,timeout=90)
        checked(src,pins)
        out=result.stdout
        if (result.returncode or result.stderr or not 1<=len(out)<=65_536
                or not out.startswith(b"<!doctype html>") or not out.endswith(b"</html>")):
            raise Unavailable("Exercice DEV interrompu. Aucun succès déclaré.")
    if root.exists():
        raise Unavailable("Nettoyage temporaire incomplet.")
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vue",choices=tuple(MODES),default="tournee")
    options=parser.parse_args()
    if not (sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode and __debug__):
        raise Unavailable("Utiliser python3 -I -S -B dev/m05/preview_offline.py.")
    sys.stdout.buffer.write(render(options.vue))


if __name__=="__main__":
    try:
        main()
    except Unavailable as e:
        sys.exit(str(e))
    except Exception:
        sys.exit("Exercice DEV interrompu. Aucun succès déclaré.")
