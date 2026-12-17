"""M05 DEV · Show only the authorized L06 historical answer fields.

No browser route, transport or access to the underlying note/sources. The
private note-resolution command is intentionally not called by this view.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import runpy
import sys


SHARED=runpy.run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
CSS=SHARED["CSS"]
PIN="e7860b275555a6087e925fe90eb913b28286375d80aff49ca71439813e22576e"


def verified(raw,expected_sha256):
    require=SHARED["require"]
    require(type(raw) is bytes and 0<len(raw)<=16384 and expected_sha256==PIN
            and hashlib.sha256(raw).hexdigest()==expected_sha256)
    value=json.loads(raw.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])
    require(type(value) is dict and set(value)=={"lecture_manuelle","limite","origine","reponses"}
            and type(value["reponses"]) is list and len(value["reponses"])==3
            and value["lecture_manuelle"]=={"documents":7,"references":18})
    for row,ref in zip(value["reponses"],("R01","R02","R03")):
        require(type(row) is dict and set(row)=={"question","reference","reponse"}
                and row["reference"]==ref and all(type(row[x]) is str and 0<len(row[x])<=500
                                                 for x in ("question","reponse")))
    return value


def render(raw,expected_sha256):
    data=verified(raw,expected_sha256)
    scope, tests, activation=data["reponses"]
    question,reponse=escape(activation["question"]),escape(activation["reponse"])
    other="".join(f"<article><details><summary>{escape(item['question'])}</summary>"
                  f"<p>{escape(item['reponse'])}</p></details></article>" for item in (tests,scope))
    output=f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Relecture métier historique DEV</title><style>{CSS}</style></head>
<body><main><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>Ce que prouve la revue du lot 06</h1>
<p>Constat historique, pas un état de fonctionnement aujourd’hui.</p></header>
<article><h2>{question}</h2><p>{reponse}</p></article>
{other}
<footer><p>Lecture manuelle : 7 documents et 18 références.</p><p>{escape(data["limite"])}</p></footer></main></body></html>"""
    return output


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answer-sha256",required=True)
    parser.add_argument("--webkit-json",action="store_true")
    args=parser.parse_args()
    try:
        html=render(sys.stdin.buffer.read(16385),args.answer_sha256)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Réponse non affichée : la restitution historique du lot 06 n’a pas été vérifiée.")
    raw=html.encode("utf-8")
    if args.webkit_json:
        git_blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        payload=dict(schema="M05-GENERATED-WEBKIT/1",fixtures={"l06":dict(html=html,git_blob=git_blob)})
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__=="__main__":
    main()
