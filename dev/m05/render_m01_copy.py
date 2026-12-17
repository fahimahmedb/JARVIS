"""M05 DEV · Render an ordinary-service copy result bound to an exact receipt.

This local, inert preview never reads document bodies or contacts a service.
Receipt provenance is supplied independently by the verified caller.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import runpy
import sys


SHARED = runpy.run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
HEX40 = SHARED["HEX40"]
HEX64 = SHARED["HEX64"]
MATCH = SHARED["match"]
REQUIRE = SHARED["require"]
SPLIT = SHARED["split_pin"]
CSS = SHARED["CSS"]
FIELDS = {"scope","commit","mode","observations","results","runtime_producer","external_effects","oracle_writes"}
DOC_FIELDS = {"path","blob","source_sha256","bytes","task_id","generation","queries"}
QUERY_FIELDS = {"query","matching_lines","evidence_sha256"}
PATHS = ("ROADMAP.md","MANDAT.md")
WORDS = ("M03","INT01")
EXPECTED_OBS=("two_real_project_files_yield_bound_local_find_receipts","other_path_receipt_refused","changed_capture_bytes_refused")


def number(x,minimum=0):
    return type(x) is int and minimum<=x<=2**53-1


def verified(raw,expected_commit,expected_sha256):
    REQUIRE(type(raw) is bytes and 0<len(raw)<=65536 and MATCH(HEX40,expected_commit)
            and MATCH(HEX64,expected_sha256) and hashlib.sha256(raw).hexdigest()==expected_sha256)
    value=json.loads(raw.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])
    REQUIRE(type(value) is dict and set(value)==FIELDS and value["scope"]=="jarvis-ordinary-document-copy"
            and value["mode"]=="CLOSED_REAL_PROJECT_COPY" and value["commit"]==expected_commit
            and value["observations"]==list(EXPECTED_OBS) and value["runtime_producer"]=="NOT_ADMITTED"
            and type(value["external_effects"]) is int and value["external_effects"]==0
            and type(value["oracle_writes"]) is int and value["oracle_writes"]==0)
    rows=value["results"]
    REQUIRE(type(rows) is list and len(rows)==len(PATHS))
    tasks=set()
    for doc,path in zip(rows,PATHS):
        REQUIRE(type(doc) is dict and set(doc)==DOC_FIELDS and doc["path"]==path
                and MATCH(HEX40,doc["blob"]) and MATCH(HEX64,doc["source_sha256"])
                and MATCH(HEX64,doc["task_id"]) and number(doc["bytes"],1) and number(doc["generation"],1))
        REQUIRE(doc["task_id"] not in tasks)
        tasks.add(doc["task_id"])
        queries=doc["queries"]
        REQUIRE(type(queries) is list and len(queries)==len(WORDS))
        for query,word in zip(queries,WORDS):
            REQUIRE(type(query) is dict and set(query)==QUERY_FIELDS and query["query"]==word
                    and MATCH(HEX64,query["evidence_sha256"]) and number(query["matching_lines"])
                    and query["matching_lines"]<=doc["bytes"])
    return rows


def render(raw,commit,sha):
    docs=verified(raw,commit,sha)
    blocks=[]
    for doc in docs:
        findings="".join(f"<dt>{escape(q['query'])}</dt><dd>{q['matching_lines']} "
                         +("ligne" if q["matching_lines"]==1 else ("ligne correspondante" if q["matching_lines"]==0 else "lignes correspondantes"))
                         +"</dd>" for q in doc["queries"])
        proofs="".join(f"<dt>{escape(q['query'])}</dt><dd>{SPLIT(q['evidence_sha256'])}</dd>" for q in doc["queries"])
        path=escape(doc["path"])
        blocks.append(f'<article><h2>{path}</h2><dl>{findings}</dl><details><summary>Preuves pour {path}</summary><dl>{proofs}</dl></details></article>')
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Résultat sur copies DEV</title><style>{CSS}</style></head>
<body><main><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>Recherches sur deux documents JARVIS</h1>
<p>Résultats de l’essai sur des copies figées au commit <code>{escape(commit[:8])}</code>.</p>
<p>Une absence de correspondance vaut zéro, pas une panne. Ce sont des recherches littérales.</p></header>
{"".join(blocks)}
<footer>Pas de lecture actuelle ni de mission déposée par le service. Aucun résultat n’est arrivé par le canal privé.</footer></main></body></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-sha256",required=True)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--webkit-json",action="store_true")
    args=parser.parse_args()
    try:
        html=render(sys.stdin.buffer.read(65537),args.commit,args.receipt_sha256)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Copie non affichée : l’identité ou le format du reçu ne correspond pas.")
    raw=html.encode("utf-8")
    if args.webkit_json:
        git_blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        payload=dict(schema="M05-GENERATED-WEBKIT/1",fixtures={"copies":dict(html=html,git_blob=git_blob)})
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__=="__main__":
    main()
