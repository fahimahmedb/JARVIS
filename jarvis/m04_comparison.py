"""Offline French comparison of two explicit markers, not semantic adjudication.

Only format an in-process M04 brief, never a caller-submitted packet or a grant.
No reads, rendering of source excerpts, status changes, or implied clearance.
"""
from __future__ import annotations

from .core import Refusal
from .memory import valid_document_query


def check_pair(terms):
    # A query such as 'admis' inside 'non admis' would guarantee a misleading hit.
    if not (2 <= len(terms) <= 4 and len(set(terms)) == len(terms)
            and all(valid_document_query(q) and q.strip() for q in terms)
            and terms[0] not in terms[1] and terms[1] not in terms[0]):
        raise Refusal("M04_CONTRAST_REQUIRES_SEPARATE_MARKERS")


def _headline(a, b):
    # Even a single minority hit must be kept, independently of the threshold.
    if a["lower_bound"] and b["lower_bound"]:
        return ("À rapprocher : les deux libellés apparaissent. Ne pas décider à la majorité.",
                "Comparer les dates, le périmètre et l’autorité des passages cités.")
    if any(item["lower_bound"] == 0 < item["upper_bound"] for item in (a, b)):
        return ("Comparaison incomplète : au moins un libellé reste à vérifier.",
                "Repérer les chemins non interrogés avant toute conclusion.")
    if a["lower_bound"] or b["lower_bound"]:
        which = "Premier" if a["lower_bound"] else "Second"
        return (which + " libellé seul repéré dans cette sélection.",
                "Relire son contexte ; l’autre état peut être formulé différemment.")
    return ("Aucun des deux libellés n’a été trouvé.",
            "Vérifier le choix des termes et des pièces, sans en déduire une absence de fait.")


def _references(item):
    for ref in item["references"]:
        numbers = ",".join(str(number) for number in ref["lines_shown"])
        missing = ref["lines_omitted"]
        suffix = "" if not missing else f" (+{missing} non affichée{'s' if missing > 1 else ''})"
        yield ref["path"] + ":" + numbers + suffix


def compare_fr(brief):
    """For the trusted offline pilot or an explicitly admitted aggregate DEV fixture."""
    scope = {
        ("NO_INDEPENDENT_REVIEW", "LOCAL_MAIN_ONLY"): "copie locale, sans revue indépendante",
        ("NO_INDEPENDENT_REVIEW", "HISTORICAL_CAPTURE_ONLY"): "capture historique, sans revue indépendante",
        ("DEV_TEXT_REVIEWED", None): "essai DEV synthétique, revue de texte par chemin",
    }.get((brief["review"], brief.get("mode")))
    if not (scope and brief["authority_granted"] is False
            and brief["independence"] == brief["semantic_claim"] == "UNKNOWN"
            and brief["task_finish"] == "NOT_EXECUTED"):
        raise Refusal("M04_CONTRAST_OFFLINE_ONLY")
    items = brief["findings"]
    check_pair([item["query"] for item in items])
    title, action = _headline(items[0], items[1])
    paths, distinct = brief["paths"], brief["distinct_contents"]
    context = f"{paths} chemin{'s' if paths > 1 else ''} ; "
    context += (f"{distinct} contenus distincts" if distinct > 1 else "1 contenu distinct")
    result = [title, f"{brief['project']} @ {brief['commit']} | {scope}",
              f"{context}. Seuil littéral : {brief['minimum_distinct_contents']}.",
              "Recherche littérale sensible à la casse ; actualité distante non vérifiée."]
    verdict = {"MET": "seuil atteint", "BELOW": "seuil non atteint", "UNKNOWN": "seuil indéterminé"}
    for i, item in enumerate(items, 1):
        a, b = item["lower_bound"], item["upper_bound"]
        prefix = str(i) if i <= 2 else "Complément " + str(i - 2)
        count = str(a) if a == b else f"de {a} à {b}"
        unit = "contenu" if b < 2 else "contenus"
        # repr escapes control, format and line-separator characters in a search term.
        result.append(f"{prefix}. {item['query']!r} : {count} {unit}, {verdict[item['verdict']]}.")
        if item["references"]:
            result.append("   Lignes LF : " + " ; ".join(_references(item)))
        if item["not_requested_paths"]:
            result.append("   Non interrogés : " + ", ".join(item["not_requested_paths"]))
    result += ["Suite : " + action,
               "Limites : sens non vérifié, indépendance inconnue, aucune autorisation déduite."]
    return "\n".join(result)
