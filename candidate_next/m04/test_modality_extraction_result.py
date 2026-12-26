"""Tests du contrat de résultat B81-M04-MODALITY-EXTRACTION-RESULT.

Tracé SFD : PRODUCT:F09/F10/F11/F15 (extraction fidèle, OCR/PDF, documents,
outils métiers : contenu et citations rattachés à la source), INT:INT02/INT03
(jugement : preuve contraire, options réversibles ; raisonnement : méthode
minimale, vérification sur retour externe discriminant).

Nominaux et négatifs, aucune exécution hors processus, aucun réseau, aucun
runtime, aucune donnée réelle. Cas exigés : candidat absent, candidat
contradictoire, mismatch de source, plages invalidées, complétude non
fabricable, contenu et preuve moteur non fabricables.

Exécution de référence (depuis la racine du dépôt) :
    python3 -m unittest discover -s candidate_next/m04 -p test_modality_extraction_result.py
"""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import modality_extraction_result as met  # noqa: E402
from modality_extraction_result import (  # noqa: E402
    CandidateRecord,
    Completeness,
    EngineClaim,
    EngineProof,
    EngineProvenance,
    EvidenceKind,
    ExtractionResult,
    Finding,
    Modality,
    RefusalCode,
    RegionSpan,
    SourceSpec,
    TimeSpan,
    build_result,
    content_digest,
)

DOC_SHA = content_digest("fixture-source-document")
VIDEO_SHA = content_digest("fixture-source-video")
OTHER_SHA = content_digest("fixture-other-source")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class ContractTestCase(unittest.TestCase):
    def setUp(self):
        self.doc = SourceSpec(
            sha256=DOC_SHA,
            span_kind="region",
            page_count=2,
            page_width=100.0,
            page_height=50.0,
        )
        self.video = SourceSpec(sha256=VIDEO_SHA, span_kind="time", duration_s=10.0)
        self.page0 = RegionSpan(0, 0.0, 0.0, 100.0, 50.0)
        self.page0_left = RegionSpan(0, 0.0, 0.0, 60.0, 50.0)
        self.page0_right = RegionSpan(0, 60.0, 0.0, 100.0, 50.0)

    def candidate(
        self,
        cid,
        modality,
        span,
        content,
        evidence=EvidenceKind.OBSERVED,
        confidence=0.9,
        source_sha=None,
        engine=None,
        proof=None,
        content_sha=None,
    ):
        return CandidateRecord(
            candidate_id=cid,
            modality=modality,
            span=span,
            content=content,
            content_sha256=content_digest(content) if content_sha is None else content_sha,
            evidence=evidence,
            confidence=confidence,
            source_sha256=DOC_SHA if source_sha is None else source_sha,
            engine=engine,
            engine_proof=proof,
        )

    def assertRefusal(self, code, fn, *args, **kwargs):
        with self.assertRaises(met.Refusal) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code, f"code de refus attendu {code}, obtenu {ctx.exception.code}")


class ResultContractTests(ContractTestCase):
    # ------------------------------------------------------------------ #
    # surface : distinct de l'entrée B68 et du consommateur B72
    # ------------------------------------------------------------------ #
    def test_schema_and_surface_stay_result_layer(self):
        self.assertEqual(met.SCHEMA, "B81-M04-MODALITY-EXTRACTION-RESULT/1")
        self.assertEqual(met.ENGINE_PROOF_STATUS, "RECORDED_UNVERIFIED")
        for banned in (
            "consume",
            "consumer",
            "dispatch",
            "ingest",
            "submit",
            "execute",
            "run",
            "invoke",
            "call_model",
            "budget",
            "provider",
        ):
            self.assertFalse(hasattr(met, banned), f"surface {banned} hors couche résultat")

    # ------------------------------------------------------------------ #
    # nominaux
    # ------------------------------------------------------------------ #
    def test_nominal_ocr_region_complete_observed(self):
        artifact = b"fixture-engine-run-log"
        candidate = self.candidate(
            "ocr-1",
            Modality.OCR,
            self.page0,
            "TOTAL 42",
            engine=EngineClaim("tesseract-fixture", "5.0-fixture"),
            proof=EngineProof(artifact=artifact, proof_sha256=sha256_bytes(artifact)),
        )
        result = build_result(self.doc, [candidate], declared_missing=[], extent=[self.page0])
        self.assertEqual(result.completeness, Completeness.COMPLETE)
        self.assertEqual(len(result.findings), 1)
        finding = result.findings[0]
        self.assertEqual(finding.candidate_id, "ocr-1")
        self.assertEqual(finding.content, "TOTAL 42")
        self.assertEqual(finding.content_sha256, content_digest("TOTAL 42"))
        self.assertEqual(finding.evidence, EvidenceKind.OBSERVED)
        self.assertEqual(finding.confidence, 0.9)
        self.assertEqual(finding.source_sha256, DOC_SHA)
        self.assertEqual(finding.span, self.page0)
        self.assertEqual(result.missing, ())
        self.assertEqual(result.conflicts, ())
        self.assertEqual(len(result.provenance), 1)
        self.assertEqual(result.provenance[0].engine_id, "tesseract-fixture")
        self.assertEqual(result.provenance[0].proof_sha256, sha256_bytes(artifact))
        self.assertEqual(result.provenance[0].proof_status, "RECORDED_UNVERIFIED")
        self.assertEqual(result.schema, met.SCHEMA)

    def test_nominal_transcript_partial_with_missing_range(self):
        candidates = [
            self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 4.0), "bonjour", source_sha=VIDEO_SHA),
            self.candidate("tr-2", Modality.TRANSCRIPT, TimeSpan(6.0, 10.0), "au revoir", source_sha=VIDEO_SHA),
        ]
        result = build_result(
            self.video,
            candidates,
            declared_missing=[TimeSpan(4.0, 6.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )
        self.assertEqual(result.completeness, Completeness.PARTIAL)
        self.assertEqual([f.candidate_id for f in result.findings], ["tr-1", "tr-2"])
        self.assertEqual(result.missing, (TimeSpan(4.0, 6.0),))
        self.assertEqual(result.conflicts, ())

    def test_vision_observed_with_interpretive_overlap_is_not_a_conflict(self):
        observed = self.candidate("vis-obs", Modality.VISION, self.page0, "LOGO ACME")
        interpretive = self.candidate(
            "vis-int",
            Modality.VISION,
            self.page0,
            "une enseigne commerciale",
            evidence=EvidenceKind.INTERPRETIVE,
            confidence=0.4,
        )
        result = build_result(self.doc, [interpretive, observed], declared_missing=[], extent=[self.page0])
        self.assertEqual(result.completeness, Completeness.COMPLETE)
        self.assertEqual(len(result.findings), 2)
        self.assertEqual(result.conflicts, ())
        by_id = {f.candidate_id: f for f in result.findings}
        self.assertEqual(by_id["vis-int"].evidence, EvidenceKind.INTERPRETIVE)
        self.assertEqual(by_id["vis-obs"].evidence, EvidenceKind.OBSERVED)

    # ------------------------------------------------------------------ #
    # jamais de fabrication : contenu, complétude, preuve moteur
    # ------------------------------------------------------------------ #
    def test_interpretive_only_never_completes_coverage(self):
        candidate = self.candidate(
            "vis-int",
            Modality.VISION,
            self.page0,
            "une page de facture",
            evidence=EvidenceKind.INTERPRETIVE,
        )
        result = build_result(self.doc, [candidate], declared_missing=[self.page0], extent=[self.page0])
        self.assertEqual(result.completeness, Completeness.PARTIAL)
        self.assertNotEqual(result.completeness, Completeness.COMPLETE)
        self.assertEqual(result.missing, (self.page0,))
        self.assertEqual(result.findings[0].evidence, EvidenceKind.INTERPRETIVE)

    def test_absent_candidate_yields_absent_result(self):
        result = build_result(self.video, [], declared_missing=[TimeSpan(0.0, 10.0)], extent=[TimeSpan(0.0, 10.0)])
        self.assertEqual(result.completeness, Completeness.ABSENT)
        self.assertEqual(result.findings, ())
        self.assertEqual(result.missing, (TimeSpan(0.0, 10.0),))
        self.assertEqual(result.conflicts, ())
        self.assertEqual(result.provenance, ())

    def test_absent_candidate_cannot_fabricate_content(self):
        fabricated = Finding(
            candidate_id="ghost",
            modality=Modality.OCR,
            span=self.page0,
            content="TOTAL 999",
            content_sha256=content_digest("TOTAL 999"),
            evidence=EvidenceKind.OBSERVED,
            confidence=0.5,
            source_sha256=DOC_SHA,
        )
        self.assertRefusal(
            RefusalCode.CONTENT_UNBACKED,
            ExtractionResult,
            source=self.doc,
            extent=(self.page0,),
            completeness=Completeness.PARTIAL,
            findings=(fabricated,),
            missing=(self.page0,),
            conflicts=(),
            candidates=(),
            provenance=(),
        )

    def test_backed_finding_with_altered_content_is_refused(self):
        candidate = self.candidate("ocr-1", Modality.OCR, self.page0, "TOTAL 42")
        altered = Finding(
            candidate_id="ocr-1",
            modality=Modality.OCR,
            span=self.page0,
            content="TOTAL 1000000",
            content_sha256=content_digest("TOTAL 1000000"),
            evidence=EvidenceKind.OBSERVED,
            confidence=0.9,
            source_sha256=DOC_SHA,
        )
        self.assertRefusal(
            RefusalCode.CONTENT_UNBACKED,
            ExtractionResult,
            source=self.doc,
            extent=(self.page0,),
            completeness=Completeness.COMPLETE,
            findings=(altered,),
            missing=(),
            conflicts=(),
            candidates=(candidate,),
            provenance=(),
        )

    def test_completeness_cannot_be_fabricated(self):
        candidate = self.candidate("ocr-1", Modality.OCR, self.page0, "TOTAL 42")
        self.assertRefusal(
            RefusalCode.COMPLETENESS_MISMATCH,
            ExtractionResult,
            source=self.doc,
            extent=(self.page0,),
            completeness=Completeness.ABSENT,
            findings=(Finding(
                candidate_id="ocr-1",
                modality=Modality.OCR,
                span=self.page0,
                content="TOTAL 42",
                content_sha256=content_digest("TOTAL 42"),
                evidence=EvidenceKind.OBSERVED,
                confidence=0.9,
                source_sha256=DOC_SHA,
            ),),
            missing=(),
            conflicts=(),
            candidates=(candidate,),
            provenance=(),
        )

    def test_engine_proof_unbacked_or_mismatched_is_refused(self):
        artifact = b"fixture-engine-run-log"
        proof = EngineProof(artifact=artifact, proof_sha256=sha256_bytes(artifact))
        claim = EngineClaim("tesseract-fixture", "5.0-fixture")
        self.assertRefusal(
            RefusalCode.ENGINE_PROOF_UNBACKED,
            self.candidate,
            "ocr-1",
            Modality.OCR,
            self.page0,
            "TOTAL 42",
            engine=claim,
        )
        self.assertRefusal(
            RefusalCode.ENGINE_PROOF_UNATTRIBUTED,
            self.candidate,
            "ocr-1",
            Modality.OCR,
            self.page0,
            "TOTAL 42",
            proof=proof,
        )
        self.assertRefusal(
            RefusalCode.ENGINE_PROOF_DIGEST_MISMATCH,
            EngineProof,
            artifact=artifact,
            proof_sha256=OTHER_SHA,
        )

    def test_engine_provenance_verification_is_not_constructible(self):
        provenance = EngineProvenance(
            candidate_id="ocr-1",
            engine_id="tesseract-fixture",
            engine_version="5.0-fixture",
            proof_sha256=OTHER_SHA,
        )
        self.assertEqual(provenance.proof_status, "RECORDED_UNVERIFIED")
        self.assertNotIn("proof_status", EngineProvenance.__dataclass_fields__)
        with self.assertRaises(TypeError):
            EngineProvenance(
                candidate_id="ocr-1",
                engine_id="tesseract-fixture",
                engine_version="5.0-fixture",
                proof_sha256=OTHER_SHA,
                proof_status="VERIFIED",
            )

    # ------------------------------------------------------------------ #
    # candidats absents / contradictoires / mismatch source
    # ------------------------------------------------------------------ #
    def test_contradictory_candidates_are_flagged_and_excluded(self):
        left = self.candidate("ocr-a", Modality.OCR, self.page0, "TOTAL 42")
        right = self.candidate("ocr-b", Modality.OCR, self.page0, "TOTAL 43")
        result = build_result(
            self.doc,
            [left, right],
            declared_missing=[self.page0],
            extent=[self.page0],
        )
        self.assertEqual(result.completeness, Completeness.ABSENT)
        self.assertEqual(result.findings, ())
        self.assertEqual(len(result.conflicts), 1)
        self.assertEqual(result.conflicts[0].candidate_ids, ("ocr-a", "ocr-b"))
        disputed = {cid for conflict in result.conflicts for cid in conflict.candidate_ids}
        self.assertEqual(disputed, {"ocr-a", "ocr-b"})
        self.assertEqual(result.missing, (self.page0,))

    def test_contradictory_pair_excluded_while_clean_candidate_survives(self):
        first = self.candidate("ocr-a", Modality.OCR, self.page0_left, "TOTAL 42")
        second = self.candidate("ocr-b", Modality.OCR, self.page0_left, "TOTAL 43")
        clean = self.candidate("ocr-c", Modality.OCR, self.page0_right, "SIGNATURE")
        result = build_result(
            self.doc,
            [first, second, clean],
            declared_missing=[self.page0_left],
            extent=[self.page0],
        )
        self.assertEqual(result.completeness, Completeness.PARTIAL)
        self.assertEqual([f.candidate_id for f in result.findings], ["ocr-c"])
        self.assertEqual(len(result.conflicts), 1)
        self.assertEqual(result.conflicts[0].candidate_ids, ("ocr-a", "ocr-b"))
        self.assertEqual(result.conflicts[0].contents, ("TOTAL 42", "TOTAL 43"))
        self.assertEqual(result.missing, (self.page0_left,))

    def test_conflicted_candidate_cannot_be_laundered_into_findings(self):
        first = self.candidate("ocr-a", Modality.OCR, self.page0_left, "TOTAL 42")
        second = self.candidate("ocr-b", Modality.OCR, self.page0_left, "TOTAL 43")
        self.assertRefusal(
            RefusalCode.FINDING_SET_MISMATCH,
            ExtractionResult,
            source=self.doc,
            extent=(self.page0,),
            completeness=Completeness.ABSENT,
            findings=(Finding(
                candidate_id="ocr-a",
                modality=Modality.OCR,
                span=self.page0_left,
                content="TOTAL 42",
                content_sha256=content_digest("TOTAL 42"),
                evidence=EvidenceKind.OBSERVED,
                confidence=0.9,
                source_sha256=DOC_SHA,
            ),),
            missing=(self.page0,),
            conflicts=(),
            candidates=(first, second),
            provenance=(),
        )

    def test_identical_duplicates_are_not_contradictory(self):
        first = self.candidate("ocr-a", Modality.OCR, self.page0, "TOTAL 42")
        twin = self.candidate("ocr-b", Modality.OCR, self.page0, "TOTAL 42")
        result = build_result(self.doc, [first, twin], declared_missing=[], extent=[self.page0])
        self.assertEqual(result.conflicts, ())
        self.assertEqual(result.completeness, Completeness.COMPLETE)
        self.assertEqual(len(result.findings), 2)

    def test_source_digest_mismatch_is_refused(self):
        candidate = self.candidate(
            "ocr-1",
            Modality.OCR,
            self.page0,
            "TOTAL 42",
            source_sha=OTHER_SHA,
        )
        self.assertRefusal(
            RefusalCode.SOURCE_DIGEST_MISMATCH,
            build_result,
            self.doc,
            [candidate],
            declared_missing=[],
            extent=[self.page0],
        )
        self.assertRefusal(
            RefusalCode.SOURCE_DIGEST_MISMATCH,
            build_result,
            self.video,
            [self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 4.0), "salut", source_sha=DOC_SHA)],
            declared_missing=[TimeSpan(4.0, 10.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )

    # ------------------------------------------------------------------ #
    # validation des plages (région / temps)
    # ------------------------------------------------------------------ #
    def test_invalid_ranges_are_refused(self):
        for bad in (
            lambda: TimeSpan(5.0, 5.0),
            lambda: TimeSpan(6.0, 2.0),
            lambda: TimeSpan(-1.0, 3.0),
            lambda: TimeSpan(0.0, float("nan")),
            lambda: TimeSpan(0.0, float("inf")),
            lambda: RegionSpan(0, 10.0, 0.0, 5.0, 5.0),
            lambda: RegionSpan(0, 0.0, 0.0, 0.0, 5.0),
            lambda: RegionSpan(-1, 0.0, 0.0, 5.0, 5.0),
            lambda: RegionSpan(True, 0.0, 0.0, 5.0, 5.0),
            lambda: RegionSpan(0, 0.0, float("nan"), 5.0, 5.0),
        ):
            self.assertRefusal(RefusalCode.INVALID_RANGE, bad)

    def test_ranges_out_of_source_are_refused(self):
        self.assertRefusal(
            RefusalCode.RANGE_OUT_OF_SOURCE,
            build_result,
            self.doc,
            [self.candidate("ocr-1", Modality.OCR, RegionSpan(2, 0.0, 0.0, 10.0, 10.0), "X")],
            declared_missing=[],
            extent=[self.page0],
        )
        self.assertRefusal(
            RefusalCode.RANGE_OUT_OF_SOURCE,
            build_result,
            self.doc,
            [self.candidate("ocr-1", Modality.OCR, RegionSpan(0, 0.0, 0.0, 101.0, 50.0), "X")],
            declared_missing=[],
            extent=[self.page0],
        )
        self.assertRefusal(
            RefusalCode.RANGE_OUT_OF_SOURCE,
            build_result,
            self.video,
            [self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 10.5), "X", source_sha=VIDEO_SHA)],
            declared_missing=[TimeSpan(0.0, 10.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )

    def test_modality_and_span_kind_rules(self):
        self.assertRefusal(
            RefusalCode.MODALITY_SPAN_MISMATCH,
            self.candidate,
            "tr-1",
            Modality.TRANSCRIPT,
            self.page0,
            "X",
        )
        self.assertRefusal(
            RefusalCode.MODALITY_SPAN_MISMATCH,
            self.candidate,
            "ocr-1",
            Modality.OCR,
            TimeSpan(0.0, 4.0),
            "X",
        )
        self.assertRefusal(
            RefusalCode.SPAN_KIND_MISMATCH,
            build_result,
            self.doc,
            [self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 4.0), "X")],
            declared_missing=[TimeSpan(4.0, 10.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )
        self.assertRefusal(
            RefusalCode.SPAN_KIND_MISMATCH,
            build_result,
            self.video,
            [self.candidate("vis-1", Modality.VISION, self.page0, "X", source_sha=VIDEO_SHA)],
            declared_missing=[TimeSpan(0.0, 10.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )
        ok = self.candidate("vis-2", Modality.VISION, TimeSpan(0.0, 4.0), "X", source_sha=VIDEO_SHA)
        result = build_result(
            self.video,
            [ok],
            declared_missing=[TimeSpan(4.0, 10.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )
        self.assertEqual(result.completeness, Completeness.PARTIAL)

    def test_invalid_confidence_and_identity_fields_are_refused(self):
        for bad_confidence in (-0.01, 1.01, float("nan"), True, "0.5", None):
            self.assertRefusal(
                RefusalCode.INVALID_CONFIDENCE,
                self.candidate,
                "ocr-1",
                Modality.OCR,
                self.page0,
                "X",
                confidence=bad_confidence,
            )
        self.assertRefusal(
            RefusalCode.CONTENT_DIGEST_MISMATCH,
            self.candidate,
            "ocr-1",
            Modality.OCR,
            self.page0,
            "X",
            content_sha=OTHER_SHA,
        )
        self.assertRefusal(
            RefusalCode.INVALID_CANDIDATE,
            self.candidate,
            "  ",
            Modality.OCR,
            self.page0,
            "X",
        )

    def test_duplicate_candidate_ids_are_refused(self):
        first = self.candidate("ocr-1", Modality.OCR, self.page0_left, "TOTAL 42")
        twin_id = self.candidate("ocr-1", Modality.OCR, self.page0_right, "SIGNATURE")
        self.assertRefusal(
            RefusalCode.DUPLICATE_CANDIDATE_ID,
            build_result,
            self.doc,
            [first, twin_id],
            declared_missing=[],
            extent=[self.page0],
        )

    # ------------------------------------------------------------------ #
    # missing range : exactitude obligatoire
    # ------------------------------------------------------------------ #
    def test_missing_range_underreported_is_refused(self):
        candidate = self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 4.0), "bonjour", source_sha=VIDEO_SHA)
        self.assertRefusal(
            RefusalCode.MISSING_RANGE_UNDERREPORTED,
            build_result,
            self.video,
            [candidate],
            declared_missing=[TimeSpan(5.0, 6.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )
        self.assertRefusal(
            RefusalCode.MISSING_RANGE_UNDERREPORTED,
            build_result,
            self.video,
            [candidate],
            declared_missing=[],
            extent=[TimeSpan(0.0, 10.0)],
        )

    def test_missing_range_over_coverage_is_refused(self):
        candidate = self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 4.0), "bonjour", source_sha=VIDEO_SHA)
        self.assertRefusal(
            RefusalCode.MISSING_RANGE_OVERLAPS_COVERAGE,
            build_result,
            self.video,
            [candidate],
            declared_missing=[TimeSpan(4.0, 10.0), TimeSpan(0.0, 2.0)],
            extent=[TimeSpan(0.0, 10.0)],
        )

    def test_missing_range_outside_extent_is_refused(self):
        candidate = self.candidate("tr-1", Modality.TRANSCRIPT, TimeSpan(0.0, 4.0), "bonjour", source_sha=VIDEO_SHA)
        self.assertRefusal(
            RefusalCode.MISSING_RANGE_OUT_OF_EXTENT,
            build_result,
            self.video,
            [candidate],
            declared_missing=[TimeSpan(5.0, 9.0)],
            extent=[TimeSpan(0.0, 4.0)],
        )


if __name__ == "__main__":
    unittest.main()
