"""Rapport de résultat synthétique pour run(withhold=True/False) — M03.

Restitution du mode withhold d'une livraison documentaire DEV sous forme
d'un modèle de rapport qui distingue exactement trois dispositions :

  * OPERATION_AVAILABLE            — opération disponible dans le lot ;
  * OPERATION_WITHHELD_BY_DECISION — opération retenue par décision ;
  * OPERATION_ABSENT_FROM_LOT      — opération absente du lot.

Une livraison retenue n'est jamais décrite comme terminée ou remise : les
claims ``completion`` et ``delivery`` restent ``False``, aucun terme de
clôture n'apparaît dans le rapport, et aucun résultat (report_sha256,
matched_lines, citations) n'est fabriqué à partir d'une vue retenue.

Isole le seul appel réel : ``tools.m03_controlled_delivery_dev.run`` dans un
scratch temporaire, sous garde réseau et sous garde contrôleur (aucun appel
à un contrôleur réel, aucun modèle, réseau, production ou déploiement).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from jarvis.core import Refusal, canonical, digest
from jarvis.document_service import _NEGATIVE_REASON

REPORT_SCHEMA = "JARVIS-M03-CONTROLLED-DELIVERY-WITHHOLD-DISTINCTION/1"
DEV_SOURCE = "tools.m03_controlled_delivery_dev.run"

OPERATION_AVAILABLE = "OPERATION_AVAILABLE"
OPERATION_WITHHELD = "OPERATION_WITHHELD_BY_DECISION"
OPERATION_ABSENT = "OPERATION_ABSENT_FROM_LOT"
DISPOSITIONS = (OPERATION_AVAILABLE, OPERATION_WITHHELD, OPERATION_ABSENT)

RELEASED_STATUS = "DEV_REQUESTED_LITERALS_ABSENT"
RELEASED_KEYS = ("status", "report_sha256", "matched_lines", "citations", "task_finish")
WITHHELD_STATUSES = frozenset({"DEV_NEGATIVE_WITHHELD", "DEV_PREVIEW_WITHHELD"})
REDACTED_KEYS = frozenset({"status", "stage", "authority_granted", "live_mission_finish"})

# Aucun terme de clôture (livrée/remise/terminée/…) ne peut figurer dans un
# rapport : ni pour une livraison retenue, ni pour les deux autres états.
COMPLETION_TERMS = (
    "delivered", "remise", "remis", "livrée", "livré", "livree", "livre",
    "transmise", "transmis", "completed", "finished", "terminated",
    "terminée", "terminé", "terminee", "termine", "achevée", "achevé",
    "achevee", "acheve", "shipped", "expédié", "expedie", "closed",
    "settled", "done",
)

STATEMENTS = {
    OPERATION_AVAILABLE: "Opération disponible dans le lot: résultat synthétique consultable.",
    OPERATION_WITHHELD: "Opération retenue par décision: rien n'est communiqué dans ce lot.",
    OPERATION_ABSENT: "Opération absente du lot: aucun résultat ici.",
}


def need(ok, code):
    if not ok:
        raise Refusal("M03_REPORT_" + code)


def _hex64(value):
    return (isinstance(value, str) and len(value) == 64
            and all(c in "0123456789abcdef" for c in value))


def completion_terms(value):
    """Termes de clôture réellement présents dans un texte ou rapport."""
    raw = value if isinstance(value, str) else canonical(value)
    lowered = raw.lower()
    return sorted({t for t in COMPLETION_TERMS if t in lowered})


def classify(observation):
    """Three-way disposition d'une vue document_observation."""
    if observation is None:
        return OPERATION_ABSENT
    need(type(observation) is dict, "OBSERVATION_SHAPE")
    status = observation.get("status")
    if status is None:
        need(not observation, "OBSERVATION_SHAPE")
        return OPERATION_ABSENT
    if status in WITHHELD_STATUSES:
        return OPERATION_WITHHELD
    if status == RELEASED_STATUS:
        need(_hex64(observation.get("report_sha256")), "RELEASED_WITHOUT_PIN")
        return OPERATION_AVAILABLE
    raise Refusal("M03_REPORT_UNKNOWN_STATUS_" + str(status))


def _execution(outcome):
    need(type(outcome) is dict, "OUTCOME_SHAPE")
    execution = outcome.get("execution")
    need(type(execution) is dict and execution.get("status") is not None, "EXECUTION_SHAPE")
    need(execution.get("reason") == _NEGATIVE_REASON, "NOT_A_DEV_NEGATIVE")
    for key in ("consultation", "brief", "brief_html"):
        need(key not in outcome, "NOT_A_CLOSURE")
    return dict(execution)


def _check_mode(observation, disposition, *, withhold):
    if disposition == OPERATION_ABSENT:
        return
    status = observation.get("status")
    if withhold:
        need(status == "DEV_NEGATIVE_WITHHELD", "WITHHOLD_MODE_MISMATCH")
    else:
        need(status == RELEASED_STATUS, "RELEASE_MODE_MISMATCH")


def _check_shape(observation, disposition):
    if disposition == OPERATION_WITHHELD:
        need(set(observation) == REDACTED_KEYS, "WITHHELD_SHAPE")
        need(observation.get("stage") == "READBACK"
             and observation.get("authority_granted") is False
             and observation.get("live_mission_finish") == "NOT_EXECUTED", "WITHHELD_SHAPE")
    elif disposition == OPERATION_AVAILABLE:
        need(_hex64(observation.get("report_sha256")), "RELEASED_SHAPE")
        need(observation.get("matched_lines") == 0
             and observation.get("citations") == 0
             and observation.get("task_finish") == "NOT_EXECUTED", "RELEASED_SHAPE")


def _result_block(observation, disposition):
    if disposition == OPERATION_ABSENT:
        return {}
    if disposition == OPERATION_WITHHELD:
        # Exact redacted shape: never fabricate a released field.
        return {k: observation[k] for k in sorted(observation)}
    return {k: observation[k] for k in RELEASED_KEYS if k in observation}


def _check_composition(body, *, withhold):
    """Compatibility with the exact run(withhold=...) body contract."""
    need(body.get("schema") == "JARVIS-M03-CONTROLLED-DEV-SMOKE/1", "COMPOSITION_SCHEMA")
    need(body.get("real_documents_read") is False and body.get("model_used") is False
         and body.get("production_qualified") is False, "COMPOSITION_GUARD")
    need(body.get("historical_readback_checked") is (not withhold), "COMPOSITION_MODE")
    need(_hex64(body.get("smoke_sha256")), "COMPOSITION_SHA")


def build_report(outcome, *, withhold=False):
    """Build the synthetic result report of one run(withhold=...) outcome.

    ``outcome`` is either the full ``run`` body (audience_result) or a bare
    audience outcome. ``outcome=None`` (or an outcome without any document
    observation) reports the operation as absent from the lot; every other
    shape must match exactly the contract of ``run`` for the selected mode.
    """
    composition_sha = None
    if type(outcome) is dict and "audience_result" in outcome:
        _check_composition(outcome, withhold=withhold)
        composition_sha = outcome.get("smoke_sha256")
        outcome = outcome["audience_result"]
    if type(outcome) is dict:
        composition_sha = composition_sha or outcome.get("smoke_sha256")
    if outcome is None:
        execution = {}
        observation = None
    else:
        execution = _execution(outcome)
        observation = outcome.get("document_observation")
    disposition = classify(observation)
    _check_mode(observation, disposition, withhold=withhold)
    _check_shape(observation, disposition)
    body = dict(
        schema=REPORT_SCHEMA,
        scope="SYNTHETIC_ONLY",
        mode="WITHHOLD" if withhold else "RELEASE",
        operation=dict(
            requested=disposition != OPERATION_ABSENT,
            disposition=disposition,
            available=disposition == OPERATION_AVAILABLE,
            retained_by_decision=disposition == OPERATION_WITHHELD,
            absent_from_lot=disposition == OPERATION_ABSENT,
        ),
        result=_result_block(observation, disposition),
        execution=execution,
        claims=dict(completion=False, delivery=disposition == OPERATION_AVAILABLE),
        statement=STATEMENTS[disposition],
        real_controller_calls=0,
        model_used=False,
        network_used=False,
        production_qualified=False,
        source=DEV_SOURCE + "(withhold=%s)" % ("True" if withhold else "False"),
        dev_composition_sha256=composition_sha,
    )
    return dict(body, report_model_sha256=digest(canonical(body).encode("utf-8")))


def verify_report(report):
    """Reject a tampered report or any completion/delivery claim."""
    need(type(report) is dict and report.get("schema") == REPORT_SCHEMA, "REPORT_SHAPE")
    terms = completion_terms(report)
    need(not terms, "COMPLETION_CLAIM_" + "-".join(terms))
    expected = digest(canonical({k: v for k, v in report.items()
                                 if k != "report_model_sha256"}).encode("utf-8"))
    need(report.get("report_model_sha256") == expected, "HASH_MISMATCH")
    return True


def compose(*, withhold=False):
    """Run the versioned DEV composition and render its result report."""
    from tools import m03_controlled_delivery_dev as dev
    with patch("socket.socket.connect",
               side_effect=AssertionError("M03_REPORT_NETWORK_FORBIDDEN")), \
         patch("jarvis.m04_controller.guarded_document_controller",
               side_effect=AssertionError("M03_REPORT_REAL_CONTROLLER_FORBIDDEN")):
        outcome = dev.run(withhold=withhold)
    report = build_report(outcome, withhold=withhold)
    verify_report(report)
    return report


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--withhold", action="store_true",
                   help="restitue le mode withhold de run(withhold=True)")
    args = a.parse_args(argv)
    try:
        print(canonical(compose(withhold=args.withhold)))
    except Refusal as exc:
        print(canonical(dict(status="REPORT_WITHHELD", reason=str(exc))), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
