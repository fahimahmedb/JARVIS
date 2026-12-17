"""M05 DEV · Render M01's local worker observability receipt, not a live status.

The worker signal is separate from task resumption and delivery. A historical
snapshot cannot make the UI assert that the service is currently available.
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
PIN="d959def3d6c2ea37ccfc96fde3820c2e754e9bdda90f52fed6695b6ab40aa9fd"
COMMIT="140a8675c4dabe33fc54e55e479613f9bb9f902d"
TOP={"after_receipt","after_stop","before_receipt","exact_local_receipts",
     "no_production_or_phone_reception","refused_stale_and_wrong_pid","scope","worker_commit"}
SIGNAL={"availability","scope","task_delivery","task_resume"}
STEPS={
    "before_receipt":("Processus observé avant le résultat",0),
    "after_receipt":("Processus observé après un résultat local",1),
    "after_stop":("Arrêt observé après STOP",None),
    "unknown":("Signal de présence non confirmé",None),
}


def verified(raw,expected_sha256):
    require=SHARED["require"]
    require(type(raw) is bytes and 0<len(raw)<=16384 and expected_sha256==PIN
            and hashlib.sha256(raw).hexdigest()==expected_sha256)
    value=json.loads(raw.decode("utf-8"), object_pairs_hook=SHARED["exact_pairs"])
    require(type(value) is dict and set(value)==TOP and value["worker_commit"]==COMMIT
            and value["scope"]=="synthetic receipt and actual local scheduler heartbeat only"
            and value["no_production_or_phone_reception"] is True
            and value["refused_stale_and_wrong_pid"] is True
            and type(value["exact_local_receipts"]) is int and value["exact_local_receipts"]==1)
    for name in ("before_receipt","after_receipt","after_stop"):
        signal=value[name]
        count=STEPS[name][1]
        keys=SIGNAL|({"worker_local_completions"} if count is not None else set())
        require(type(signal) is dict and set(signal)==keys and signal["scope"]=="local DEV worker heartbeat only"
                and signal["task_resume"]==signal["task_delivery"]=="NOT_ESTABLISHED"
                and signal["availability"]==("STOPPED" if count is None else "OBSERVED_ACTIVE"))
        if count is not None:
            require(type(signal["worker_local_completions"]) is int and signal["worker_local_completions"]==count)
    return value


def render(raw,expected_sha256,stage):
    value=verified(raw,expected_sha256)
    SHARED["require"](stage in STEPS)
    title,k=STEPS[stage]
    copy=(
        ("Le planificateur local donnait signe de vie, même sans traitement terminé." if k==0 else
         "Une preuve locale de test a été enregistrée. Elle ne contient pas de remise au destinataire.") if k is not None
        else ("L’arrêt du processus a été observé dans l’essai." if stage=="after_stop" else
              "Le contrôle a refusé une observation trop ancienne et une observation liée à un autre processus.")
    )
    count=(f'<dt>Résultats locaux de test</dt><dd data-local="{value[stage]["worker_local_completions"]}">{k}</dd>'
           if k is not None else "")
    css=SHARED["CSS"]
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Présence du service pendant l’essai</title><style>{css}</style></head>
<body><main data-observation="{escape(stage)}"><header><small>JARVIS / ESSAI DE DÉVELOPPEMENT HORS LIGNE</small>
<h1>{title}</h1><p>Observation de l’essai, pas un état en direct.</p></header>
<article><p>{copy}</p><dl>{count}<dt>Reprise d’une tâche</dt><dd>Non démontrée</dd>
<dt>Remise sur iPhone</dt><dd>Non démontrée</dd></dl></article>
<article><details><summary>Pourquoi les trois mesures sont séparées</summary>
<p>La présence du service indique qu’un processus local a été observé. La reprise et la remise exigent leurs propres preuves.</p></details></article>
<footer>Vue DEV distincte d’une demande ou de son résultat. Aucun contrôle du téléphone.</footer></main></body></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt-sha256",required=True)
    views=parser.add_mutually_exclusive_group(required=True)
    views.add_argument("--stage",choices=tuple(STEPS))
    views.add_argument("--webkit-json",action="store_true",help="Pack the four inert DEV views.")
    args=parser.parse_args()
    try:
        raw=sys.stdin.buffer.read(16385)
        if args.stage:
            html=render(raw,args.receipt_sha256,args.stage)
            sys.stdout.buffer.write(html.encode("utf-8"))
        else:
            fixtures={}
            for name in STEPS:
                html=render(raw,args.receipt_sha256,name)
                body=html.encode("utf-8")
                blob=hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()
                fixtures[name]=dict(html=html,git_blob=blob)
            print(json.dumps({"schema":"M05-GENERATED-WEBKIT/1","fixtures":fixtures},ensure_ascii=False))
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        sys.exit("Présence non affichée : le reçu de l’essai n’est pas reconnu.")


if __name__=="__main__":
    main()
