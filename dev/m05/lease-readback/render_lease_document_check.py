"""Display only the derived counters of an exact M03 authenticated DEV readback.

No route, credentials, mutation or settings. The caller verifies the receipt
via M03, supplies the trusted identity separately and owns the final STOP fence.
The HTML intentionally cannot represent a real document reading or delivery.
"""
from __future__ import annotations

import hmac
import re

VERSION = "JARVIS-M04-LEASE-DOCUMENT-CHECK/1"
BASIS = "LITERAL_FIELDS_RECOMPUTED"
AVAILABLE = "VERIFIED_DOCUMENT_RESULT_AVAILABLE"
TOTAL_LIMIT = 2_097_152 * 8
LABELS = {
    "documents": "Documents contrôlés",
    "queries": "Recherches littérales",
    "matched_terms": "Recherches avec au moins une occurrence",
    "distinct_matched_lines": "Lignes distinctes correspondantes",
    "total_occurrences": "Occurrences comptées",
}
SHA256 = re.compile(r"[a-f0-9]{64}")


def _identity(expected, envelope):
    return (
        type(expected) is str and 0 < len(expected) <= 128
        and expected.isascii()
        and type(envelope) is str and envelope.isascii()
        and hmac.compare_digest(expected, envelope)
    )


def _counters(envelope, expected_task_id, expected_receipt):
    if (type(envelope) is not dict
            or envelope.keys() != {"status", "task_id", "receipt_sha256", "result"}
            or envelope["status"] != AVAILABLE
            or not _identity(expected_task_id, envelope["task_id"])
            or not (type(expected_receipt) is str and SHA256.fullmatch(expected_receipt))
            or not _identity(expected_receipt, envelope["receipt_sha256"])):
        return None
    r = envelope["result"]
    if (type(r) is not dict or set(r) != {"schema", "status", *LABELS}
            or r["schema"] != VERSION or r["status"] != BASIS
            or any(type(r[k]) is not int or not 0 <= r[k] <= TOTAL_LIMIT for k in LABELS)):
        return None
    d, q, m, l, n = (r[k] for k in LABELS)
    if not (d == 7 and d <= q <= 8*d and m <= q and m <= n and l <= n):
        return None
    if (m == 0) != (n == 0) or (l == 0) != (n == 0):
        return None
    return tuple(r[k] for k in LABELS)


def render_document_check(envelope, *, expected_task_id, expected_receipt, authorized, decision_first=False, advice_lead=None):
    """Render a verified exact DEV readback or a single neutral view.

    Historical, missing, unauthorized or mismatched content never becomes a
    previous result or zero hits. The genuine zero-hit case remains a result.
    The surrounding publisher must keep auth/STOP consistent during emission.
    """
    counters = _counters(envelope, expected_task_id, expected_receipt) if authorized is True else None
    if counters is None:
        state, title = "unavailable", "Contrôle non disponible pour cette demande"
        body = "<p>Aucun résultat vérifié à afficher pour cette demande.</p>"
    else:
        state, title = "verified-dev", "Comptage documentaire vérifié"
        rows = "".join(f'<div><dt>{label}</dt><dd>{value:,}</dd></div>'.replace(",", "&#8239;")
                       for label, value in zip(LABELS.values(), counters))
        status = ("Aucune occurrence dans le périmètre des recherches effectuées."
                  if counters[-1] == 0 else
                  "Les comptages ont été recalculés indépendamment dans ce périmètre.")
        body = f"<p>{status}</p><dl>{rows}</dl><p>Ce contrôle littéral ne vaut pas analyse métier ni livraison en production.</p>"
    if decision_first and counters is not None and type(advice_lead) is str:
        # Only the server’s strict advice renderer creates these bytes. No
        # producer free text or browser field is accepted as markup.
        body = advice_lead + '<details><summary>Faits du contrôle documentaire</summary>' + body + '</details>'
    elif decision_first:
        if counters is None:
            decision = "Ne pas conclure sur ce dossier"
            body = ('<p><strong>Limite :</strong> aucun résultat vérifié n’est disponible pour cette demande.</p>'
                    '<p><strong>Décision attendue :</strong> aucune. Le travail de JARVIS ne dépend pas de cet écran.</p>')
        else:
            decision = ("Ne pas conclure à l’absence des termes hors du périmètre"
                        if counters[-1]==0 else "Retenir le comptage pour les pièces vérifiées")
            body = ('<p><strong>Limite :</strong> sept pièces fictives, lecture littérale seulement. '
                    'Ni analyse métier ni réception en production attestées.</p>'
                    '<p><strong>Décision attendue :</strong> aucune action depuis cette vue. '
                    'Pour juger le résultat, ouvrir sa justification.</p>'
                    f'<details><summary>Justification autorisée</summary>{body}</details>')
        body = f'<p><strong>Recommandation :</strong> {decision}.</p>{body}'
    return ("""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Contrôle documentaire DEV</title>
<style>body{margin:0;padding:16px;color:#14243c;background:#f1f5f8;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:640px;margin:auto}h1{font-size:clamp(23px,6vw,32px);line-height:1.15}dl div{padding:10px 0;border-top:1px solid #8797a8}
dt{font-weight:600}dd{margin:0;color:#12534a;font-weight:650;font-variant-numeric:tabular-nums}
small{font-weight:600}</style></head>"""
            + f'<body><main data-check-profile="{state}"><small>JARVIS / ESSAI DE DÉVELOPPEMENT, DONNÉES FICTIVES</small>'
            + f'<h1>{title}</h1>{body}</main></body></html>\n').encode("utf-8")
