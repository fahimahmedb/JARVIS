"""Tests for the M04-provenance -> M05-finish binding gate (chat.py caller).

Nominal, boundary and adversarial coverage for
``V27-AI-M05-M04-M05-PROVENANCE-FINISH-c12de08d``. Zero skipped tests: every
case below executes and must pass.
"""
import hashlib
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from v27_m04_m05_provenance_finish_binding_gate import (  # noqa: E402
    BINDING_KEYS,
    CRITERION_ID,
    EVIDENCE_INVALID,
    INPUT_INVALID,
    JOURNEY_MISMATCH,
    LOCAL_SCOPE,
    MISMATCH,
    PROVENANCE_MALFORMED,
    PROVENANCE_MISMATCH,
    PROVENANCE_MISSING,
    RECEIPT_INVALID,
    SCHEMA_FINISH_PROOF,
    SCHEMA_JOURNEY,
    TARGET_REFS,
    BindingError,
    build_finish_proof,
    make_candidate_evidence,
    make_m04_export_receipt,
    provenance_digest,
    run_chat_finish_journey,
    validate_candidate_evidence,
    verify_finish_journey,
    verify_finish_proof,
    verify_m04_export_receipt,
)

JOURNEY = "journey-m04-m05-0001"
OTHER_JOURNEY = "journey-other-0002"
PROVENANCE_PAYLOAD = {
    "export": "m04-provenance",
    "source_version": "v1.0.0",
    "files": [{"path": "a.txt", "sha256": "a" * 64, "size": 3}],
}
EVIDENCE_RECEIPT = "b" * 64
CONVERSATION = "cid-42"
REQUEST = "tid-0001"


def receipt(journey_id=JOURNEY, provenance=None):
    return make_m04_export_receipt(
        journey_id, PROVENANCE_PAYLOAD if provenance is None else provenance)


def digest():
    return provenance_digest(PROVENANCE_PAYLOAD)


def evidence(journey_id=JOURNEY):
    return make_candidate_evidence(
        journey_id, "PRODUCT:F04", EVIDENCE_RECEIPT, "candidate observed")


def proof(journey_id=JOURNEY, path=""):
    return build_finish_proof(
        evidence(journey_id), journey_id=journey_id,
        m04_provenance_digest=digest(), m04_export_receipt=receipt(journey_id),
        evidence_path=path)


def journey(conversation=CONVERSATION, request=REQUEST):
    return run_chat_finish_journey(
        JOURNEY, evidence(), receipt(), conversation=conversation,
        request=request)


def resign_proof(body):
    """Recompute proof_sha256 after a deliberate body tamper."""
    forged = dict(body)
    forged["proof_sha256"] = provenance_digest(
        {k: v for k, v in forged.items() if k != "proof_sha256"})
    return forged


def resign_journey(body):
    forged = dict(body)
    forged["journey_sha256"] = provenance_digest(
        {k: v for k, v in forged.items() if k != "journey_sha256"})
    return forged


def resign_receipt(body):
    forged = dict(body)
    forged["receipt_sha256"] = provenance_digest(
        {k: v for k, v in forged.items() if k != "receipt_sha256"})
    return forged


class TestProvenanceDigest(unittest.TestCase):
    def test_matches_sha256_of_canonical_json(self):
        expected = hashlib.sha256(
            json.dumps(PROVENANCE_PAYLOAD, sort_keys=True,
                       separators=(",", ":"), ensure_ascii=False,
                       allow_nan=False).encode("utf-8")
        ).hexdigest()
        self.assertEqual(digest(), expected)

    def test_deterministic_and_lowercase_hex(self):
        self.assertEqual(digest(), provenance_digest(dict(PROVENANCE_PAYLOAD)))
        self.assertRegex(digest(), r"^[0-9a-f]{64}$")

    def test_unserializable_payload_refused(self):
        with self.assertRaises(BindingError) as ctx:
            provenance_digest({"bad": object()})
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)


class TestMakeExportReceipt(unittest.TestCase):
    def test_nominal_receipt_is_self_bound(self):
        r = receipt()
        self.assertEqual(r["role"], "M04")
        self.assertEqual(r["journey_id"], JOURNEY)
        self.assertEqual(r["provenance_sha256"], digest())
        self.assertEqual(r["source_refs"], list(TARGET_REFS))
        self.assertTrue(verify_m04_export_receipt(
            r, journey_id=JOURNEY, provenance_digest_=digest()))

    def test_deterministic(self):
        self.assertEqual(receipt(), receipt())

    def test_empty_journey_refused(self):
        with self.assertRaises(BindingError) as ctx:
            make_m04_export_receipt("", PROVENANCE_PAYLOAD)
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_non_mapping_provenance_refused(self):
        for bad in (None, [], "text", 7):
            with self.assertRaises(BindingError) as ctx:
                make_m04_export_receipt(JOURNEY, bad)
            self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_empty_provenance_mapping_refused(self):
        with self.assertRaises(BindingError) as ctx:
            make_m04_export_receipt(JOURNEY, {})
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_untargeted_source_ref_refused(self):
        with self.assertRaises(BindingError) as ctx:
            make_m04_export_receipt(JOURNEY, PROVENANCE_PAYLOAD,
                                    source_refs=["PRODUCT:F99"])
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_duplicate_source_ref_refused(self):
        with self.assertRaises(BindingError) as ctx:
            make_m04_export_receipt(JOURNEY, PROVENANCE_PAYLOAD,
                                    source_refs=["PRODUCT:F04",
                                                 "PRODUCT:F04"])
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_empty_source_refs_refused(self):
        with self.assertRaises(BindingError) as ctx:
            make_m04_export_receipt(JOURNEY, PROVENANCE_PAYLOAD,
                                    source_refs=[])
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)


class TestVerifyExportReceipt(unittest.TestCase):
    def test_nominal(self):
        self.assertTrue(verify_m04_export_receipt(
            receipt(), journey_id=JOURNEY, provenance_digest_=digest()))

    def test_wrong_journey_refused(self):
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(receipt(), journey_id=OTHER_JOURNEY,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)

    def test_missing_digest_refused(self):
        for missing in (None, ""):
            with self.assertRaises(BindingError) as ctx:
                verify_m04_export_receipt(receipt(), journey_id=JOURNEY,
                                          provenance_digest_=missing)
            self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_malformed_digest_refused(self):
        for bad in (digest().upper(), digest()[:-1], 7, b"x"):
            with self.assertRaises(BindingError) as ctx:
                verify_m04_export_receipt(receipt(), journey_id=JOURNEY,
                                          provenance_digest_=bad)
            self.assertEqual(ctx.exception.reason, PROVENANCE_MALFORMED)

    def test_mismatched_digest_refused(self):
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(receipt(), journey_id=JOURNEY,
                                      provenance_digest_="c" * 64)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISMATCH)

    def test_non_mapping_receipt_refused(self):
        for bad in (None, "receipt", 3, []):
            with self.assertRaises(BindingError) as ctx:
                verify_m04_export_receipt(bad, journey_id=JOURNEY,
                                          provenance_digest_=digest())
            self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_receipt_missing_key_refused(self):
        r = receipt()
        del r["source_refs"]
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(r, journey_id=JOURNEY,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_tampered_receipt_hash_refused(self):
        r = receipt()
        r["receipt_sha256"] = "d" * 64
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(r, journey_id=JOURNEY,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_resigned_receipt_with_stale_provenance_digest_refused(self):
        stale = receipt()["provenance_sha256"]
        forged = dict(receipt(provenance={"export": "rewritten"}))
        forged["provenance_sha256"] = stale
        forged = resign_receipt(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(forged, journey_id=JOURNEY,
                                      provenance_digest_=stale)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISMATCH)

    def test_wrong_role_refused(self):
        forged = resign_receipt(dict(receipt(), role="M05"))
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(forged, journey_id=JOURNEY,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_untargeted_resigned_source_ref_refused(self):
        forged = dict(receipt(), source_refs=["PRODUCT:F99"])
        forged = resign_receipt(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(forged, journey_id=JOURNEY,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_empty_provenance_payload_refused(self):
        forged = resign_receipt(dict(receipt(), provenance={}))
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(forged, journey_id=JOURNEY,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_non_journey_id_refused(self):
        with self.assertRaises(BindingError) as ctx:
            verify_m04_export_receipt(receipt(), journey_id=None,
                                      provenance_digest_=digest())
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)


class TestValidateCandidateEvidence(unittest.TestCase):
    def test_nominal(self):
        self.assertEqual(validate_candidate_evidence(evidence(), JOURNEY),
                         evidence())

    def test_non_mapping_refused(self):
        for bad in (None, "ev", 5, []):
            with self.assertRaises(BindingError) as ctx:
                validate_candidate_evidence(bad, JOURNEY)
            self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_extra_key_refused(self):
        bad = dict(evidence(), extra="x")
        with self.assertRaises(BindingError) as ctx:
            validate_candidate_evidence(bad, JOURNEY)
        self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_missing_key_refused(self):
        bad = dict(evidence())
        del bad["observed"]
        with self.assertRaises(BindingError) as ctx:
            validate_candidate_evidence(bad, JOURNEY)
        self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_untargeted_criterion_refused(self):
        bad = dict(evidence(), criterion="PRODUCT:F99")
        with self.assertRaises(BindingError) as ctx:
            validate_candidate_evidence(bad, JOURNEY)
        self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_malformed_receipt_hash_refused(self):
        for bad in ("z" * 64, "a" * 63, None, 7):
            with self.assertRaises(BindingError) as ctx:
                validate_candidate_evidence(
                    dict(evidence(), receipt_sha256=bad), JOURNEY)
            self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_blank_or_multiline_observed_refused(self):
        for bad in ("", "   ", "line\nbreak", "nul\x00l"):
            with self.assertRaises(BindingError) as ctx:
                validate_candidate_evidence(
                    dict(evidence(), observed=bad), JOURNEY)
            self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_journey_mismatch_refused(self):
        with self.assertRaises(BindingError) as ctx:
            validate_candidate_evidence(evidence(), OTHER_JOURNEY)
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)


class TestBuildFinishProofNominal(unittest.TestCase):
    def test_binding_carries_the_m04_digest_and_receipt_hash(self):
        p = proof()
        self.assertEqual(p["schema"], SCHEMA_FINISH_PROOF)
        self.assertEqual(p["criterion_id"], CRITERION_ID)
        self.assertEqual(p["scope"], LOCAL_SCOPE)
        self.assertIs(p["product_qualified"], False)
        self.assertEqual(p["target_refs"], list(TARGET_REFS))
        self.assertEqual(
            set(p["provenance_binding"]), set(BINDING_KEYS))
        self.assertEqual(p["provenance_binding"]["m04_provenance_sha256"],
                         digest())
        self.assertEqual(p["provenance_binding"]["m04_export_receipt_sha256"],
                         receipt()["receipt_sha256"])

    def test_proof_verifies_with_and_without_receipt(self):
        self.assertTrue(verify_finish_proof(proof()))
        self.assertTrue(verify_finish_proof(proof(),
                                             m04_export_receipt=receipt()))

    def test_deterministic(self):
        self.assertEqual(proof(), proof())

    def test_relative_evidence_path_accepted(self):
        self.assertEqual(proof(path="evidence/lot/x.md")["evidence_path"],
                         "evidence/lot/x.md")
        self.assertEqual(proof(path="")["evidence_path"], "")

    def test_absolute_evidence_path_refused(self):
        for bad in ("/etc/pass", "C:/win", "../up.md", "a/../../b"):
            with self.assertRaises(BindingError) as ctx:
                proof(path=bad)
            self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_journey_id_at_length_boundary(self):
        jid = "j" * 128
        p = proof(journey_id=jid)
        self.assertEqual(p["journey_id"], jid)
        with self.assertRaises(BindingError) as ctx:
            proof(journey_id="j" * 129)
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_empty_journey_id_refused(self):
        with self.assertRaises(BindingError) as ctx:
            proof(journey_id="")
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)


class TestFailClosedBeforeFinishProof(unittest.TestCase):
    """Negative acceptance: missing/mismatched digest fails before the proof."""

    def test_missing_digest_wins_over_missing_receipt(self):
        # Provenance presence is evaluated before receipt presence: the
        # refusal happens while no finish-proof body has been assembled.
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest=None,
                               m04_export_receipt=None)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_missing_digest_with_valid_receipt_refused(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest="",
                               m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_missing_digest_wins_over_invalid_evidence(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof("not-evidence", journey_id=JOURNEY,
                               m04_provenance_digest=None,
                               m04_export_receipt=None)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_malformed_digest_with_missing_receipt_refused(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest="XYZ",
                               m04_export_receipt=None)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MALFORMED)

    def test_synthetic_digest_without_m04_export_receipt_rejected(self):
        # The failing test: a well-formed digest with no export receipt
        # backing it never reaches candidate-evidence handling.
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest=digest(),
                               m04_export_receipt=None)
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_synthetic_digest_not_from_receipt_refused(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest="c" * 64,
                               m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISMATCH)

    def test_uppercase_digest_refused(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest=digest().upper(),
                               m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, PROVENANCE_MALFORMED)

    def test_digest_from_other_journey_receipt_refused(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(), journey_id=JOURNEY,
                               m04_provenance_digest=digest(),
                               m04_export_receipt=receipt(
                                   journey_id=OTHER_JOURNEY))
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)

    def test_invalid_evidence_refused_only_after_provenance_passes(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(dict(evidence(), criterion="PRODUCT:F99"),
                               journey_id=JOURNEY,
                               m04_provenance_digest=digest(),
                               m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_evidence_journey_mismatch_refused_after_provenance(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(evidence(journey_id=OTHER_JOURNEY),
                               journey_id=JOURNEY,
                               m04_provenance_digest=digest(),
                               m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)

    def test_non_mapping_evidence_refused(self):
        with self.assertRaises(BindingError) as ctx:
            build_finish_proof(None, journey_id=JOURNEY,
                               m04_provenance_digest=digest(),
                               m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)


class TestFinishProofRejectsUnboundEvidence(unittest.TestCase):
    """Nominal acceptance: no M04 provenance binding -> no finish proof."""

    def test_binding_removed_refused(self):
        forged = dict(proof())
        forged["provenance_binding"] = {}
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_partial_binding_refused(self):
        forged = dict(proof())
        forged["provenance_binding"] = {"m04_provenance_sha256": digest()}
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_malformed_bound_digest_refused(self):
        forged = dict(proof())
        forged["provenance_binding"] = {
            "m04_provenance_sha256": "nope",
            "m04_export_receipt_sha256": receipt()["receipt_sha256"],
        }
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MALFORMED)

    def test_forged_bound_receipt_hash_refused(self):
        forged = dict(proof())
        forged["provenance_binding"] = {
            "m04_provenance_sha256": digest(),
            "m04_export_receipt_sha256": "e" * 64,
        }
        forged = resign_proof(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged, m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISMATCH)

    def test_forged_bound_digest_refused_against_receipt(self):
        forged = dict(proof())
        forged["provenance_binding"] = {
            "m04_provenance_sha256": "c" * 64,
            "m04_export_receipt_sha256": receipt()["receipt_sha256"],
        }
        forged = resign_proof(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged, m04_export_receipt=receipt())
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISMATCH)

    def test_missing_proof_key_refused(self):
        forged = dict(proof())
        del forged["candidate_evidence"]
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_tampered_proof_digest_refused(self):
        forged = dict(proof(), scope="something else")
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_non_dict_proof_refused(self):
        for bad in (None, "proof", 3, []):
            with self.assertRaises(BindingError) as ctx:
                verify_finish_proof(bad)
            self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_proof_with_foreign_receipt_refused(self):
        with self.assertRaises(BindingError) as ctx:
            verify_finish_proof(proof(),
                                m04_export_receipt=receipt(
                                    journey_id=OTHER_JOURNEY))
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)


class TestChatFinishJourney(unittest.TestCase):
    """Nominal acceptance: one journey, both receipts, digest passed in."""

    def test_nominal_journey_records_both_receipts(self):
        j = journey()
        self.assertTrue(verify_finish_journey(j))
        self.assertEqual(j["schema"], SCHEMA_JOURNEY)
        self.assertEqual(j["conversation"], CONVERSATION)
        self.assertEqual(j["request"], REQUEST)
        self.assertEqual(j["receipt_count"], 2)
        self.assertEqual(
            set(j["receipts"]),
            {"m04_export_receipt_sha256", "m05_finish_proof_sha256"})
        self.assertEqual(j["receipts"]["m04_export_receipt_sha256"],
                         receipt()["receipt_sha256"])
        self.assertEqual(j["receipts"]["m05_finish_proof_sha256"],
                         j["finish_proof"]["proof_sha256"])

    def test_caller_passes_m04_digest_into_finish_proof(self):
        j = journey()
        binding = j["finish_proof"]["provenance_binding"]
        self.assertEqual(binding["m04_provenance_sha256"], digest())
        self.assertEqual(binding["m04_provenance_sha256"],
                         j["m04_export_receipt"]["provenance_sha256"])
        self.assertEqual(binding["m04_export_receipt_sha256"],
                         j["m04_export_receipt"]["receipt_sha256"])

    def test_journey_is_single_record_with_two_embedded_receipts(self):
        j = journey()
        self.assertIsInstance(j["m04_export_receipt"], dict)
        self.assertIsInstance(j["finish_proof"], dict)
        self.assertTrue(verify_finish_journey(
            j, journey_id=JOURNEY))

    def test_deterministic(self):
        self.assertEqual(journey(), journey())

    def test_empty_conversation_and_request_accepted(self):
        j = journey(conversation="", request="")
        self.assertEqual(j["conversation"], "")
        self.assertEqual(j["request"], "")
        self.assertTrue(verify_finish_journey(j))

    def test_expected_journey_id_mismatch_refused(self):
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(journey(), journey_id=OTHER_JOURNEY)
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)

    def test_missing_receipt_refused_before_any_journey(self):
        with self.assertRaises(BindingError) as ctx:
            run_chat_finish_journey(JOURNEY, evidence(), None)
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_receipt_without_provenance_digest_refused(self):
        with self.assertRaises(BindingError) as ctx:
            run_chat_finish_journey(JOURNEY, evidence(),
                                    {"provenance_sha256": None})
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_receipt_like_dict_without_provenance_key_refused(self):
        # A synthetic digest planted on an ad-hoc mapping is not an M04
        # export receipt: the structural check refuses it.
        with self.assertRaises(BindingError) as ctx:
            run_chat_finish_journey(
                JOURNEY, evidence(), {"provenance_sha256": digest()})
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_invalid_evidence_refused_by_caller(self):
        with self.assertRaises(BindingError) as ctx:
            run_chat_finish_journey(JOURNEY, "not-evidence", receipt())
        self.assertEqual(ctx.exception.reason, EVIDENCE_INVALID)

    def test_non_string_conversation_refused(self):
        for bad in (7, None, ["cid"]):
            with self.assertRaises(BindingError) as ctx:
                run_chat_finish_journey(JOURNEY, evidence(), receipt(),
                                         conversation=bad)
            self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_multiline_request_refused(self):
        with self.assertRaises(BindingError) as ctx:
            run_chat_finish_journey(JOURNEY, evidence(), receipt(),
                                    request="line\nbreak")
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)


class TestJourneyTampering(unittest.TestCase):
    """Adversarial: every one-journey inconsistency fails closed."""

    def test_non_dict_journey_refused(self):
        for bad in (None, "journey", 3, []):
            with self.assertRaises(BindingError) as ctx:
                verify_finish_journey(bad)
            self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_missing_journey_key_refused(self):
        forged = dict(journey())
        del forged["receipts"]
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_extra_journey_key_refused(self):
        forged = dict(journey(), extra="x")
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_stripped_embedded_receipt_refused(self):
        forged = dict(journey())
        forged["m04_export_receipt"] = None
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_stripped_embedded_proof_refused(self):
        forged = dict(journey())
        forged["finish_proof"] = None
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, INPUT_INVALID)

    def test_proof_without_binding_inside_journey_refused(self):
        forged = dict(journey())
        proof_body = dict(forged["finish_proof"])
        proof_body["provenance_binding"] = {}
        forged["finish_proof"] = resign_proof(proof_body)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, PROVENANCE_MISSING)

    def test_recorded_receipt_hash_swapped_refused(self):
        forged = dict(journey())
        forged["receipts"] = {
            "m04_export_receipt_sha256": receipt()["receipt_sha256"],
            "m05_finish_proof_sha256": receipt()["receipt_sha256"],
        }
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_receipt_count_one_refused(self):
        forged = dict(journey(), receipt_count=1)
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_receipt_count_two_without_second_receipt_key_refused(self):
        forged = dict(journey())
        forged["receipts"] = {
            "m04_export_receipt_sha256": receipt()["receipt_sha256"],
        }
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_foreign_embedded_receipt_refused(self):
        forged = dict(journey())
        forged["m04_export_receipt"] = receipt(journey_id=OTHER_JOURNEY)
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, JOURNEY_MISMATCH)

    def test_tampered_embedded_receipt_hash_refused(self):
        forged = dict(journey())
        receipt_body = dict(forged["m04_export_receipt"])
        receipt_body["receipt_sha256"] = "f" * 64
        forged["m04_export_receipt"] = receipt_body
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, RECEIPT_INVALID)

    def test_resigned_scope_claim_refused(self):
        forged = dict(journey(), scope="product qualification")
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_resigned_product_qualified_claim_refused(self):
        forged = dict(journey(), product_qualified=True)
        forged = resign_journey(forged)
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_journey_digest_tamper_refused(self):
        forged = dict(journey())
        forged["journey_sha256"] = "a" * 64
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)

    def test_conversation_tamper_refused(self):
        forged = dict(journey(), conversation="cid-evil")
        with self.assertRaises(BindingError) as ctx:
            verify_finish_journey(forged)
        self.assertEqual(ctx.exception.reason, MISMATCH)


if __name__ == "__main__":
    unittest.main()
