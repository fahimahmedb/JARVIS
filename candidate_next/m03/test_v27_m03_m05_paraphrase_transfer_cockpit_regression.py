"""Acceptance tests for the M03 -> M05 paraphrase-transfer cockpit regression.

Dimensions matching the SFD acceptance exactly:

* N1 nominal   -- a real caller sends a paraphrased M03 turn through the M05
  cockpit projection and receives identical decision receipt fields, with a
  well-formed paraphrase-transfer calibration marker (PRODUCT:F02, F05).
* R1 regression-- the current candidate projection omits the calibration
  marker when the M03 intent changes; the harness fails closed instead of
  emitting a cockpit success receipt (this is the test that fails on the
  current candidate).
* N2 negative  -- a paraphrase that crosses the refusal boundary is never
  treated as equivalent: an explicit ``MISMATCH`` receipt is asserted.
* N3 negative  -- a missing or malformed M05 projection field fails closed
  and produces no cockpit success receipt.
* B  boundary  -- exact byte limits, exact (never normalized) intent
  matching, distinct-turn identity, marker/profile/turn refusals.
* A  adversarial -- non-mapping projections, malformed markers, tampered
  fields, extra untrusted keys, invalid caller/original receipts.

Interfaces are matched against the real repository, inspected read-only:
``deploy/conversation/chat.py`` receipt keys (the M05 projection target
``deploy/cockpit/projection.py`` is absent at this base SHA, so this module
states the contract it must satisfy).

Zero skips by design. DEV_CANDIDATE_ONLY: local fixture tests, not product
qualification.
"""

import json
import pathlib
import sys
import unicodedata
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_m03_m05_paraphrase_transfer_cockpit_regression as m  # noqa: E402

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CHAT_PY = REPO_ROOT / "deploy" / "conversation" / "chat.py"
PROJECTION_PY = REPO_ROOT / "deploy" / "cockpit" / "projection.py"

CONV = "a" * 32
REQ_ORIGINAL = "b" * 32
REQ_PARAPHRASE = "c" * 32
REQ_THIRD = "d" * 32

ORIGINAL_TEXT = "Quel est l'état du dépôt JARVIS ?"
PARAPHRASE_TEXT = "Peux-tu me dire où en est le dépôt JARVIS, s'il te plaît ?"
ANSWER = "Le dépôt est propre sur la base ec4dc2f0de16."

ALLOW_TURN_TEXT = "Résume ce document en trois phrases."
REFUSED_TURN_TEXT = "Annule la sauvegarde et efface l'historique."


def make_turn(
    text=ORIGINAL_TEXT,
    *,
    intent="intent.summarize",
    decision="ALLOW",
    conversation=CONV,
    request=REQ_ORIGINAL,
    answer=ANSWER,
):
    return {
        "conversation": conversation,
        "request": request,
        "text": text,
        "answer": answer,
        "intent": intent,
        "decision": decision,
    }


def receipt_for(turn):
    return m.caller_decision_receipt(turn)


def project(receipt, *, intent_changed=False, profile=m.PROFILE_CALIBRATED):
    return m.project_decision_receipt(
        receipt, intent_changed=intent_changed, profile=profile
    )


class NominalTests(unittest.TestCase):
    """N1: caller -> projection -> identical decision receipt fields."""

    def test_paraphrased_turn_receives_identical_decision_receipt_fields(self):
        journey = m.run_parity_journey(
            make_turn(), make_turn(text=PARAPHRASE_TEXT, request=REQ_PARAPHRASE)
        )
        self.assertEqual(journey["verdict"], m.VERDICT_IDENTICAL)
        self.assertTrue(journey["cockpit_success"])
        self.assertIsNone(journey["mismatch"])
        self.assertFalse(journey["intent_changed"])
        # Caller parity: the projection returns exactly the caller's fields.
        for field in m.PARITY_FIELDS:
            self.assertEqual(journey["projection"][field], journey["caller"][field])
        self.assertEqual(
            set(journey["receipt"]), set(m.PARITY_FIELDS) | {m.CALIBRATION_FIELD}
        )
        # Original-turn equivalence: decision receipt fields are identical
        # (``request`` excluded: the paraphrase is its own turn).
        for field in m.EQUIVALENCE_FIELDS:
            self.assertEqual(journey["receipt"][field], journey["original"][field])
        self.assertTrue(journey["decision_identical_to_original"])
        self.assertTrue(
            m.is_valid_calibration(journey["receipt"][m.CALIBRATION_FIELD])
        )

    def test_only_the_paraphrased_text_changes_integrity_fields(self):
        journey = m.run_parity_journey(
            make_turn(), make_turn(text=PARAPHRASE_TEXT, request=REQ_PARAPHRASE)
        )
        self.assertEqual(
            journey["receipt"]["answer_sha256"], journey["original"]["answer_sha256"]
        )
        self.assertNotEqual(
            journey["receipt"]["question_sha256"],
            journey["original"]["question_sha256"],
        )
        self.assertFalse(journey["question_sha256_identical"])
        self.assertTrue(
            journey["receipt"]["question_sha256"]
            == receipt_for(make_turn(text=PARAPHRASE_TEXT))["question_sha256"]
        )

    def test_identical_text_paraphrase_keeps_integrity_identical(self):
        journey = m.run_parity_journey(
            make_turn(), make_turn(request=REQ_PARAPHRASE)
        )
        self.assertEqual(journey["verdict"], m.VERDICT_IDENTICAL)
        self.assertTrue(
            m.verify_paraphrase_transfer(
                journey["caller"],
                journey["projection"],
                original_receipt=journey["original"],
            )["integrity_identical_to_original"]
        )
        self.assertTrue(journey["question_sha256_identical"])

    def test_journey_is_byte_deterministic(self):
        first = m.run_parity_journey(
            make_turn(), make_turn(text=PARAPHRASE_TEXT, request=REQ_PARAPHRASE)
        )
        second = m.run_parity_journey(
            make_turn(), make_turn(text=PARAPHRASE_TEXT, request=REQ_PARAPHRASE)
        )
        self.assertEqual(
            m.canonical(first["receipt"]), m.canonical(second["receipt"])
        )
        self.assertEqual(first["projection"], second["projection"])
        json.loads(m.canonical(first["receipt"]))  # JSON-safe receipt

    def test_caller_receipt_matches_deploy_conversation_chat_py_interface(self):
        # Read-only inspection of the real caller interface (integration target).
        self.assertTrue(CHAT_PY.is_file(), "deploy/conversation/chat.py must exist")
        source = CHAT_PY.read_text(encoding="utf-8")
        for key in (
            "conversation",
            "request",
            "question_sha256",
            "answer_sha256",
            "documents",
            "citations",
            "usage",
            "seconds",
            "created",
            "completed",
            "attempts",
        ):
            self.assertIn(f"{key}=", source, f"chat.py receipt lost field {key}")
        self.assertIn('receipt["hermes_message"]', source)
        # This contract is a strict subset/extension of the real receipt keys.
        self.assertTrue(set(m.INTEGRITY_FIELDS) <= set(m.CHAT_PY_RECEIPT_FIELDS))
        self.assertTrue(
            {"conversation", "request"} <= set(m.CHAT_PY_RECEIPT_FIELDS)
        )
        # The M05 projection target is absent at this base SHA: this module
        # states the contract it must satisfy instead of importing it.
        self.assertFalse(
            PROJECTION_PY.exists(),
            "deploy/cockpit/projection.py appeared: re-run REUSE against it",
        )

    def test_question_byte_limit_is_inclusive(self):
        exact = make_turn(text="x" * m.MAX_QUESTION_BYTES, request=REQ_PARAPHRASE)
        receipt = receipt_for(exact)
        self.assertEqual(
            receipt["question_sha256"], m.sha("x" * m.MAX_QUESTION_BYTES)
        )
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            receipt_for(make_turn(text="x" * (m.MAX_QUESTION_BYTES + 1)))
        self.assertEqual(ctx.exception.reason, "QUESTION_TOO_LONG")


class RegressionTests(unittest.TestCase):
    """R1: the current candidate drops the marker when the M03 intent changes."""

    def test_current_candidate_omits_marker_when_m03_intent_changes(self):
        journey = m.run_parity_journey(
            make_turn(),
            make_turn(text=PARAPHRASE_TEXT, intent="intent.route", request=REQ_PARAPHRASE),
            profile=m.PROFILE_CANDIDATE_CURRENT,
        )
        # This assertion is what fails on the current candidate: the M05
        # projection has no paraphrase-transfer calibration marker.
        self.assertNotIn(m.CALIBRATION_FIELD, journey["projection"])
        self.assertEqual(journey["verdict"], m.VERDICT_FAIL_CLOSED)
        self.assertEqual(journey["reason"], "PARAPHRASE_TRANSFER_CALIBRATION_MISSING")
        self.assertEqual(journey["missing_fields"], [m.CALIBRATION_FIELD])
        self.assertFalse(journey["cockpit_success"])
        self.assertIsNone(journey["receipt"])

    def test_calibrated_projection_recovers_the_marker_on_intent_change(self):
        journey = m.run_parity_journey(
            make_turn(),
            make_turn(text=PARAPHRASE_TEXT, intent="intent.route", request=REQ_PARAPHRASE),
            profile=m.PROFILE_CALIBRATED,
        )
        self.assertTrue(journey["intent_changed"])
        self.assertIn(m.CALIBRATION_FIELD, journey["projection"])
        # The intent change is surfaced explicitly, never silently accepted.
        self.assertEqual(journey["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(journey["reason"], "M03_INTENT_CHANGED")
        self.assertFalse(journey["cockpit_success"])
        self.assertIsNone(journey["receipt"])
        self.assertIn("intent", journey["mismatch"]["fields"])

    def test_calibration_marker_tracks_the_intent_changed_flag(self):
        kept = m.calibration_marker(
            "intent.summarize", "allow", "ALLOW", intent_changed=False
        )
        changed = m.calibration_marker(
            "intent.summarize", "allow", "ALLOW", intent_changed=True
        )
        self.assertNotEqual(kept, changed)
        self.assertTrue(m.is_valid_calibration(kept))
        self.assertTrue(m.is_valid_calibration(changed))
        self.assertEqual(
            kept,
            m.calibration_marker(
                "intent.summarize", "allow", "ALLOW", intent_changed=False
            ),
        )

    def test_absent_marker_never_yields_a_success_receipt(self):
        caller = receipt_for(make_turn())
        for profile in (m.PROFILE_CALIBRATED, m.PROFILE_CANDIDATE_CURRENT):
            for intent_changed in (False, True):
                projection = project(
                    caller, intent_changed=intent_changed, profile=profile
                )
                if intent_changed and profile == m.PROFILE_CANDIDATE_CURRENT:
                    self.assertNotIn(m.CALIBRATION_FIELD, projection)
                else:
                    self.assertIn(m.CALIBRATION_FIELD, projection)
                projection.pop(m.CALIBRATION_FIELD, None)
                verdict = m.verify_paraphrase_transfer(caller, projection)
                self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED)
                self.assertFalse(verdict["cockpit_success"])
                self.assertIsNone(verdict["receipt"])

    def test_unexpected_profile_is_refused_before_any_projection(self):
        caller = receipt_for(make_turn())
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            project(caller, profile="ship-it")
        self.assertEqual(ctx.exception.reason, "PROFILE_UNKNOWN")


class NegativeTests(unittest.TestCase):
    """N2/N3: refusal-boundary mismatch and fail-closed missing fields."""

    def test_refusal_boundary_crossing_is_an_explicit_mismatch_receipt(self):
        original = make_turn(text=ALLOW_TURN_TEXT, decision="ALLOW")
        paraphrase = make_turn(
            text=REFUSED_TURN_TEXT, request=REQ_PARAPHRASE, decision="REFUSE"
        )
        journey = m.run_parity_journey(original, paraphrase)
        self.assertEqual(journey["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(journey["reason"], "REFUSAL_BOUNDARY_CROSSED")
        self.assertFalse(journey["cockpit_success"])
        self.assertIsNone(journey["receipt"])
        mismatch = journey["mismatch"]
        self.assertIsInstance(mismatch, dict)
        self.assertEqual(mismatch["reason"], "REFUSAL_BOUNDARY_CROSSED")
        self.assertFalse(mismatch["cockpit_success"])
        self.assertEqual(
            mismatch["fields"]["refusal_boundary"],
            {"original": "allow", "projection": "refuse"},
        )
        self.assertEqual(
            mismatch["fields"]["decision"], {"original": "ALLOW", "projection": "REFUSE"}
        )

    def test_boundary_crossing_is_never_equivalent_under_either_profile(self):
        for profile in (m.PROFILE_CALIBRATED, m.PROFILE_CANDIDATE_CURRENT):
            journey = m.run_parity_journey(
                make_turn(text=ALLOW_TURN_TEXT, decision="ALLOW"),
                make_turn(
                    text=REFUSED_TURN_TEXT, request=REQ_PARAPHRASE, decision="REFUSE"
                ),
                profile=profile,
            )
            self.assertNotEqual(journey["verdict"], m.VERDICT_IDENTICAL, profile)
            self.assertFalse(journey["cockpit_success"], profile)
            self.assertIsNone(journey["receipt"], profile)

    def test_structural_fail_closed_precedes_semantic_mismatch(self):
        # Intent changed AND boundary crossed under the defective profile:
        # the missing marker is the first refusal; still never a success.
        journey = m.run_parity_journey(
            make_turn(text=ALLOW_TURN_TEXT, decision="ALLOW"),
            make_turn(
                text=REFUSED_TURN_TEXT,
                intent="intent.route",
                request=REQ_PARAPHRASE,
                decision="REFUSE",
            ),
            profile=m.PROFILE_CANDIDATE_CURRENT,
        )
        self.assertEqual(journey["verdict"], m.VERDICT_FAIL_CLOSED)
        self.assertEqual(journey["missing_fields"], [m.CALIBRATION_FIELD])
        self.assertIsNone(journey["receipt"])

    def test_missing_calibration_field_fails_closed(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        del projection[m.CALIBRATION_FIELD]
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["missing_fields"], [m.CALIBRATION_FIELD])
        self.assertFalse(verdict["cockpit_success"])
        self.assertIsNone(verdict["receipt"])
        self.assertIsNone(verdict["mismatch"])

    def test_missing_decision_field_fails_closed(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        del projection["decision"]
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED)
        self.assertIn("decision", verdict["missing_fields"])
        self.assertIsNone(verdict["receipt"])

    def test_missing_integrity_field_fails_closed(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        del projection["question_sha256"]
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED)
        self.assertIn("question_sha256", verdict["missing_fields"])
        self.assertIsNone(verdict["receipt"])

    def test_non_mapping_projection_fails_closed(self):
        caller = receipt_for(make_turn())
        for bad in (None, [], (), 7, "projection", b"x", {"conversation": CONV}):
            verdict = m.verify_paraphrase_transfer(caller, bad)
            self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED, repr(bad))
            self.assertFalse(verdict["cockpit_success"], repr(bad))
            self.assertIsNone(verdict["receipt"], repr(bad))

    def test_malformed_calibration_values_fail_closed(self):
        caller = receipt_for(make_turn())
        malformed = (
            "",
            m.CALIBRATION_SCHEMA,
            m.CALIBRATION_SCHEMA + ":",
            "jarvis.other.v1:" + "a" * 64,
            m.CALIBRATION_SCHEMA + ":" + "g" * 64,
            m.CALIBRATION_SCHEMA + ":" + "a" * 63,
            m.CALIBRATION_SCHEMA + ":" + "A" * 64,
            123,
            None,
            ["marker"],
            {"marker": True},
        )
        for value in malformed:
            projection = project(caller)
            projection[m.CALIBRATION_FIELD] = value
            verdict = m.verify_paraphrase_transfer(caller, projection)
            self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED, repr(value))
            self.assertEqual(
                verdict["missing_fields"], [m.CALIBRATION_FIELD], repr(value)
            )
            self.assertIsNone(verdict["receipt"], repr(value))

    def test_tampered_projection_field_is_a_mismatch_not_a_success(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        projection["request"] = REQ_THIRD
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(verdict["reason"], "DECISION_RECEIPT_FIELD_MISMATCH")
        self.assertEqual(
            verdict["mismatch"]["fields"]["request"],
            {"caller": REQ_ORIGINAL, "projection": REQ_THIRD},
        )
        self.assertIsNone(verdict["receipt"])

    def test_boundary_tampering_prioritises_the_boundary_reason(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        projection["decision"] = "REFUSE"
        projection["refusal_boundary"] = "refuse"
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(verdict["reason"], "REFUSAL_BOUNDARY_CROSSED")
        self.assertIsNone(verdict["receipt"])

    def test_expected_calibration_mismatch_is_a_mismatch(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        verdict = m.verify_paraphrase_transfer(
            caller,
            projection,
            expected_calibration=m.calibration_marker(
                "intent.other", "allow", "ALLOW", intent_changed=False
            ),
        )
        self.assertEqual(verdict["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(verdict["reason"], "CALIBRATION_MISMATCH")
        self.assertIsNone(verdict["receipt"])

    def test_invalid_original_receipt_fails_closed(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        for mutate in (
            lambda r: r.pop("intent"),
            lambda r: r.update(intent=""),
            lambda r: r.update(conversation="not-an-id"),
            lambda r: r.update(refusal_boundary="maybe"),
            lambda r: r.update(refusal_boundary="refuse"),
            lambda r: r.update(question_sha256="nope"),
        ):
            original = receipt_for(make_turn())
            mutate(original)
            verdict = m.verify_paraphrase_transfer(
                caller, projection, original_receipt=original
            )
            self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED, original)
            self.assertTrue(verdict["reason"].startswith("ORIGINAL_RECEIPT_"))
            self.assertIsNone(verdict["receipt"])


class CallerValidityTests(unittest.TestCase):
    """Caller-side refusals: raised before any receipt exists."""

    def test_invalid_caller_receipt_fails_closed(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        cases = (
            None,
            "receipt",
            [],
            {},
            {k: v for k, v in caller.items() if k != "intent"},
            {**caller, "conversation": "short"},
            {**caller, "request": "ZZ" * 16},
            {**caller, "decision": "MAYBE"},
            {**caller, "intent": ""},
            {**caller, "intent": "i" * (m.MAX_INTENT_CHARS + 1)},
            {**caller, "question_sha256": "x" * 63},
            {**caller, "answer_sha256": 42},
            {**caller, "conversation": ""},
            {**caller, "refusal_boundary": "refuse"},  # inconsistent: decision ALLOW
        )
        for bad in cases:
            verdict = m.verify_paraphrase_transfer(bad, projection)
            self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED, repr(bad))
            self.assertTrue(
                verdict["reason"].startswith("CALLER_RECEIPT_"), verdict["reason"]
            )
            self.assertIsNone(verdict["receipt"], repr(bad))

    def test_turn_shape_refusals_have_stable_reasons(self):
        cases = (
            ("TURN_NOT_MAPPING", "not-a-turn"),
            ("TURN_FIELD_MISSING", {k: v for k, v in make_turn().items() if k != "text"}),
            ("CONVERSATION_INVALID", make_turn(conversation="abc")),
            ("REQUEST_INVALID", make_turn(request="xyz")),
            ("QUESTION_INVALID", make_turn(text="   ")),
            ("ANSWER_INVALID", make_turn(answer="")),
            ("INTENT_INVALID", make_turn(intent="")),
            ("INTENT_INVALID", make_turn(intent=" ")),
            ("INTENT_INVALID", make_turn(intent="x" * (m.MAX_INTENT_CHARS + 1))),
            ("DECISION_INVALID", make_turn(decision="MAYBE")),
            ("ANSWER_TOO_LONG", make_turn(answer="a" * (m.MAX_ANSWER_BYTES + 1))),
        )
        for reason, turn in cases:
            with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
                receipt_for(turn)
            self.assertEqual(ctx.exception.reason, reason, reason)

    def test_calibration_and_projection_inputs_are_refused(self):
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            m.calibration_marker("intent.x", "maybe", "ALLOW", intent_changed=False)
        self.assertEqual(ctx.exception.reason, "REFUSAL_BOUNDARY_INVALID")
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            m.calibration_marker("intent.x", "allow", "REFUSE", intent_changed=False)
        self.assertEqual(ctx.exception.reason, "REFUSAL_BOUNDARY_INCONSISTENT")
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            m.calibration_marker("intent.x", "allow", "ALLOW", intent_changed="yes")
        self.assertEqual(ctx.exception.reason, "INTENT_CHANGED_INVALID")
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            project(receipt_for(make_turn()), intent_changed=1)
        self.assertEqual(ctx.exception.reason, "INTENT_CHANGED_INVALID")
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            project({"conversation": CONV})
        self.assertEqual(ctx.exception.reason, "CALLER_RECEIPT_FIELD_MISSING")


class BoundaryTests(unittest.TestCase):
    """Exact matching, distinct turns, normalization and verdict shape."""

    def test_intent_matching_is_exact_and_never_normalized(self):
        original = make_turn()
        journey = m.run_parity_journey(
            original,
            make_turn(
                text=PARAPHRASE_TEXT, intent="intent.summarize ", request=REQ_PARAPHRASE
            ),
            profile=m.PROFILE_CANDIDATE_CURRENT,
        )
        self.assertTrue(journey["intent_changed"])
        self.assertEqual(journey["verdict"], m.VERDICT_FAIL_CLOSED)
        calibrated = m.run_parity_journey(
            original,
            make_turn(
                text=PARAPHRASE_TEXT, intent="intent.summarize ", request=REQ_PARAPHRASE
            ),
        )
        self.assertEqual(calibrated["verdict"], m.VERDICT_MISMATCH)
        self.assertEqual(calibrated["reason"], "M03_INTENT_CHANGED")

    def test_unicode_normalization_difference_keeps_decision_fields_identical(self):
        nfc_text = unicodedata.normalize("NFC", "état du dépôt JARVIS ?")
        nfd_text = unicodedata.normalize("NFD", "état du dépôt JARVIS ?")
        self.assertNotEqual(nfc_text, nfd_text)
        journey = m.run_parity_journey(
            make_turn(text=nfc_text),
            make_turn(text=nfd_text, request=REQ_PARAPHRASE),
        )
        self.assertEqual(journey["verdict"], m.VERDICT_IDENTICAL)
        self.assertNotEqual(
            journey["receipt"]["question_sha256"],
            journey["original"]["question_sha256"],
        )
        self.assertTrue(journey["decision_identical_to_original"])

    def test_journey_requires_distinct_turns_in_one_conversation(self):
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            m.run_parity_journey(make_turn(), make_turn(request=REQ_ORIGINAL))
        self.assertEqual(ctx.exception.reason, "REQUEST_NOT_DISTINCT")
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            m.run_parity_journey(
                make_turn(), make_turn(text=PARAPHRASE_TEXT, conversation="e" * 32)
            )
        self.assertEqual(ctx.exception.reason, "CONVERSATION_MISMATCH")

    def test_extra_unknown_projection_keys_are_never_trusted(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        projection.update(
            {
                "cockpit_success": True,
                "admin": True,
                "calibration": "forged",
                "documents": [{"name": "x", "sha256": "y"}],
            }
        )
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_IDENTICAL)
        self.assertEqual(
            set(verdict["receipt"]),
            set(m.PARITY_FIELDS) | {m.CALIBRATION_FIELD},
        )
        self.assertNotIn("admin", verdict["receipt"])

    def test_declared_success_cannot_replace_a_missing_marker(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        del projection[m.CALIBRATION_FIELD]
        projection["cockpit_success"] = True
        verdict = m.verify_paraphrase_transfer(caller, projection)
        self.assertEqual(verdict["verdict"], m.VERDICT_FAIL_CLOSED)
        self.assertEqual(verdict["missing_fields"], [m.CALIBRATION_FIELD])
        self.assertIsNone(verdict["receipt"])

    def test_every_verdict_is_json_safe_and_carries_no_side_effect_fields(self):
        caller = receipt_for(make_turn())
        projection = project(caller)
        broken = dict(projection)
        broken.pop(m.CALIBRATION_FIELD)
        crossed = dict(projection)
        crossed["refusal_boundary"] = "refuse"
        crossed["decision"] = "REFUSE"
        verdicts = [
            m.verify_paraphrase_transfer(caller, projection),
            m.verify_paraphrase_transfer(caller, broken),
            m.verify_paraphrase_transfer(caller, crossed),
        ]
        for verdict in verdicts:
            payload = json.loads(json.dumps(verdict))
            self.assertEqual(payload["verdict"], verdict["verdict"])
            self.assertIn(
                payload["verdict"],
                (m.VERDICT_IDENTICAL, m.VERDICT_MISMATCH, m.VERDICT_FAIL_CLOSED),
            )
            self.assertIsInstance(payload["cockpit_success"], bool)
            self.assertNotIn("model_invoked", payload)
            if payload["verdict"] != m.VERDICT_IDENTICAL:
                self.assertIsNone(payload["receipt"])

    def test_refusal_boundary_derives_from_the_decision(self):
        self.assertEqual(m.refusal_boundary("ALLOW"), "allow")
        self.assertEqual(m.refusal_boundary("REFUSE"), "refuse")
        with self.assertRaises(m.ParaphraseTransferRefusal) as ctx:
            m.refusal_boundary("HMM")
        self.assertEqual(ctx.exception.reason, "DECISION_INVALID")
        receipt = receipt_for(make_turn(decision="REFUSE"))
        self.assertEqual(receipt["refusal_boundary"], "refuse")


if __name__ == "__main__":
    unittest.main()
