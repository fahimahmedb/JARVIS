"""M05 DEV · Render the exact local M03 hardening witness without inflating its scope."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import runpy
import sys


S=runpy.run_path(str(Path(__file__).with_name("render_m03_delivery.py")))
PIN="cfb342d43dd2068a815fef448df9e3131625927137ab0fa5282436fb86d75486"
DELIVERY="ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7"
REPORT="cd3d34c99a399ddcf515c37a7153a18046c2811a91f7a7524b4506c5a801355a"
FIELDS={
    "schema","status","ambiguous_attempt","authority_granted","delivery_sha256","document_execution",
    "events","model_used","production_qualified","queue_attempts","queue_receipts","queue_task_id",
    "replay_worker_verified","source_report_sha256","stale_attempt_refused","stopped_worker_verified",
    "ticket_sha256","witness_sha256",
}


def render(raw,receipt_pin):
    require=S["require"]
    require(type(raw) is bytes and 0<len(raw)<=16384 and receipt_pin==PIN and hashlib.sha256(raw).hexdigest()==PIN)
    r=json.loads(raw.decode("utf-8"), object_pairs_hook=S["exact_pairs"])
    require(type(r) is dict and set(r)==FIELDS and r["schema"]=="JARVIS-M03-DEV-QUEUE-WITNESS/1"
            and r["status"]=="SYNTHETIC_PROOF_TICKET_VERIFIED_AND_RESTORED"
            and r["ambiguous_attempt"]=="QUARANTINED_AND_NOT_REPLAYED"
            and r["delivery_sha256"]==DELIVERY and r["source_report_sha256"]==REPORT
            and r["events"]==["SUBMITTED","STOP","RESUME","LEASED","DONE_VERIFIED"]
            and r["stale_attempt_refused"] is True)
    require(all(r[k] is False for k in ("authority_granted","document_execution","model_used","production_qualified")))
    require(all(type(r[k]) is int and r[k]==n for k,n in
                (("queue_attempts",1),("queue_receipts",1),("replay_worker_verified",0),("stopped_worker_verified",0))))
    require(S["encoded_digest"](r,"witness_sha256")==r["witness_sha256"])
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Reprise de la file DEV</title><style>{S['CSS']}</style></head>
<body><main><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>Reprise après un arrêt</h1><p>Deux cas distincts, testés sur la file de développement.</p></header>
<article><h2>Demande jamais commencée</h2><p>Elle a été prise en charge une seule fois après la reprise de la file.</p>
<dl><dt>Tentatives</dt><dd>{r["queue_attempts"]}</dd><dt>Reçus de la file</dt><dd>{r["queue_receipts"]}</dd></dl></article>
<article><h2>Tentative interrompue sans résultat certain</h2><p>Elle a été isolée. Aucun rejeu n’a eu lieu.</p>
<details><summary>Ce que la vérification ne prouve pas</summary>
<p>Ce témoin valide le comportement de la file. Il ne prouve ni une reprise du calcul documentaire,
ni une nouvelle lecture des documents, ni une livraison sur iPhone.</p></details></article>
<footer>Essai DEV historique. Aucun modèle n’a été appelé ; aucun état courant n’est affirmé.</footer></main></body></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-sha256",required=True)
    args=parser.parse_args()
    try:
        html=render(sys.stdin.buffer.read(16385),args.receipt_sha256)
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Reprise non affichée : témoin de file non reconnu.")
    sys.stdout.buffer.write(html.encode("utf-8"))


if __name__=="__main__":
    main()
