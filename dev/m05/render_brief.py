"""DEV-only comparison on a reviewed fixture. Never publish or cache live data."""
from html import escape
import json

from jarvis.core import Refusal
from jarvis.dashboard import _PILOT_CSS
from jarvis.document_bundle_fixture import Bound
from jarvis.m04_findings import reviewed_brief


def _need(condition):
    if not condition:
        raise Refusal("COMPARISON_UNAVAILABLE")


def _literal(query):
    # Quote exact literals. Make invisible controls visible, not executable.
    text = json.dumps(query, ensure_ascii=False)
    return escape("".join(c if c.isprintable() else c.encode("unicode_escape").decode("ascii")
                          for c in text))


def _n(value, one, many):
    return f"{value} {one if value in (0, 1) else many}"


def _page(report):
    labels = {"MET": ("met", "Seuil atteint"), "BELOW": ("below", "Sous le seuil"),
              "UNKNOWN": ("unknown", "À compléter")}
    paths = report["paths"]
    total = report["distinct_contents"]
    minimum = report["minimum_distinct_contents"]
    rows = report["findings"]
    parts = ['''<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Comparaison documentaire DEV</title><style>''', _PILOT_CSS, '''
body{font-size:16px;line-height:1.45;padding:16px;overflow-wrap:anywhere;background-color:#f1f5f8;color:#14243c}
header,article,footer,main,summary,details{display:block}
main{max-width:620px}h1{font-size:26px;line-height:1.2;margin:8px 0}
h2{font-size:20px;margin:6px 0;white-space:pre-wrap;word-break:break-word}
article{background-color:#fff;border:1px solid #d5dfe6;margin:10px 0;break-inside:avoid}
p,small,dt,footer{color:#41526b}p{margin:6px 0}small{font-size:14px}
header small{color:#0a5b63;font-weight:650}
.label{font-size:14px;font-weight:650}.met{color:#006753}.unknown{color:#8e4900}.below{color:#46577a}
.hint{border-color:#a75618}code{font:14px monospace;word-break:break-all}
summary{padding:12px 0;min-height:24px;cursor:pointer;color:#0a5b63}
summary:focus-visible{outline:2px solid #126f79;outline-offset:3px}
code span{display:inline-block}dt{margin-top:8px}dd{margin:0}
@supports (display:list-item){summary{display:list-item}}
</style></head><body><main>
<header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>
<h1>Comparaison documentaire</h1>''',
             f'<p>{_n(paths, "fichier", "fichiers")} · {_n(total, "contenu distinct", "contenus distincts")}</p>']
    if rows:
        parts.append(f'<p>Seuil : au moins <strong>{_n(minimum, "contenu", "contenus")}</strong> '
                     'par expression exacte, en respectant les majuscules.</p>')
        if total < paths:
            parts.append('<p>Les copies identiques ne comptent qu’une fois.</p>')
        parts.append('</header>')
    else:
        parts.append('</header><p>Aucune recherche demandée. Aucun résultat à compter.</p>')
    for finding in rows:
        css, label = labels[finding["verdict"]]
        low, high = finding["lower_bound"], finding["upper_bound"]
        quantity = str(low) if low == high else f"{low} à {high}"
        count = _n(len(finding["matching_paths"]), "fichier correspondant", "fichiers correspondants")
        parts.append(f'<article><div class="label {css}">{label}</div>'
                     f'<h2><bdi>{_literal(finding["query"])}</bdi></h2>'
                     f'<strong>{quantity} sur {total}</strong> · {count}')
        if low != high:
            pending = _n(high - low, "contenu non vérifié", "contenus non vérifiés")
            parts.append(f'<p>{pending} pour cette expression. Le nombre exact reste inconnu.</p>')
        elif high == 0:
            parts.append('<p>Aucune occurrence exacte dans cette sélection.</p>')
        parts.append('</article>')
    parts.append('<footer><p class="hint">Il s’agit de correspondances de texte, pas de sources '
                 'indépendantes ni de conclusions vérifiées.</p><small>Capture figée. '
                 'Mission non clôturée dans cet essai. État actuel et STOP inconnus.</small>'
                 '<details><summary>Références de l’essai</summary><dl>')
    for label, key in (("Tâche", "task_id"), ("Version des documents", "commit"),
                       ("Demande SHA-256", "request_digest"), ("Tentative", "attempt_id"),
                       ("Avis M06 SHA-256", "review_sha256")):
        val = report[key]
        chunks = "".join(f"<span>{escape(val[i:i+16])}</span>" for i in range(0, len(val), 16))
        parts.append(f'<dt>{label}</dt><dd><code>{chunks}</code></dd>')
    parts.append('</dl></details></footer></main></body></html>')
    return "".join(parts)


def render_brief(packet, review, *, bound, expected_profiled_fence, expected_attempt_id,
                 expected_review_sha256, minimum_contents):
    """For a controller with a preselected *whole-fixture* comparison only.

    The caller holds its policy and anchors outside the packet. A one-path
    selection is never such a grant. Do not pass an archived brief; recompute
    from the already-reviewed wires, without reading any document or claiming.
    Clear the old page first, discard on refusal and recheck before handoff.
    """
    try:
        _need(type(bound) is Bound)
        current = bound.describe()  # checks the active lease, STOP and the original selection
        _need(current["profiled_fence_sha256"] == expected_profiled_fence)
        report = reviewed_brief(packet, review, expected_profiled_fence=expected_profiled_fence,
                                expected_attempt_id=expected_attempt_id,
                                expected_review_sha256=expected_review_sha256,
                                minimum_contents=minimum_contents)
        _need(all(current[k] == packet[k] == review[k] for k in
                  ("objective_version", "envelope_sha256", "fence_sha256", "profiled_fence_sha256")))
        sources = current["sources"]
        _need([(s.path, s.blob_oid, s.sha256) for s in sources] ==
              [(p["path"], p["blob"], p["text_sha256"]) for p in packet["sources"]])
        _need([(s.path, list(s.queries)) for s in sources if s.queries] ==
              [(r["path"], r["find_many"]) for r in packet["observations"] if "find_many" in r])
        _need(report["minimum_distinct_contents"] == minimum_contents
              and report["review"] == "DEV_TEXT_REVIEWED" and report["authority_granted"] is False
              and report["task_finish"] == "NOT_EXECUTED" and report["semantic_claim"] == "UNKNOWN")
        html = _page(report)
        bound.assert_current()
        return html
    except Exception:
        raise Refusal("COMPARISON_UNAVAILABLE") from None
