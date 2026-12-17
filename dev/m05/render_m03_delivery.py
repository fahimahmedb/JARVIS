"""M05 DEV · Render an M03 durable offline handoff already supplied by a trusted caller.

The caller supplies the expected identity independently and owns connectivity,
authentication and the live STOP/readback decision. This renderer never queries
the M03 store, dossier, model, browser session, or network.
"""
from __future__ import annotations

import argparse
import hashlib
from html import escape
import json
import re
import sys


SCHEMA = "JARVIS-M03-OFFLINE-DOSSIER-DELIVERY/1"
REPORT = "JARVIS-M03-MANUAL-READ-AND-REVIEW/1"
MAX_INPUT = 65_536
REQUEST = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
HEX64 = re.compile("[0-9a-f]{64}")
HEX40 = re.compile("[0-9a-f]{40}")
COUNTS = {
    "paths": "Fichiers", "distinct_contents": "Contenus distincts",
    "queries": "Questions", "references": "Références",
    "displayed_coordinates": "Repères affichés",
}
MODES = {"HISTORICAL_CAPTURE_ONLY": "Capture historique",
         "LOCAL_MAIN_ONLY": "Copie locale"}
SCOPE = {
    "schema": REPORT, "status": "LITERAL_FIELDS_RECOMPUTED", "project": "JARVIS",
    "semantic_claim": "UNKNOWN", "independent_authorship": "UNKNOWN",
    "summary_fr_reviewed": False, "profile_screen_reviewed": False,
    "remote_freshness": "NOT_ESTABLISHED_BY_THIS_COMMAND",
    "authority_granted": False, "mission_qualified": False,
    "task_finish": "NOT_EXECUTED", "model_used": False,
}
PINS = ("plan_sha256", "source_receipt_sha256", "handoff_sha256", "literal_review_sha256")
CSS = """body{margin:0;padding:16px;background:#f1f5f8;color:#14243c;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:640px;margin:auto}h1{font-size:clamp(24px,6vw,32px);line-height:1.15;margin:6px 0}
h2{font-size:19px;margin:6px 0}article{padding:14px;border:1px solid #d5dfe6;margin:12px 0;border-radius:12px;background:#fff}
p{margin:6px 0}small,dt,footer{color:#41526b}header small{color:#0a5b63;font-weight:650}
dl{margin:8px 0}dd{margin:0 0 8px}summary{min-height:26px;padding:10px 0;color:#0a5b63;cursor:pointer}
summary:focus-visible{outline:2px solid #126f79;outline-offset:3px}
code{font:14px monospace;word-break:break-all}code span{display:inline-block}"""


class Refusal(ValueError):
    pass


def require(ok):
    if not ok:
        raise Refusal("Remise non affichée : identité, périmètre ou format non confirmé.")


def exact_pairs(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out)
        out[key] = value
    return out


def encoded_digest(value, field):
    unsigned = {k: v for k, v in value.items() if k != field}
    raw = json.dumps(unsigned, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def match(pattern, value):
    return type(value) is str and bool(pattern.fullmatch(value))


def validated(raw, *, request, attempt, plan_pin, delivery_pin):
    require(type(raw) is bytes and 0 < len(raw) <= MAX_INPUT)
    require(match(REQUEST, request) and type(attempt) is int and 0 < attempt <= 2**53-1
            and match(HEX64, plan_pin) and match(HEX64, delivery_pin))
    packet = json.loads(raw.decode("utf-8"), object_pairs_hook=exact_pairs)
    require(type(packet) is dict and set(packet) == {"schema", "request_id", "attempt", "status", "report", "delivery_sha256"})
    require(packet["schema"] == SCHEMA and packet["status"] == "DELIVERED_OFFLINE_READ"
            and packet["request_id"] == request and type(packet["attempt"]) is int
            and packet["attempt"] == attempt and packet["delivery_sha256"] == delivery_pin)
    r = packet["report"]
    require(type(r) is dict and set(r) == set(SCOPE) | set(PINS) | {"counts", "commit", "mode", "report_sha256"})
    require(all(type(r[k]) is type(v) and r[k] == v for k, v in SCOPE.items()))
    require(type(r["mode"]) is str and r["mode"] in MODES and match(HEX40, r["commit"])
            and all(match(HEX64, r[k]) for k in PINS)
            and r["plan_sha256"] == plan_pin and match(HEX64, r["report_sha256"]))
    counts = r["counts"]
    require(type(counts) is dict and set(counts) == set(COUNTS) | {"bytes"}
            and all(type(n) is int and 0 <= n <= 2**53-1 for n in counts.values())
            and counts["distinct_contents"] <= counts["paths"])
    require(r["report_sha256"] == encoded_digest(r, "report_sha256")
            and delivery_pin == encoded_digest(packet, "delivery_sha256"))
    return r


def split_pin(value):
    return "<code>"+"".join("<span>"+value[i:i+16]+"</span>" for i in range(0,len(value),16))+"</code>"


def render(raw, *, request, attempt, plan_pin, delivery_pin):
    r = validated(raw, request=request, attempt=attempt, plan_pin=plan_pin, delivery_pin=delivery_pin)
    counters = "".join(f"<dt>{label}</dt><dd>{r['counts'][key]}</dd>" for key,label in COUNTS.items())
    proofs = "".join(f"<dt>{label}</dt><dd>{split_pin(pin)}</dd>" for label,pin in (
        ("Plan", plan_pin), ("Rapport", r["report_sha256"]), ("Remise", delivery_pin),
    ))
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Remise documentaire DEV</title><style>{CSS}</style></head>
<body><main><header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>
<h1>Remise documentaire relue</h1>
<p>{MODES[r['mode']]} · Demande <strong>{escape(request)}</strong> · tentative {attempt}</p>
<p>Résultat conservé. Aucune nouvelle lecture de la source.</p></header>
<article><h2>Ce qui a été compté</h2><dl>{counters}</dl>
<p>Ces chiffres décrivent des vérifications de forme, pas des conclusions métier.</p></article>
<article><h2>À ne pas en déduire</h2>
<p>La date de validité, le contenu métier et le STOP actuel ne sont pas établis par cette vue.</p>
<details><summary>Voir les empreintes de cette remise</summary><dl>{proofs}</dl></details></article>
<footer>Vue DEV hors ligne. Aucun accès au canal privé ni action possible.</footer></main></body></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request-id", required=True)
    parser.add_argument("--attempt", required=True, type=int)
    parser.add_argument("--plan-sha256", required=True)
    parser.add_argument("--delivery-sha256", required=True)
    parser.add_argument("--webkit-json", action="store_true", help="Emit the offline Mac test envelope instead of raw HTML.")
    args = parser.parse_args()
    try:
        html = render(sys.stdin.buffer.read(MAX_INPUT+1), request=args.request_id, attempt=args.attempt,
                      plan_pin=args.plan_sha256, delivery_pin=args.delivery_sha256)
    except (ValueError, KeyError, TypeError, RecursionError, UnicodeError):
        sys.exit("Remise non affichée : identité, périmètre ou format non confirmé.")
    raw = html.encode("utf-8")
    if args.webkit_json:
        git_blob = hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        payload = {"schema": "M05-GENERATED-WEBKIT/1", "fixtures": {"remise": {"html": html, "git_blob": git_blob}}}
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    sys.stdout.buffer.write(raw)


if __name__ == "__main__":
    main()
