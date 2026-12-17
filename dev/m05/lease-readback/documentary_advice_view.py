"""M05 DEV display of a server-verified M04 advice. No authority by itself."""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from jarvis.core import Refusal, canonical

SCHEMA="JARVIS-M04-BOUND-ADVICE-VIEW/1"
LIMIT="Contrôle sur pièces fictives : une preuve de test n’atteste ni usage réel ni disponibilité actuelle."
SCOPE="FIXTURE_SYNTHETIQUE_DEV"
TOOLS={"git.manifest","git.source","python.syntax","task.verify","project.status"}
VERIFY="USAGE_REEL_NON_ETABLI"
RECONCILE="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
RETEST="RETEST_AFTER_ARCHIVED_FAILURE"
NO_TEST="TEST_NOT_ESTABLISHED"
ACTION_TEXT={
    VERIFY:"Vérifier l’usage de git.source sur une demande autorisée avant de le déclarer opérationnel.",
    RECONCILE:"Ne pas conclure sur git.source : réconcilier d’abord les deux résultats contradictoires.",
    RETEST:"Identifier la cause de l’échec archivé de git.source, puis refaire le test avant tout pilote.",
    NO_TEST:"Retrouver une preuve de test de git.source, ou faire un test si aucune preuve n’est disponible.",
}
OUTCOME_TEXT={
    "PASS":"Un résultat positif est consigné pour git.source.",
    "FAIL":"Un résultat négatif est consigné pour git.source.",
    "SPECIFIE":"Le plan spécifie git.source. Aucun test de cet outil n’est établi dans la preuve consultée.",
}
# A server-verified status selects controlled display text, never raw producer
# prose. Missing test evidence is supported by a plan, never a borrowed TEST.
SUPPORTED={
    (VERIFY,"POSITIF_CONSIGNE"):(VERIFY,"TEST",{"PASS"}),
    (RECONCILE,"RESULTATS_CONTRADICTOIRES"):(RECONCILE,"TEST",{"PASS","FAIL"}),
    (VERIFY,"ECHEC_CONSIGNE"):(RETEST,"TEST",{"FAIL"}),
    (VERIFY,"NON_ETABLI"):(NO_TEST,"PLAN",{"SPECIFIE"}),
}
SHA=re.compile(r"[a-f0-9]{64}")
ALIAS=re.compile(r"E0[1-4]")

@dataclass(frozen=True)
class AdvicePresentation:
    # Private proof revision: never render, serialize or log it.
    version: str = field(repr=False)
    decision: str
    cited_results: tuple[str,...]
    layer: str

def valid_ref(row):
    return (type(row) is dict and row.keys()=={"source","ligne"}
            and type(row["source"]) is str and ALIAS.fullmatch(row["source"])
            and type(row["ligne"]) is int and 1<=row["ligne"]<=99999)

def present(admitted, native_readback):
    """Project the exact returned server advice, not fixture HTML or client data."""
    try:
        if (admitted.status!="BOUND_M04_ADVICE"
                or canonical(admitted.readback)!=canonical(native_readback)
                or type(admitted.version) is not str or not SHA.fullmatch(admitted.version)
                or not callable(admitted.resolve)):
            return None
        a=admitted.advice
        if (type(a) is not dict or set(a)!={"schema","perimetre","outils","decision","prochaine_action"}
                or a["schema"]!=SCHEMA or a["perimetre"]!=SCOPE or a["decision"] not in {VERIFY, RECONCILE}
                or type(a["outils"]) is not list or len(a["outils"])!=5
                or {r["outil"] for r in a["outils"]}!=TOOLS):
            return None
        decision=a["decision"]
        row, = [r for r in a["outils"] if r["outil"]=="git.source"]
        if row["actualite"]!="NON_VERIFIEE" or row["usage"]!={"etat":"NON_ETABLI"}:
            return None
        test=row["test"]
        category=SUPPORTED.get((decision,test["etat"]))
        if (category is None or type(test) is not dict
                or test.keys()!={"etat","preuves_distinctes","sources"}
                or type(test["sources"]) is not list
                or type(test["preuves_distinctes"]) is not int
                or test["preuves_distinctes"]!=len(test["sources"])):
            return None
        display,stage,expected=category
        refs=test["sources"]
        if stage=="PLAN":
            requirement=row["exigence"]
            if (refs or type(requirement) is not dict or requirement.keys()!={"etat","source"}
                    or requirement["etat"]!="SPECIFIE"):
                return None
            refs=[requirement["source"]]
        if (len(refs)!=len(expected) or not all(valid_ref(ref) for ref in refs)
                or len({(ref["source"],ref["ligne"]) for ref in refs})!=len(refs)):
            return None
        resolved=[]
        for ref in refs:
            claim=admitted.resolve(ref["source"],ref["ligne"])
            if (type(claim) is not dict or claim.keys()!={"perimetre","repere","outil","etape","constat"}
                    or claim["perimetre"]!=SCOPE or claim["repere"]!=ref or claim["outil"]!="git.source"
                    or claim["etape"]!=stage or claim["constat"] not in expected):
                return None
            resolved.append(claim["constat"])
        if set(resolved)!=expected:
            return None
        # The layer is chosen on the server. Never infer Hermes from an M04 view.
        layer="M04"
        return AdvicePresentation(admitted.version,display,tuple(resolved),layer)
    except (Refusal, ValueError, TypeError, KeyError, AttributeError, OSError):
        return None

def render_lead(presentation):
    """None is an explicit facts-only view. No producer prose or internal IDs."""
    if type(presentation) is not AdvicePresentation:
        return ("<p><strong>Recommandation :</strong> avis indisponible.</p>"
                "<p><strong>Limite :</strong> seuls les faits documentaires vérifiés sont affichés.</p>"
                "<p><strong>Décision attendue :</strong> attendre une justification liée à cette demande.</p>")
    p=presentation
    label="Avis documentaire M04"
    recommendation=ACTION_TEXT[p.decision]
    links="".join(f'<li><a href="#avis-justification-{i}">Justification {i}</a></li>'
                  for i,_ in enumerate(p.cited_results,1))
    facts="".join(f'<li id="avis-justification-{i}">{OUTCOME_TEXT[v]}</li>'
                 for i,v in enumerate(p.cited_results,1))
    return (f'<p><strong>Recommandation :</strong> {recommendation}</p>'
            f'<p><strong>Limite :</strong> {LIMIT} {label}.</p>'
            '<p><strong>Décision attendue :</strong> prendre connaissance de la justification. Aucune action automatique.</p>'
            f'<details><summary>Justification autorisée de l’avis</summary><ul>{links}</ul><ol>{facts}</ol></details>')
