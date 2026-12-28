"""Tests du modèle de rapport withhold — M03.

Positifs : les deux modes réels de run(withhold=False/True) produisent les
deux dispositions disponibles (opération disponible / retenue par décision),
plus l'état absent du lot. Négatifs : aucun rapport ne décrit une livraison
retenue comme terminée ou remise, aucun champ libéré n'est fabriqué à partir
d'une vue retenue, aucune divergence avec le contrat de run n'est acceptée,
aucun appel réseau ou contrôleur réel.
"""

from __future__ import annotations

import inspect
import json
import sys
import unittest
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for _p in (str(REPO), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import owner_1227g_controlled_delivery_withhold_distinction as model

from jarvis.core import Refusal, canonical, digest
from jarvis.document_service import _NEGATIVE_REASON
from tools.m03_controlled_delivery_dev import run as dev_run

SMOKE_SCHEMA = "JARVIS-M03-CONTROLLED-DEV-SMOKE/1"


def withheld_view():
    return dict(status="DEV_NEGATIVE_WITHHELD", stage="READBACK",
                authority_granted=False, live_mission_finish="NOT_EXECUTED")


def released_view(sha=None):
    return dict(status="DEV_REQUESTED_LITERALS_ABSENT", report_sha256=sha or "a" * 64,
                matched_lines=0, citations=0, task_finish="NOT_EXECUTED")


def audience(view, reason=_NEGATIVE_REASON, **extra):
    body = dict(execution=dict(status="BLOCK", reason=reason),
                document_observation=view)
    body.update(extra)
    return body


def composition(view, *, withhold, checked=None):
    audience_result = audience(view)
    return dict(schema=SMOKE_SCHEMA, scope="SYNTHETIC_ONLY",
                real_documents_read=False, model_used=False, production_qualified=False,
                historical_readback_checked=(not withhold) if checked is None else checked,
                smoke_sha256=digest(b"smoke"), audience_result=audience_result)


@lru_cache(maxsize=None)
def live(withhold):
    return model.compose(withhold=withhold)


class VersionedRunInterface(unittest.TestCase):
    """MISSION: lire la fonction run de la source versionnée."""

    def test_run_exposes_the_keyword_only_withhold_switch(self):
        parameter = inspect.signature(dev_run).parameters["withhold"]
        self.assertIs(parameter.kind, inspect.Parameter.KEYWORD_ONLY)
        self.assertIs(parameter.default, False)

    def test_candidate_calls_only_the_versioned_dev_run(self):
        source = inspect.getsource(model)
        self.assertIn("socket.socket.connect", source)
        self.assertIn("jarvis.m04_controller.guarded_document_controller", source)
        # La fonction contrôleur n'est jamais appelée, seulement neutralisée.
        self.assertNotIn("guarded_document_controller(", source)
        self.assertEqual(model.DEV_SOURCE, "tools.m03_controlled_delivery_dev.run")


class ReportModelDistinction(unittest.TestCase):
    def test_classify_separates_available_withheld_and_absent(self):
        self.assertEqual(model.classify(released_view()), model.OPERATION_AVAILABLE)
        self.assertEqual(model.classify(withheld_view()), model.OPERATION_WITHHELD)
        self.assertEqual(model.classify({"status": "DEV_PREVIEW_WITHHELD",
                                         "stage": "READBACK", "authority_granted": False,
                                         "live_mission_finish": "NOT_EXECUTED"}),
                         model.OPERATION_WITHHELD)
        self.assertEqual(model.classify(None), model.OPERATION_ABSENT)
        self.assertEqual(model.classify({}), model.OPERATION_ABSENT)

    def test_absent_report_is_not_a_withheld_report(self):
        absent = model.build_report(None, withhold=True)
        withheld = model.build_report(audience(withheld_view()), withhold=True)
        self.assertEqual(absent["operation"]["disposition"], model.OPERATION_ABSENT)
        self.assertEqual(withheld["operation"]["disposition"], model.OPERATION_WITHHELD)
        self.assertEqual(absent["result"], {})
        self.assertTrue(absent["operation"]["absent_from_lot"])
        self.assertFalse(absent["operation"]["requested"])
        self.assertFalse(absent["claims"]["delivery"])
        model.verify_report(absent)

    def test_outcome_without_document_observation_is_absent_from_lot(self):
        outcome = dict(execution=dict(status="IDLE_NO_ADMISSIBLE_WORK",
                                      reason=_NEGATIVE_REASON))
        report = model.build_report(outcome, withhold=False)
        self.assertEqual(report["operation"]["disposition"], model.OPERATION_ABSENT)
        model.verify_report(report)

    def test_withheld_report_carries_no_released_field(self):
        report = model.build_report(audience(withheld_view()), withhold=True)
        self.assertEqual(set(report["result"]),
                         {"status", "stage", "authority_granted", "live_mission_finish"})
        for key in ("report_sha256", "matched_lines", "citations", "consultation", "brief"):
            self.assertNotIn(key, json.loads(canonical(report)))
        self.assertFalse(report["claims"]["completion"])
        self.assertFalse(report["claims"]["delivery"])
        model.verify_report(report)

    def test_available_report_carries_the_released_pin(self):
        pin = "c" * 64
        report = model.build_report(audience(released_view(pin)), withhold=False)
        self.assertEqual(report["operation"]["disposition"], model.OPERATION_AVAILABLE)
        self.assertEqual(report["result"]["report_sha256"], pin)
        self.assertEqual(report["result"]["matched_lines"], 0)
        self.assertEqual(report["result"]["citations"], 0)
        self.assertEqual(report["result"]["task_finish"], "NOT_EXECUTED")
        self.assertTrue(report["claims"]["delivery"])
        model.verify_report(report)

    def test_no_disposition_uses_a_completion_term(self):
        reports = [model.build_report(None, withhold=False),
                   model.build_report(audience(withheld_view()), withhold=True),
                   model.build_report(audience(released_view()), withhold=False)]
        for report in reports:
            self.assertEqual(model.completion_terms(canonical(report)), [])
            self.assertFalse(report["claims"]["completion"])
            model.verify_report(report)
        statements = {r["statement"] for r in reports}
        self.assertEqual(len(statements), 3)


class NegativeContracts(unittest.TestCase):
    def test_release_view_rejected_in_withhold_mode(self):
        with self.assertRaisesRegex(Refusal, "WITHHOLD_MODE_MISMATCH"):
            model.build_report(audience(released_view()), withhold=True)

    def test_withheld_view_rejected_in_release_mode(self):
        with self.assertRaisesRegex(Refusal, "RELEASE_MODE_MISMATCH"):
            model.build_report(audience(withheld_view()), withhold=False)

    def test_withheld_view_enlarged_with_released_field_rejected(self):
        forged = dict(withheld_view(), report_sha256="a" * 64)
        with self.assertRaisesRegex(Refusal, "WITHHELD_SHAPE"):
            model.build_report(audience(forged), withhold=True)

    def test_withheld_view_with_wrong_finish_rejected(self):
        forged = dict(withheld_view(), live_mission_finish="DONE")
        with self.assertRaisesRegex(Refusal, "WITHHELD_SHAPE"):
            model.build_report(audience(forged), withhold=True)

    def test_released_view_without_controller_pin_rejected(self):
        view = dict(status="DEV_REQUESTED_LITERALS_ABSENT", matched_lines=0)
        with self.assertRaisesRegex(Refusal, "RELEASED_WITHOUT_PIN"):
            model.build_report(audience(view), withhold=False)

    def test_released_view_with_unverified_scope_rejected(self):
        view = dict(released_view(), matched_lines=3)
        with self.assertRaisesRegex(Refusal, "RELEASED_SHAPE"):
            model.build_report(audience(view), withhold=False)

    def test_completion_wording_in_source_status_rejected(self):
        view = dict(status="DELIVERED_AND_CLOSED", report_sha256="a" * 64)
        with self.assertRaises(Refusal):
            model.build_report(audience(view), withhold=False)

    def test_execution_must_be_the_dev_negative(self):
        with self.assertRaisesRegex(Refusal, "NOT_A_DEV_NEGATIVE"):
            model.build_report(audience(withheld_view(), reason="DONE_VERIFIED"),
                               withhold=True)

    def test_closure_outcome_is_not_reportable(self):
        with self.assertRaisesRegex(Refusal, "NOT_A_CLOSURE"):
            model.build_report(audience(withheld_view(), consultation="markup"),
                               withhold=True)

    def test_run_body_readback_flag_must_match_the_selected_mode(self):
        with self.assertRaisesRegex(Refusal, "COMPOSITION_MODE"):
            model.build_report(composition(withheld_view(), withhold=False),
                               withhold=True)

    def test_tampered_run_body_rejected(self):
        body = composition(released_view(), withhold=True,
                           checked="not-a-boolean")
        with self.assertRaises(Refusal):
            model.build_report(body, withhold=True)

    def test_tampered_withheld_statement_rejected_as_completion_claim(self):
        report = model.build_report(audience(withheld_view()), withhold=True)
        report["statement"] = "Opération remise et terminée au destinataire."
        with self.assertRaisesRegex(Refusal, "COMPLETION_CLAIM"):
            model.verify_report(report)

    def test_silent_tamper_rejected_by_report_hash(self):
        report = model.build_report(audience(withheld_view()), withhold=True)
        report["statement"] = "Opération retenue par décision: rien n'est communiqué ici."
        with self.assertRaisesRegex(Refusal, "HASH_MISMATCH"):
            model.verify_report(report)


class LiveDevComposition(unittest.TestCase):
    """Aucun contrôleur réel, réseau, modèle ni production : garde dans compose()."""

    def test_release_mode_reports_operation_available(self):
        report = live(False)
        self.assertEqual(report["mode"], "RELEASE")
        self.assertEqual(report["operation"]["disposition"], model.OPERATION_AVAILABLE)
        self.assertTrue(report["operation"]["available"])
        self.assertFalse(report["operation"]["retained_by_decision"])
        self.assertEqual(report["result"]["matched_lines"], 0)
        self.assertEqual(report["result"]["citations"], 0)
        self.assertEqual(report["result"]["task_finish"], "NOT_EXECUTED")
        self.assertTrue(report["claims"]["delivery"])
        self.assertFalse(report["claims"]["completion"])
        self.assertEqual(report["execution"]["reason"], _NEGATIVE_REASON)
        self.assertEqual(report["execution"]["status"], "BLOCK")
        self.assertTrue(model.verify_report(report))

    def test_withhold_mode_reports_operation_retained_by_decision(self):
        report = live(True)
        self.assertEqual(report["mode"], "WITHHOLD")
        self.assertEqual(report["operation"]["disposition"], model.OPERATION_WITHHELD)
        self.assertTrue(report["operation"]["retained_by_decision"])
        self.assertFalse(report["operation"]["available"])
        self.assertEqual(set(report["result"]),
                         {"status", "stage", "authority_granted", "live_mission_finish"})
        self.assertEqual(report["result"]["status"], "DEV_NEGATIVE_WITHHELD")
        self.assertFalse(report["claims"]["completion"])
        self.assertFalse(report["claims"]["delivery"])
        self.assertEqual(report["execution"]["reason"], _NEGATIVE_REASON)
        payload = json.loads(canonical(report))
        for key in ("consultation", "brief", "brief_html", "report_sha256",
                    "matched_lines", "citations"):
            self.assertNotIn(key, payload)
        self.assertTrue(model.verify_report(report))

    def test_retained_delivery_is_never_described_as_terminated_or_remise(self):
        for withhold in (True, False):
            report = live(withhold)
            terms = model.completion_terms(canonical(report))
            self.assertEqual(terms, [], terms)
        withheld = live(True)
        self.assertIn("retenue", withheld["statement"])
        self.assertFalse(withheld["claims"]["delivery"])
        self.assertFalse(withheld["claims"]["completion"])
        self.assertNotEqual(withheld["statement"], live(False)["statement"])

    def test_modes_share_the_dev_negative_execution_shape(self):
        self.assertEqual(live(False)["operation"]["disposition"],
                         model.OPERATION_AVAILABLE)
        self.assertEqual(live(True)["operation"]["disposition"],
                         model.OPERATION_WITHHELD)
        for report in (live(False), live(True)):
            self.assertEqual(report["schema"], model.REPORT_SCHEMA)
            self.assertEqual(report["scope"], "SYNTHETIC_ONLY")
            self.assertEqual(report["real_controller_calls"], 0)
            self.assertFalse(report["model_used"] or report["network_used"]
                              or report["production_qualified"])
            self.assertTrue(model.DEV_SOURCE in report["source"])
            self.assertEqual(len(report["dev_composition_sha256"]), 64)
            self.assertEqual(len(report["report_model_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
