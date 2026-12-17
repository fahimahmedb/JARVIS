"""M05 DEV · Render a published brief, or an explicit absence of publication.

This uses either the exact M04 receipt of a real Hermes agent path with a mock
provider or the exact local M03→M04 readback result. The view determines neither whether a mission failed nor whether
the service is available. An empty publication never inherits a prior brief.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys


HERE=Path(__file__).resolve().parent
BRIEF=runpy.run_path(str(HERE/"render_m04_documentary_brief.py"))
SHARED=BRIEF["SHARED"]
PIN="7315b2ab4c6941ffc97897c1c31fce84fca1e636d5a90bb16cf9c5a31213875f"
BRIDGE_PIN="5b280f2d56c9d2593c13dae8d2b3615a26bf642a215e4fcee51591de981f2318"
FIELDS={"scope","nominal","original_dossier_used","real_model_calls","wrong_references",
        "python","upstream","selected_tests","oracle_used","production_service_used"}
CASE_FIELDS={"lectures_preuves","preuves_permutees_refusees","publication","retrait_outil_confirme","tours_agent"}


def source(raw,expected_sha256):
    need=SHARED["require"]
    need(type(raw) is bytes and 0<len(raw)<=32_768 and expected_sha256 in (PIN,BRIDGE_PIN)
         and hashlib.sha256(raw).hexdigest()==expected_sha256)
    value=json.loads(raw.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])
    if expected_sha256==BRIDGE_PIN:
        need(type(value) is dict and set(value)=={"interrupted","network_deliveries","new_model_calls","nominal",
             "performed_attempts","scope","source_archive_absent_at_readback"}
             and value["scope"]=="LOCAL_HISTORICAL_SYNTHETIC_PROJECTION"
             and value["source_archive_absent_at_readback"] is True)
        need(all(type(value[k]) is int and value[k]==n for k,n in
                 (("performed_attempts",1),("network_deliveries",0),("new_model_calls",0))))
        for name in ("nominal","interrupted"):
            need(type(value[name]) is dict and set(value[name])=={"publication"})
        return "readback","interrupted",value
    need(type(value) is dict and set(value)==FIELDS and value["scope"]=="M04_HISTORICAL_EDITORIAL_BRIEF_ACTUAL_AGENT_MOCK_PROVIDER"
         and type(value["real_model_calls"]) is int and value["real_model_calls"]==0
         and value["upstream"]=="750c82d8c6ea29fe0d431cd71d4baef86692eb64")
    need(all(value[k] is False for k in ("original_dossier_used","oracle_used","production_service_used")))
    for name in ("nominal","wrong_references"):
        row=value[name]
        need(type(row) is dict and set(row)==CASE_FIELDS and row["retrait_outil_confirme"] is True)
    return "l06","wrong_references",value


def render(raw,case,expected_sha256):
    profile,empty_case,value=source(raw,expected_sha256)
    need=SHARED["require"]
    need(case in ("nominal",empty_case))
    selected=value[case]
    if case=="nominal":
        need(type(selected["publication"]) is dict)
        if profile=="l06":
            need(selected["preuves_permutees_refusees"] is False)
        encoded=(json.dumps(selected["publication"],sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()
        return BRIEF["render"](encoded,profile,BRIEF["PIN"][profile])
    need(selected["publication"] is None)
    if profile=="l06":
        need(selected["preuves_permutees_refusees"] is True)
    # No field from the nominal result is projected, not even a title or a count.
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Brief non disponible DEV</title><style>{SHARED['CSS']}</style></head>
<body><main data-brief-profile="unavailable"><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>Brief non disponible pour cette demande</h1></header>
<article><p>Aucun brief vérifié à afficher pour cette demande.</p></article>
<footer>Vue DEV. Aucun état de service actuel n’est déduit.</footer></main></body></html>"""


def render_pair(raw,expected_sha256):
    fixtures={}
    profile,empty_case,_=source(raw,expected_sha256)
    for name,case in ((profile,"nominal"),("unavailable",empty_case)):
        html=render(raw,case,expected_sha256)
        body=html.encode("utf-8")
        h=hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()
        fixtures[name]=dict(html=html,git_blob=h)
    return dict(schema="M05-GENERATED-WEBKIT/1",fixtures=fixtures)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-sha256",required=True)
    views=parser.add_mutually_exclusive_group(required=True)
    views.add_argument("--case",choices=("nominal","wrong_references","interrupted"))
    views.add_argument("--webkit-json",action="store_true")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(32769)
        if args.webkit_json:
            print(json.dumps(render_pair(raw,args.receipt_sha256),ensure_ascii=False))
        else:
            html=render(raw,args.case,args.receipt_sha256)
            sys.stdout.buffer.write(html.encode("utf-8"))
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Aucun brief affiché : le reçu de sélection n’a pas été vérifié.")


if __name__=="__main__":
    main()
