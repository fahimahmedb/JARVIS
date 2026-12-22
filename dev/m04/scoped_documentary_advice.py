"""M04: display evidence for the tool named by an admitted question.

Opt-in DEV projection under the current native readback fence. Do not feed
it a selection from the browser, model, document, or archived note. The
global advice renderer and the currently admitted iPhone fixture are separate.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from dev.m04.authorized_decision_facts import SCOPE, for_decision
from dev.m04.bound_tool_advice import TOOLS, active, hex64
from jarvis.core import Refusal


SCHEMA = "JARVIS-M04-SCOPED-DOCUMENTARY-ADVICE/1"
ACTION = {
    "IDENTITE_CONTRADICTOIRE": (
        "VERIFIER_IDENTITE_DU_JOURNAL",
        "Vérifier l’identité des mentions archivées. Ne pas les compter comme des essais distincts.",
    ),
    "RESULTATS_CONTRADICTOIRES": (
        "RECONCILIER_LES_RESULTATS_CONSIGNES",
        "Suspendre la conclusion : les résultats de test consignés ne concordent pas.",
    ),
    "ECHEC_CONSIGNE": (
        "EXPLIQUER_ECHEC_CONSIGNE",
        "Identifier la cause de l’échec consigné avant de vérifier l’usage.",
    ),
    "NON_ETABLI": (
        "RETROUVER_PREUVE_DE_TEST",
        "Retrouver une preuve de test ; le plan ne montre pas que l’outil a été testé.",
    ),
    "POSITIF_CONSIGNE": (
        "VERIFIER_USAGE_SUR_UNE_DEMANDE_ADMISE",
        "Vérifier l’usage sur une demande admise : le résultat positif archivé ne le prouve pas.",
    ),
}


@dataclass(frozen=True)
class AdmittedToolQuestion:
    """Request selection established by a trusted server, not a read grant.

    Construct only from the server's admission record for the *question*
    and the matching signed result, never by binding an arbitrary tool name
    to the result of a GET. Keep this value private and within the fence.
    """

    tool: str
    task_id: str = field(repr=False)
    receipt_sha256: str = field(repr=False)


def for_admitted_tool(admitted, native_recheck, *, question, may_release):
    """Return one non-authorizing view; no selection or invalid proof gives none."""
    if (type(question) is not AdmittedToolQuestion or type(question.tool) is not str
            or question.tool not in TOOLS or not hex64(question.task_id)
            or not hex64(question.receipt_sha256) or type(native_recheck) is not dict
            or native_recheck.get("task_id") != question.task_id
            or native_recheck.get("receipt_sha256") != question.receipt_sha256
            or not active(may_release)):
        return None
    try:
        packet = for_decision(
            admitted, native_recheck, requested_tools=(question.tool,), may_release=may_release,
        )
    except Refusal:
        return None
    if packet is None:
        return None
    row, = packet["tools"]
    test = row["archived_tests"]
    action, description = ACTION[test["state"]]
    evidence = test["references"] or [row["requirement"]]
    if not active(may_release):
        return None
    return {
        "schema": SCHEMA,
        "perimetre": SCOPE,
        "outil": question.tool,
        "etat_du_test": test["state"],
        "usage_observe": "NON_ETABLI",
        "disponibilite_actuelle": "NON_VERIFIEE",
        "action": action,
        "avis": description,
        "justifications": evidence,
    }
