"""Regression for the evidence-review adapter; no worker or model is started."""
import copy
import os
from pathlib import Path
import unittest

from dev.m04.review_l06_observed_use import TOOLS, read_pinned, review, summarize


FILES = ("arm-worker.json", "arm-loopback.json", "reviewed-loopback.json",
         "model-canary.json", "archived-advice.json", "tool-catalog.py")


@unittest.skipUnless(os.environ.get("M04_L06_REVIEW_STAGE"), "requires exact published input blobs")
class ObservedUse(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stage = Path(os.environ["M04_L06_REVIEW_STAGE"])
        cls.records = read_pinned(cls.stage)

    def replay(self, change):
        records = copy.deepcopy(self.records)
        change(records)
        return summarize(*(records[name] for name in FILES))

    def test_archives_and_real_arm_do_not_prove_named_live_tool_use(self):
        answer = review(self.stage)
        self.assertTrue(answer["dossier_fictif"]["lecture_oracle_apres_coupure_du_producteur"])
        self.assertTrue(answer["dossier_fictif"]["vue_https_authentifiee_en_boucle_locale"])
        self.assertEqual(answer["usage_natif_sur_une_demande_reelle"], dict.fromkeys(TOOLS, "NON_ETABLI"))
        self.assertEqual({row["renvoi_note_historique"] for row in answer["note_historique_distincte"]}, {"R02"})
        self.assertEqual(answer["remise_iphone"], "NON_OBSERVEE_DANS_CES_PREUVES")

    def test_other_signed_receipt_even_with_identical_counts_is_not_this_lot(self):
        with self.assertRaisesRegex(ValueError, "detached worker proof"):
            self.replay(lambda r: r["arm-worker.json"]["native_result"].update(
                verified_same_native_receipt_sha256="7" * 64))

    def test_another_frame_cannot_be_joined_to_this_citation(self):
        with self.assertRaisesRegex(ValueError, "independent receipt or frame mismatch"):
            self.replay(lambda r: r["reviewed-loopback.json"].update(result_sha256="5" * 64))

    def test_loopback_cannot_be_relabelled_as_iphone(self):
        with self.assertRaisesRegex(ValueError, "different scope or result"):
            self.replay(lambda r: r["arm-loopback.json"].update(iphone_exercised=True))

    def test_model_record_cannot_replace_the_document_run(self):
        with self.assertRaisesRegex(ValueError, "isolated canary"):
            self.replay(lambda r: r["model-canary.json"]["boundaries"].update(documentary_scenario="RUN"))

    def test_synthetic_contradiction_cannot_become_historical_note(self):
        def substitute(history):
            x = history["archived-advice.json"]
            x["historique"] = x["banc_contradictoire"]
        with self.assertRaisesRegex(ValueError, "historical note"):
            self.replay(substitute)
