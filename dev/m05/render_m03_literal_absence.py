"""M05 DEV · Render M03's proven historical literal absence, or hide a held result.

This is a view of already-reduced evidence, not a document read, a new attempt,
or an authority/STOP decision. The producer's withheld state never reveals the
old result even if the caller still has it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys


SHARED=runpy.run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
PIN="9c1e6236286ba9358a68ccaab5c62cfc8e5120ee5caff12e4228863d4159ce7c"
PROOF_SCHEMA="JARVIS-M03-D04-LITERAL-ABSENCE/1"
PROOF_FIELDS={
    "schema","status","attempt_id","authority_granted","citations","envelope_sha256","generation",
    "literals_checked","live_mission_finish","matched_lines","no_retry","objective_version","observations_sha256",
    "origin_sha256","paths","profiled_fence_sha256","project","queue_contract_sha256","report_sha256",
    "request_digest","review_sha256","scope_sha256","semantic_claim","source_commit","task_finish","task_id",
}
EXEC=("BLOCK","D04_LITERAL_ABSENCE_REVIEWED_NO_FINISH")
CONTROL={"status":"DEV_NEGATIVE_WITHHELD","stage":"READBACK","authority_granted":False,"live_mission_finish":"NOT_EXECUTED"}
STATES={
    "absence":("Aucune occurrence dans les recherches couvertes","Les recherches littérales couvertes n’ont trouvé aucune occurrence."),
    "withheld":("Lecture suspendue","Aucun résultat n’est affiché dans cet état."),
}


def read(raw):
    SHARED["require"](type(raw) is bytes and 0<len(raw)<=32_768)
    return json.loads(raw.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])


def history(raw,expected_sha256):
    require=SHARED["require"]
    packet=read(raw)
    require(expected_sha256==PIN and hashlib.sha256(raw).hexdigest()==expected_sha256)
    require(type(packet) is dict and set(packet)=={"scope","historical_readback","observation","execution"}
            and packet["scope"]=="SYNTHETIC_D04_ONLY" and packet["historical_readback"] is True)
    o=packet["observation"]; e=packet["execution"]
    require(type(o) is dict and set(o)==PROOF_FIELDS and type(e) is dict and set(e)=={"status","reason","task_id"}
            and (e["status"],e["reason"])==EXEC and e["task_id"]==o["task_id"]
            and o["schema"]==PROOF_SCHEMA and o["status"]=="DEV_REQUESTED_LITERALS_ABSENT"
            and o["authority_granted"] is False and o["no_retry"] is True and o["semantic_claim"]=="UNKNOWN"
            and o["task_finish"]==o["live_mission_finish"]=="NOT_EXECUTED")
    require(all(type(o[k]) is int and o[k]==n for k,n in
                (("paths",3),("literals_checked",3),("matched_lines",0),("citations",0))))
    require(SHARED["encoded_digest"](o,"report_sha256")==o["report_sha256"])
    return o["paths"],o["literals_checked"],o["matched_lines"]


def withheld(raw):
    value=read(raw)
    SHARED["require"](type(value) is dict)
    signal=value.get("document_observation")
    SHARED["require"](type(signal) is dict and set(signal)==set(CONTROL) and signal==CONTROL
                      and signal["authority_granted"] is False)
    # Never read or echo any other keys; in particular, not the execution reason.


def render(raw,mode,expected_sha256=None):
    if mode=="history":
        paths,queries,count=history(raw,expected_sha256)
        title,body=STATES["absence"]
        detail=(f'<dl data-literal-counts><dt>Pièces couvertes</dt><dd>{paths}</dd>'
                f'<dt>Recherches couvertes</dt><dd>{queries}</dd>'
                f'<dt>Occurrences</dt><dd>{count}</dd></dl>'
                '<details><summary>Ce que ce résultat ne veut pas dire</summary>'
                '<p>Cette absence ne couvre que les recherches effectuées. Elle ne démontre ni une panne, ni une conclusion métier, ni une mission terminée. Aucun rejeu n’est indiqué.</p></details>')
        case="absence"
    else:
        SHARED["require"](mode=="withheld")
        withheld(raw)
        title,body=STATES["withheld"]
        detail=""
        case="withheld"
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Lecture couverte DEV</title><style>{SHARED['CSS']}</style></head>
<body><main data-observation="{case}"><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>{title}</h1></header><article><p>{body}</p>{detail}</article>
<footer>Vue DEV. Aucun état de service actuel n’est déduit.</footer></main></body></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",required=True,choices=("history","withheld"))
    parser.add_argument("--receipt-sha256")
    parser.add_argument("--webkit-json",action="store_true")
    args=parser.parse_args()
    try:
        html=render(sys.stdin.buffer.read(32769),args.mode,args.receipt_sha256)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Aucun résultat affiché : le périmètre de la recherche ou du masquage n’est pas confirmé.")
    raw=html.encode("utf-8")
    if args.webkit_json:
        git_blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        payload=dict(html=html,git_blob=git_blob)
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__=="__main__":
    main()
