import unittest

try:
    from candidate_next.m03.owner3_m03_milestone_readback_row import parse_review
except ModuleNotFoundError:
    from owner3_m03_milestone_readback_row import parse_review

REV = "0ce20a7d6bd8dbca76aa5f990f3fb2441409b0e7"
NAME = "evidence/oracle/conversation-2026-12-23/README.md@" + REV
ROW = (
    "| M03 | Conversation persistante, relecture après redémarrage, "
    "zéro renvoi pour le même identifiant | Ordonnanceur autonome de projets, "
    "baux et délégation en conditions réelles |"
)
CRITERIA = {"name": "docs/oracle/M03.md@" + REV, "text": "Critères M03\n"}
EVIDENCE = {"name": NAME, "text": ROW + "\nsuite ignorée"}


class ReviewProjectionTests(unittest.TestCase):
    def review(self, question="/jalon M03", evidence=None, criteria=None):
        return parse_review(question, [
            CRITERIA if criteria is None else criteria,
            EVIDENCE if evidence is None else evidence,
        ])

    def test_actual_m03_row_preserves_french_projection(self):
        self.assertEqual(self.review(), {
            "observed": (
                "Conversation persistante, relecture après redémarrage, "
                "zéro renvoi pour le même identifiant"
            ),
            "open": (
                "Ordonnanceur autonome de projets, baux et délégation "
                "en conditions réelles"
            ),
            "revision": REV,
        })

    def test_question_with_suffix_uses_same_exact_role(self):
        result = self.review("/jalon M03 revue du 23 décembre")
        self.assertIsNotNone(result)
        self.assertEqual(result["revision"], REV)

    def test_role_mismatch_is_none(self):
        self.assertIsNone(self.review("/jalon M02"))
        bad = EVIDENCE.copy()
        bad["text"] = ROW.replace("| M03 |", "| M04 |", 1)
        self.assertIsNone(self.review(evidence=bad))

    def test_non_jalon_or_bad_question_is_none(self):
        for question in ("résumé M03", "/jalon", "/jalon X03", None):
            self.assertIsNone(self.review(question))

    def test_invalid_documents_are_none_without_raising(self):
        self.assertIsNone(parse_review("/jalon M03", None))
        self.assertIsNone(parse_review("/jalon M03", []))
        self.assertIsNone(parse_review("/jalon M03", [CRITERIA]))
        self.assertIsNone(parse_review("/jalon M03", [CRITERIA, None]))
        self.assertIsNone(parse_review("/jalon M03", [CRITERIA, {}]))
        self.assertIsNone(self.review(criteria={"name": "x", "text": " \n"}))

    def test_empty_or_malformed_evidence_text_is_none(self):
        for text in ("", " \n", ROW.replace("|", " ", 1), "M03 | a | b |", None, 12):
            doc = {"name": NAME, "text": text}
            self.assertIsNone(self.review(evidence=doc))

    def test_missing_or_empty_observed_open_cells_are_none(self):
        empty_observed = "| M03 |  | Ouvert |"
        empty_open = "| M03 | Observé |  |"
        for row in (empty_observed, empty_open, "| M03 | Observé |"):
            self.assertIsNone(self.review(evidence={"name": NAME, "text": row}))

    def test_missing_invalid_or_uppercase_sha_is_none(self):
        names = (
            "evidence/oracle/conversation-2026-12-23/README.md",
            "evidence/oracle/conversation-2026-12-23/README.md@abc123",
            "evidence/oracle/conversation-2026-12-23/README.md@" + "z" * 40,
            "evidence/oracle/conversation-2026-12-23/README.md@" + REV.upper(),
        )
        for name in names:
            self.assertIsNone(self.review(evidence={"name": name, "text": ROW}))

    def test_unapproved_or_empty_evidence_path_is_none(self):
        for name in (
            "docs/oracle/README.md@" + REV,
            "other/evidence/oracle/README.md@" + REV,
            "evidence/oracle/@" + REV,
        ):
            self.assertIsNone(self.review(evidence={"name": name, "text": ROW}))


if __name__ == "__main__":
    unittest.main()
