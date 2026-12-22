"""M05 DEV display of a server-verified M04 advice. No authority by itself."""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from jarvis.core import Refusal, canonical
from jarvis.model import strict_json

SCHEMA="JARVIS-M04-BOUND-ADVICE-VIEW/1"
LIMIT="Contrôle sur pièces fictives : une preuve de test n’atteste ni usage réel ni disponibilité actuelle."
SCOPE="FIXTURE_SYNTHETIQUE_DEV"
TOOLS=("git.manifest","git.source","python.syntax","task.verify","project.status")
VERIFY="USAGE_REEL_NON_ETABLI"
RECONCILE="ABSTENTION_SUR_PREUVES_CONTRADICTOIRES"
RETEST="RETEST_AFTER_ARCHIVED_FAILURE"
NO_TEST="TEST_NOT_ESTABLISHED"
ACTION_TEXT={
    VERIFY:"Vérifier l’usage de {tools} sur une demande autorisée avant de le déclarer opérationnel.",
    RECONCILE:"Ne pas conclure sur {tools} : réconcilier d’abord les deux résultats contradictoires.",
    RETEST:"Identifier la cause de l’échec archivé de {tools}, puis refaire le test avant tout pilote.",
    NO_TEST:"Retrouver une preuve de test de {tools}, ou faire un test si aucune preuve n’est disponible.",
}
MULTIPLE_TEXT={
    RECONCILE:"Réconcilier les preuves contradictoires pour ces outils, sans conclure sur leur usage : {tools}.",
    RETEST:"Expliquer les échecs archivés puis refaire les tests avant tout pilote : {tools}.",
    NO_TEST:"Retrouver une preuve pour chaque outil, ou le tester si aucune preuve n’est disponible : {tools}.",
}
OUTCOME_TEXT={
    "PASS":"Un résultat positif est consigné pour {tool}.",
    "FAIL":"Un résultat négatif est consigné pour {tool}.",
    "SPECIFIE":"Le plan spécifie {tool}. Aucun test de cet outil n’est établi dans la preuve consultée.",
}
# Preserve M04's order of materiality over all five tools. Do not copy
# arbitrary producer text, characterize unresolved identity conflicts, or
# shrink a set of equally material issues to the demonstrator git.source.
SUPPORTED={
    "RESULTATS_CONTRADICTOIRES":(RECONCILE,"TEST",{"PASS","FAIL"}),
    "ECHEC_CONSIGNE":(RETEST,"TEST",{"FAIL"}),
    "NON_ETABLI":(NO_TEST,"PLAN",{"SPECIFIE"}),
    "POSITIF_CONSIGNE":(VERIFY,"TEST",{"PASS"}),
}
RULE_OUTPUTS={VERIFY:"VERIFY_REAL_PILOT_USE",RECONCILE:"RECONCILE_SOURCE_TEST"}
SHA=re.compile(r"[a-f0-9]{64}")
ALIAS=re.compile(r"E0[1-4]")
MAX_REFERENCES=12

@dataclass(frozen=True)
class AdvicePresentation:
    # Private proof revision: never render, serialize or log it.
    version: str = field(repr=False)
    decision: str
    cited_results: tuple[tuple[str,str],...]
    layer: str

def valid_ref(row):
    return (type(row) is dict and row.keys()=={"source","ligne"}
            and type(row["source"]) is str and ALIAS.fullmatch(row["source"])
            and type(row["ligne"]) is int and 1<=row["ligne"]<=99999)

def _test_fields(row):
    if (type(row) is not dict or set(row)!={"outil","exigence","livraison","test","usage","actualite"}
            or row["outil"] not in TOOLS or row["actualite"]!="NON_VERIFIEE"
            or row["usage"]!={"etat":"NON_ETABLI"}):
        raise Refusal("M05_UNSUPPORTED_ADVICE_ROW")
    test=row["test"]
    if (type(test) is not dict or test.keys()!={"etat","preuves_distinctes","sources"}
            or type(test["etat"]) is not str or test["etat"] not in SUPPORTED
            or type(test["sources"]) is not list
            or type(test["preuves_distinctes"]) is not int
            or test["preuves_distinctes"]!=len(test["sources"])):
        raise Refusal("M05_UNSUPPORTED_ADVICE_EVIDENCE")
    category,stage,expected=SUPPORTED[test["etat"]]
    refs=test["sources"]
    if stage=="PLAN":
        requirement=row["exigence"]
        if (refs or type(requirement) is not dict or requirement.keys()!={"etat","source"}
                or requirement["etat"]!="SPECIFIE"):
            raise Refusal("M05_MISSING_TEST_NOT_SUPPORTED_BY_PLAN")
        refs=[requirement["source"]]
    if (not len(expected)<=len(refs)<=MAX_REFERENCES or not all(valid_ref(ref) for ref in refs)
            or len({(ref["source"],ref["ligne"]) for ref in refs})!=len(refs)):
        raise Refusal("M05_BAD_ADVICE_REFERENCES")
    return category,stage,expected,refs

def _rule_confirms(rule, current, view, category, tools, refs):
    # This optional deterministic M02 rule is an explicit trusted server
    # dependency, not an earlier model response and never a fallback call.
    if rule is None or category not in RULE_OUTPUTS or tools!=("git.source",):
        return False
    try:
        frozen=canonical(refs)
        if current() is not True:
            return False
        result=rule(strict_json(canonical(view)),current,intent="L06_NEXT_STEP_FROM_VERIFIED_PROOFS")
        return (type(result) is dict and set(result)=={
                    "decision_route","public_action","wire_calls","tool_calls","synthetic_reviewed_evidence",
                    "inferred_live_usage","new_execution_authority"}
                and result["decision_route"]=="VERIFIED_RULE_NO_MODEL"
                and result["public_action"]==RULE_OUTPUTS[category]
                and type(result["wire_calls"]) is int and type(result["tool_calls"]) is int
                and result["wire_calls"]==result["tool_calls"]==0
                and result["inferred_live_usage"] is False
                and result["new_execution_authority"] is False
                and canonical(result["synthetic_reviewed_evidence"])==frozen
                and current() is True)
    except (Refusal, ValueError, TypeError, KeyError, AttributeError, OSError):
        # An independently verified M04 opinion may remain, but the M02 layer
        # may not claim confirmation. NativeRelease rechecks the shared right.
        return False

def present(admitted, native_readback, *, decision_rule=None, current=None):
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
                or type(a["outils"]) is not list or len(a["outils"])!=5):
            return None
        rows={}
        for row in a["outils"]:
            fields=_test_fields(row)
            if row["outil"] in rows:
                return None
            rows[row["outil"]]=fields
        if set(rows)!=set(TOOLS):
            return None

        for display in (RECONCILE,RETEST,NO_TEST,VERIFY):
            selected=tuple(tool for tool in TOOLS if rows[tool][0]==display)
            if selected:
                break
        if a["decision"]!=(RECONCILE if display==RECONCILE else VERIFY):
            return None
        if display==VERIFY:
            # Scoped pilot recommendation only when all five have a positive
            # test record. It does not claim that any tool works in live use.
            selected=("git.source",)
        if sum(len(rows[tool][3]) for tool in selected)>MAX_REFERENCES:
            return None

        resolved=[]
        seen=set()
        for tool in selected:
            _,stage,expected,refs=rows[tool]
            outcomes=[]
            for ref in refs:
                key=ref["source"],ref["ligne"]
                if key in seen:
                    return None
                seen.add(key)
                claim=admitted.resolve(*key)
                if (type(claim) is not dict or claim.keys()!={"perimetre","repere","outil","etape","constat"}
                        or claim["perimetre"]!=SCOPE or claim["repere"]!=ref or claim["outil"]!=tool
                        or claim["etape"]!=stage or claim["constat"] not in expected):
                    return None
                outcomes.append(claim["constat"])
            if set(outcomes)!=expected:
                return None
            resolved.extend((tool,value) for value in dict.fromkeys(outcomes))
        layer="M04"
        if _rule_confirms(decision_rule,current,a,display,selected,rows["git.source"][3]):
            layer="M04_M02"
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
    label=("Avis documentaire M04, confirmé par la règle M02 sans modèle"
           if p.layer=="M04_M02" else "Avis documentaire M04")
    tools=tuple(dict.fromkeys(tool for tool,_ in p.cited_results))
    phrases=ACTION_TEXT if len(tools)==1 else MULTIPLE_TEXT
    recommendation=phrases[p.decision].format(tools=", ".join(tools))
    links="".join(f'<li><a href="#avis-justification-{i}">Justification {i}</a></li>'
                  for i,_ in enumerate(p.cited_results,1))
    facts="".join(f'<li id="avis-justification-{i}">{OUTCOME_TEXT[v].format(tool=t)}</li>'
                  for i,(t,v) in enumerate(p.cited_results,1))
    return (f'<p><strong>Recommandation :</strong> {recommendation}</p>'
            f'<p><strong>Limite :</strong> {LIMIT} {label}.</p>'
            '<p><strong>Décision attendue :</strong> prendre connaissance de la justification. Aucune action automatique.</p>'
            f'<details><summary>Justification autorisée de l’avis</summary><ul>{links}</ul><ol>{facts}</ol></details>')
