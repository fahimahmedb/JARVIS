"""DEV acceptance preview for one business question, not a route or authorizer."""
from __future__ import annotations

import re
from dev.m04.scoped_documentary_advice import SCHEMA

_SCOPE="FIXTURE_SYNTHETIQUE_DEV"
_LIMIT="Ce dossier est fictif. Il n’établit ni l’usage réel de git.source, ni sa disponibilité actuelle."
_FIELDS={"schema","perimetre","outil","etat_du_test","usage_observe",
         "disponibilite_actuelle","action","avis","justifications"}
_STATES={
    "NON_ETABLI": (
        "RETROUVER_PREUVE_DE_TEST",
        "Le dossier mentionne une exigence, mais ne montre aucun résultat de test pour git.source.",
        "Chercher le reçu d’un test de git.source avant de conclure.",
        {("PLAN","SPECIFIE")},
    ),
    "POSITIF_CONSIGNE": (
        "VERIFIER_USAGE_SUR_UNE_DEMANDE_ADMISE",
        "Le dossier contient un résultat positif archivé pour git.source.",
        "Pour établir l’usage, faire autoriser une demande distincte et vérifier un appel et son retour sur la même tentative.",
        {("TEST","PASS")},
    ),
    "ECHEC_CONSIGNE": (
        "EXPLIQUER_ECHEC_CONSIGNE",
        "Le dossier contient un échec archivé pour git.source, pas la preuve d’une panne actuelle.",
        "Vérifier quelle version et quelles conditions du test sont documentées, puis chercher la cause de l’échec.",
        {("TEST","FAIL")},
    ),
    "IDENTITE_CONTRADICTOIRE": (
        "VERIFIER_IDENTITE_DU_JOURNAL",
        "Deux mentions s’opposent sur git.source, mais elles ne prouvent pas deux exécutions distinctes.",
        "Vérifier à quelle exécution appartient chaque mention avant de comparer des résultats ou d’annoncer un état.",
        {("TEST","FAIL"),("TEST","PASS")},
    ),
    "RESULTATS_CONTRADICTOIRES": (
        "RECONCILIER_LES_RESULTATS_CONSIGNES",
        "Les résultats archivés sur git.source se contredisent : un test positif et un négatif.",
        "Vérifier si les deux résultats concernent la même version et les mêmes conditions. Si cela reste inconnu, ne pas conclure.",
        {("TEST","FAIL"),("TEST","PASS")},
    ),
}


def preview_from_verified_question(view):
    """Format the fixture result already verified by M03; never publish from it.

    This preview carries no receipt identities and is not an authority or a
    general renderer. An unsupported or unbound view cannot become an advice.
    """
    if (type(view) is not dict or set(view)!=_FIELDS or view["schema"]!=SCHEMA
            or view["perimetre"]!=_SCOPE or view["outil"]!="git.source"
            or view["usage_observe"]!="NON_ETABLI"
            or view["disponibilite_actuelle"]!="NON_VERIFIEE"
            or type(view["etat_du_test"]) is not str):
        return None
    state=_STATES.get(view["etat_du_test"])
    if state is None:
        return None
    action, conclusion, next_step, claims=state
    rows=view["justifications"]
    if view["action"]!=action or type(rows) is not list or not 1<=len(rows)<=2:
        return None
    covered=set()
    used=set()
    evidence=[]
    for row in rows:
        if type(row) is not dict or set(row)!={"ref","stage","constat"}:
            return None
        ref=row["ref"]
        if (type(ref) is not dict or set(ref)!={"source","ligne"}
                or type(ref["source"]) is not str or re.fullmatch(r"E0[1-4]",ref["source"]) is None
                or type(ref["ligne"]) is not int or not 1<=ref["ligne"]<=99999
                or type(row["stage"]) is not str or type(row["constat"]) is not str):
            return None
        material=(row["stage"],row["constat"])
        coordinate=(ref["source"],ref["ligne"])
        if material not in claims or material in covered or coordinate in used:
            return None
        covered.add(material)
        used.add(coordinate)
        evidence.append(dict(renvoi=f"J{len(evidence)+1}",nature=row["stage"],constat=row["constat"]))
    if covered!=claims:
        return None
    return dict(tool="git.source",etat=view["etat_du_test"],conclusion=conclusion,
                preuves=evidence,limite=_LIMIT,prochaine_action=dict(code=action,texte=next_step),
                autorise_execution=False)
