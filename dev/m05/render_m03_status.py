"""M05 DEV · Render a current M03 status snapshot without retaining old content."""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
from pathlib import Path
import runpy
import sys


HERE = Path(__file__).resolve().parent
RECEIPT = runpy.run_path(str(HERE/"render_m03_delivery.py"))
MAX = RECEIPT["MAX_INPUT"]
CSS = RECEIPT["CSS"]
MATCH = RECEIPT["match"]
REQUEST = RECEIPT["REQUEST"]
VALID = RECEIPT["validated"]
RENDER = RECEIPT["render"]
FIELDS = {"request_id", "status", "attempts", "stopped", "stop_epoch"}
LABELS = {
    "NOT_ADMITTED": ("Demande pas encore admise", "Aucun traitement ni résultat n’est confirmé."),
    "READ_REGISTERED_NO_RESULT": ("Aucun résultat disponible", "Une lecture est enregistrée. Aucun résultat n’a encore été remis."),
    "INTERRUPTED_NO_RESULT": ("Lecture interrompue", "Aucune remise n’a été enregistrée. Aucun ancien résultat n’est affiché."),
    "FAILED_NO_RESULT": ("Lecture non aboutie", "Aucune remise n’a été enregistrée. Aucun ancien résultat n’est affiché."),
    "STOPPED": ("Lecture suspendue", "Le STOP signalé empêche l’affichage de la remise."),
    "STOP_INVALIDATED": ("Tentative arrêtée", "Le changement de STOP a invalidé cette tentative."),
    "UNCONFIRMED": ("Résultat non confirmé", "La demande, la tentative ou l’état de lecture n’ont pas pu être confirmés."),
    "STALE": ("État trop ancien", "Un état plus récent est déjà connu. Cette réponse n’est pas affichée."),
    "RECEIPT_REQUIRED": ("Remise à vérifier", "Le résultat signalé n’est pas accompagné d’une remise vérifiée."),
}
KNOWN = {"DELIVERED","STOP_INVALIDATED","NOT_ADMITTED","READ_REGISTERED_NO_RESULT","INTERRUPTED_NO_RESULT","FAILED_NO_RESULT"}


def num(value):
    return type(value) is int and 0 <= value <= 2**53-1


def inspect(s, request, min_epoch):
    if (type(s) is not dict or set(s) != FIELDS or not MATCH(REQUEST, request)
            or s["request_id"] != request or not num(s["attempts"]) or not num(s["stop_epoch"])
            or type(s["stopped"]) is not bool or not num(min_epoch) or type(s["status"]) is not str
            or s["status"] not in KNOWN or (s["status"] == "NOT_ADMITTED") != (s["attempts"] == 0)):
        return "UNCONFIRMED"
    if s["stop_epoch"] < min_epoch:
        return "STALE"
    return "STOPPED" if s["stopped"] else s["status"]


def banner(state, request=None):
    title, explanation = LABELS[state]
    who = f"<p>Demande <strong>{escape(request)}</strong></p>" if request else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · État d’une demande DEV</title><style>{CSS}</style></head>
<body><main data-state="{state}"><header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>
<h1>{title}</h1>{who}</header><article><p>{explanation}</p></article>
<footer>Vue DEV d’un état reçu, sans surveillance ni relance automatique.</footer></main></body></html>"""


def render(bundle, request, min_epoch, binding=None):
    if type(bundle) is not dict or set(bundle) - {"snapshot", "receipt"}:
        return banner("UNCONFIRMED")
    s=bundle.get("snapshot")
    state=inspect(s, request, min_epoch)
    if state != "DELIVERED":
        return banner(state, request if state not in {"UNCONFIRMED","STALE"} else None)
    proof = bundle.get("receipt")
    if type(proof) is not dict or type(binding) is not dict or set(binding) != {"attempt", "plan_sha256","delivery_sha256"}:
        return banner("RECEIPT_REQUIRED", request)
    if not num(binding["attempt"]) or binding["attempt"] != s["attempts"]:
        return banner("RECEIPT_REQUIRED", request)
    try:
        raw = json.dumps(proof, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return RENDER(raw, request=request, attempt=binding["attempt"],
                      plan_pin=binding["plan_sha256"], delivery_pin=binding["delivery_sha256"])
    except (ValueError, KeyError, TypeError, RecursionError):
        return banner("RECEIPT_REQUIRED", request)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--request-id", required=True, help="Identity expected from the caller, not from the transport.")
    p.add_argument("--min-stop-epoch", required=True, type=int, help="Last STOP epoch the caller has already accepted.")
    p.add_argument("--attempt", type=int)
    p.add_argument("--plan-sha256")
    p.add_argument("--delivery-sha256")
    p.add_argument("--webkit-json", action="store_true", help="Pack only the rendered HTML for the local DEV test.")
    a=p.parse_args()
    require = RECEIPT["require"]
    try:
        raw = sys.stdin.buffer.read(2*MAX+1)
        require(len(raw)<=2*MAX)
        b = json.loads(raw.decode("utf-8"), object_pairs_hook=RECEIPT["exact_pairs"])
        binding=dict(attempt=a.attempt,plan_sha256=a.plan_sha256,delivery_sha256=a.delivery_sha256)
        output = render(b,a.request_id,a.min_stop_epoch,binding)
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
        output = banner("UNCONFIRMED")
    raw=output.encode("utf-8")
    if a.webkit_json:
        git_blob=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        payload=dict(html=output,git_blob=git_blob)
        raw=json.dumps(payload,ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__=="__main__":
    main()
