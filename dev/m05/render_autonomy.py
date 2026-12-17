"""Read the actual five-order synthetic control pass without adding a route."""
from __future__ import annotations

import argparse
from html import escape
import json
import re
import sys

from jarvis.core import Refusal, canonical, digest
from jarvis.dashboard import _PILOT_CSS
from tools.m03_autonomy_dev import PLAN, run


_TOP = set("result leases verified_after_reopen review_count receipt_count events same_process_second_poll_steps real_service".split())
_RESULT = set("boundary steps unattempted blocked consumed authority_granted live_mission_finish".split())
_BASE = set("project task_id priority previous_turn status reason observation".split())
_DONE = _BASE | set("archive_sha256 attempt_id review_sha256 observations cited_paths findings".split())
_BLOCK = _BASE | {"stage"}
_HOME = {"analysis": "Analyse", "integration": "Intégration", "operations": "Opérations"}
_VERDICTS = {"MET": "au seuil", "BELOW": "sous le seuil", "UNKNOWN": "indéterminé"}
_HEX = re.compile("[0-9a-f]{64}")
_PLAN = {(project, priority) for project, priorities in PLAN.items() for priority in priorities}


def _need(condition):
    if not condition:
        raise Refusal("AUTONOMY_VIEW_UNAVAILABLE")


def _fields(value, keys):
    return type(value) is dict and value.keys() == keys


def _integer(value, low=0, high=200):
    return type(value) is int and low <= value <= high


def _pin(value):
    return type(value) is str and _HEX.fullmatch(value) is not None


def _verified_pass(report):
    """Check a closed fixture report, never a current queue or authentication."""
    _need(_fields(report, _TOP) and report["real_service"] is False
          and _integer(report["leases"], 1) and _integer(report["events"], 1, 2000)
          and all(_integer(report[k]) for k in ("verified_after_reopen", "review_count", "receipt_count",
                                                "same_process_second_poll_steps"))
          and report["same_process_second_poll_steps"] == 0)
    result = report["result"]
    _need(_fields(result, _RESULT) and result["authority_granted"] is False
          and result["live_mission_finish"] == "NOT_EXECUTED"
          and result["boundary"] == "NO_REMAINING_FIXTURE_ORDER"
          and _integer(result["consumed"]) and type(result["blocked"]) is list
          and _integer(result["unattempted"]) and result["unattempted"] == 0)
    steps = result["steps"]
    _need(type(steps) is list and len(steps) == len(_PLAN) == report["leases"])
    _need(report["events"] >= report["leases"] + report["receipt_count"])
    seen, attempts, reviews, archives = set(), set(), set(), set()
    observed, last, blocked = set(), {}, []
    for sequence, item in enumerate(steps, 1):
        _need(type(item) is dict and _BASE.issubset(item.keys()))
        project, ident, priority = item["project"], item["task_id"], item["priority"]
        _need(type(project) is str and project in _HOME and _pin(ident) and ident not in seen
              and _integer(priority, 1) and (project, priority) in _PLAN
              and (project, priority) not in observed
              and _integer(item["previous_turn"], 0, sequence - 1)
              and item["previous_turn"] == last.get(project, 0))
        seen.add(ident)
        observed.add((project, priority))
        last[project] = sequence
        if item["status"] == "BLOCK":
            # Safe failure with no view or invented citation and no retry button.
            _need(_fields(item, _BLOCK)
                  and item["reason"] == "DOCUMENT_REVIEW_OR_CONSUMPTION_UNKNOWN"
                  and item["observation"] == "UNKNOWN" and item["stage"] == "M06")
            blocked.append(ident)
        else:
            _need(_fields(item, _DONE) and item["status"] == "DONE_VERIFIED"
                  and item["reason"] == "D04_DEV_LOCAL_CHECK_ONLY"
                  and item["observation"] == "DEV_REVIEWED_PREVIEW_RENDERED"
                  and _integer(item["observations"], 1, 128)
                  and _integer(item["cited_paths"], 1, 7)
                  and item["cited_paths"] <= item["observations"]
                  and _fields(item["findings"], set(_VERDICTS))
                  and all(_integer(n, 0, 28) for n in item["findings"].values())
                  and 0 < sum(item["findings"].values()) <= 28)
            for key, unique in (("attempt_id", attempts), ("review_sha256", reviews), ("archive_sha256", archives)):
                pin = item[key]
                _need(_pin(pin) and pin not in unique)
                unique.add(pin)
    _need(observed == _PLAN and result["blocked"] == sorted(blocked)
          and len(attempts) == result["consumed"] == report["review_count"]
          == report["receipt_count"] == report["verified_after_reopen"] == len(steps) - len(blocked))
    return steps


def _plural(n, word, plural):
    return f"{n} {word if n in (0, 1) else plural}"


def _pin_row(label, key):
    value = "".join(f"<span>{escape(key[i:i+16])}</span>" for i in range(0, len(key), 16))
    return f"<dt>{label}</dt><dd><code>{value}</code></dd>"


def render_batch(report):
    """Render a finished synthetic pass without dispatch, callback or extra read."""
    try:
        cases = _verified_pass(report)
        proof = digest(canonical(report).encode("utf-8"))
        count = report["verified_after_reopen"]
        suspended = len(report["result"]["blocked"])
        parts = ['''<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Passage autonome DEV</title><style>''', _PILOT_CSS, '''
body{font-size:16px;line-height:1.45;padding:16px;overflow-wrap:anywhere;background-color:#f1f5f8;color:#14243c}
header,article,footer,main,summary,details{display:block}
header small{color:#0a5b63;font-weight:650}main{max-width:640px}h1{font-size:26px;line-height:1.16;margin:8px 0}
h2{font-size:19px;color:#14243c;margin:6px 0}article{background-color:#fff;border:1px solid #d5dfe6;margin:10px 0}
p,small,dt,footer{color:#41526b}p{margin:6px 0}small{font-size:14px}
.badge{font-size:14px;font-weight:650}.observed{color:#006753}.blocked{color:#8e4900}
.hint{border-color:#a75618}code{font:14px monospace;word-break:break-all}
summary{padding:10px 0;min-height:26px;cursor:pointer;color:#0a5b63;font-weight:550}
summary:focus-visible{outline:2px solid #126f79;outline-offset:3px}
code span{display:inline-block}dt{margin-top:8px}dd{margin:0}
@supports (display:list-item){summary{display:list-item}}
</style></head><body><main>
<header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>
<h1>Passage autonome de cinq demandes</h1>''',
                 f'<p><strong>{_plural(count, "résultat local relu", "résultats locaux relus")}</strong> · '
                 f'{_plural(suspended, "demande bloquée", "demandes bloquées")}. Trois projets fictifs.</p>',
                 '<p>Aucun ordre neuf au second passage. Aucun dossier relancé.</p></header>',
                 '<section aria-label="Ordre observé des demandes" style="border:0;background:none;padding:0">']
        for seq, step in enumerate(cases, 1):
            stopped = step["status"] == "BLOCK"
            badge = "blocked" if stopped else "observed"
            state = "Demande bloquée" if stopped else "Contrôle local vérifié"
            parts.append(f'<article><div class="badge {badge}">{state}</div>'
                         f'<h2>{seq}. {_HOME[step["project"]]}</h2><p>Priorité {step["priority"]}.</p>')
            parts.append('<p>Premier passage de ce projet.</p>' if step["previous_turn"] == 0 else
                         f'<p>Dernier passage de ce projet : tour {step["previous_turn"]}.</p>')
            if stopped:
                parts.append('<p>La relecture M06 n’a pas permis de confirmer la remise. '
                             'Aucun résultat affiché pour cette demande. Pas de rejeu.</p>')
                summary = "Identité de la demande"
            else:
                findings = step["findings"]
                parts.append(f'<p>{_plural(step["cited_paths"], "source citée", "sources citées")} · '
                             f'{_plural(step["observations"], "observation locale", "observations locales")}.</p>')
                parts.append('<p>Comparaison de textes : '+', '.join(
                    f'{findings[key]} {label}' for key, label in _VERDICTS.items())+'.</p>')
                summary = "Références relues"
            parts.append(f'<details><summary>{summary}</summary><dl>')
            parts.append(_pin_row("Demande", step["task_id"]))
            if not stopped:
                for label, key in (("Tentative", "attempt_id"), ("Avis M06", "review_sha256"),
                                   ("Archive du contrôle local", "archive_sha256")):
                    parts.append(_pin_row(label, step[key]))
            parts.append('</dl></details></article>')
        parts.append('</section><footer><p class="hint">Cet essai ne qualifie aucun projet réel. '
                     'Les seuils concernent des correspondances de texte, pas une validation métier.</p>'
                     '<small>Capture figée. État courant, séance iPhone et reprise réelle non établis.</small>'
                     '<details><summary>Référence du compte rendu</summary><dl>')
        parts.append(_pin_row("Rapport canonique SHA-256", proof))
        parts.append('</dl></details></footer></main></body></html>')
        return "".join(parts)
    except Exception:
        raise Refusal("AUTONOMY_VIEW_UNAVAILABLE") from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", action="store_true",
                        help="include the HTML and report from the same synthetic pass")
    options = parser.parse_args()
    report = run()  # only this explicit CLI creates its own synthetic temporary repository
    markup = render_batch(report)
    if options.bundle:
        markup = canonical(dict(format="M05_SYNTHETIC_PASS_ONLY/1", report=report, html=markup,
                                 html_sha256=digest(markup.encode("utf-8")),
                                 report_sha256=digest(canonical(report).encode("utf-8"))))
    sys.stdout.buffer.write(markup.encode("utf-8"))


if __name__ == "__main__":
    main()
