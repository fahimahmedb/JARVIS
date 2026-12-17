"""M05 DEV · Assemble one static, navigation-ready dossier using six verified views.

The dossier is an offline rendering fixture, not a private response, history
synchronizer, current worker state, or route live on Oracle.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re
import subprocess
import sys


SHARED=__import__("runpy").run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
REPO=Path(__file__).resolve().parents[2]
FIXTURES={
    "presence":("31cdfeaff63f8aa08329f529b4678562f5d262ae","Présence du service"),
    "reprise":("67ad663bf1fca2d2825e115c0d72ce3aad4499a0","Reprise après un arrêt"),
    "remise":("8fccf3f1caae69117706014bf831d16bb0bb6cce","Remise documentaire"),
    "copies":("15a07813284789044495fbb0b3d6d3d97f973355","Résultats sur deux copies"),
    "absence":("bc2173d4d01cab420bad6fe53c8c3135ccc3afdd","Recherche sans occurrence"),
    "relecture":("c4c6addbc8628ddaa850b2469bcde91c23498bf8","Réponse relue"),
}
MAX_HTML=32768
CSS=SHARED["CSS"]+"""
html{scroll-behavior:auto}body{padding:16px}
nav ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,14rem),1fr));gap:6px;list-style:none;padding:0}
nav a,.back{display:flex;align-items:center;min-height:44px;color:#0a5b63;text-decoration:underline}
nav a{padding:0 10px;background:#fff;border:1px solid #d5dfe6;border-radius:10px}
nav a:focus-visible,.back:focus-visible,section:focus-visible{outline:2px solid #126f79;outline-offset:3px}
section{padding:12px 0;margin:20px 0;border-top:2px solid #d5dfe6;scroll-margin-block-start:10px}
section:target{border-top-color:#126f79}
section h2{font-size:clamp(21px,5vw,26px);line-height:1.2}
section h3{font-size:18px;margin:6px 0}
.badge{display:inline-block;font-size:.875rem;line-height:1.35;font-weight:650;color:#0a5b63;background:#e4f4f4;padding:4px 8px;border-radius:6px}
article[data-brief-status=NON_ETABLI] .badge,article[data-brief-status=ACTUALITE_NON_VERIFIEE] .badge{color:#68400a;background:#fff2d6}
.source{font-size:.875rem;color:#41526b}
"""
CSP='<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">'


def git_blob(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()


def read_git():
    env=dict(PATH=os.defpath,LANG="C.UTF-8",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull,
             GIT_TERMINAL_PROMPT="0",GIT_NO_LAZY_FETCH="1",GIT_ALLOW_PROTOCOL="")
    base=["git","--no-replace-objects","-c","protocol.allow=never","cat-file"]
    out={}
    for key,(pin,_) in FIXTURES.items():
        size=subprocess.check_output([*base,"-s",pin],cwd=REPO,env=env,stdin=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,timeout=10)
        if not size.strip().isdigit() or not 1<=int(size)<=MAX_HTML:
            raise ValueError("Invalid fixture size")
        value=subprocess.check_output([*base,"blob",pin],cwd=REPO,env=env,stdin=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL,timeout=10)
        if len(value)!=int(size) or git_blob(value)!=pin:
            raise ValueError("Fixture content mismatch")
        out[key]=value.decode("utf-8")
    return out


def render(pages):
    require=SHARED["require"]
    require(type(pages) is dict and set(pages)==set(FIXTURES))
    sections=[]
    for key,(pin,label) in FIXTURES.items():
        html=pages[key]
        require(type(html) is str and 0<len(html)<=MAX_HTML and git_blob(html.encode("utf-8"))==pin)
        require(html.count(CSP)==1)
        body=re.fullmatch(r'<!doctype html>.*?<body><main(?: [^>]*)?>(.*?)</main></body></html>',html,re.S)
        require(body is not None)
        inner=body[1]
        require("<script" not in inner.lower() and "href=" not in inner.lower())
        inner,n=re.subn(r'<h1>(.*?)</h1>',lambda m:f'<h2 id="{key}-heading">{m[1]}</h2>',
                        inner.replace("<h2>","<h3>").replace("</h2>","</h3>"),flags=re.S)
        require(n==1)
        sections.append(f'<section id="{key}" aria-labelledby="{key}-heading" tabindex="-1">{inner}'
                        '<a class="back" href="#sommaire">Revenir au sommaire</a></section>')
    nav="".join(f'<li><a href="#{key}">{escape(label)}</a></li>' for key,(_,label) in FIXTURES.items())
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
{CSP}
<meta name="referrer" content="no-referrer">
<title>JARVIS · Dossier de lecture DEV</title><style>{CSS}</style></head>
<body><main id="sommaire" tabindex="-1"><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>Dossier de lecture JARVIS</h1><p>Six vues vérifiées réunies. Ce dossier est figé : pas de nouvelle demande, de statut en direct ni de réception sur le canal privé.</p></header>
<nav aria-label="Sommaire du dossier"><ul>{nav}</ul></nav>
{"".join(sections)}</main></body></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stdin-fixtures",action="store_true",help="Receive the same six pinned views as JSON, without using Git.")
    parser.add_argument("--webkit-json",action="store_true")
    args=parser.parse_args()
    try:
        if args.stdin_fixtures:
            amt=len(FIXTURES)*MAX_HTML+1024
            data=sys.stdin.buffer.read(amt+1)
            SHARED["require"](0<len(data)<=amt)
            pages=json.loads(data.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])
        else:
            pages=read_git()
        html=render(pages)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError,OSError,subprocess.SubprocessError):
        sys.exit("Dossier non affiché : les six vues exactes doivent être disponibles.")
    raw=html.encode("utf-8")
    if args.webkit_json:
        payload=dict(schema="M05-GENERATED-WEBKIT/1",fixtures={"dossier":dict(html=html,git_blob=git_blob(raw))})
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__=="__main__":
    main()
