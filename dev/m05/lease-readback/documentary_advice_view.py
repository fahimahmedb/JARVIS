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
ACTION_TEXT={
    VERIFY:"Vérifier l’usage de git.source sur une demande autorisée avant de le déclarer opérationnel.",
    RECONCILE:"Ne pas conclure sur git.source : réconcilier d’abord les deux résultats contradictoires.",
}
OUTCOME_TEXT={"PASS":"Un résultat positif est consigné pour git.source.","FAIL":"Un résultat négatif est consigné pour git.source."}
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
                or a["schema"]!=SCHEMA or a["perimetre"]!=SCOPE or a["decision"] not in ACTION_TEXT
                or type(a["outils"]) is not list or len(a["outils"])!=5
                or {r["outil"] for r in a["outils"]}!=TOOLS):
            return None
        decision=a["decision"]
        row, = [r for r in a["outils"] if r["outil"]=="git.source"]
        if row["actualite"]!="NON_VERIFIEE" or row["usage"]!={"etat":"NON_ETABLI"}:
            return None
        test=row["test"]
        nominal=decision==VERIFY
        if (test["etat"]!=("POSITIF_CONSIGNE" if nominal else "RESULTATS_CONTRADICTOIRES")
                or type(test["sources"]) is not list or len(test["sources"])!=(1 if nominal else 2)
                or type(test["preuves_distinctes"]) is not int or test["preuves_distinctes"]!=len(test["sources"])
                or not all(valid_ref(ref) for ref in test["sources"])):
            return None
        wanted={(ref["source"],ref["ligne"]) for ref in test["sources"]}
        if len(wanted)!=len(test["sources"]):
            return None
        resolved=[]
        for ref in test["sources"]:
            claim=admitted.resolve(ref["source"],ref["ligne"])
            if (type(claim) is not dict or claim.keys()!={"perimetre","repere","outil","etape","constat"}
                    or claim["perimetre"]!=SCOPE or claim["repere"]!=ref or claim["outil"]!="git.source"
                    or claim["etape"]!="TEST" or claim["constat"] not in OUTCOME_TEXT):
                return None
            resolved.append(claim["constat"])
        if set(resolved)!=({"PASS"} if nominal else {"PASS","FAIL"}):
            return None
        # The layer is chosen on the server. Never infer Hermes from an M04 view.
        layer="M04"
        return AdvicePresentation(admitted.version,decision,tuple(resolved),layer)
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
