"""V27-M05-WORKSHOP-AUTO-REQUEST-BINDING candidate tests - isolated consent
presentation verifier for the workshop automatic-activation checkbox, pinned to
the exact trial request (contracts of deploy/conversation/workshop.py and
app.js inspected read-only).

Nominal, boundary and adversarial cases for
candidate_next/m05/v27_workshop_auto_request_binding.py: a new automatic trial
explicitly opted into, the checkbox reset after the request, a repeated exact
acknowledgment, a manual-only request, stale/conflicting ids, non-bool auto,
foreign epoch/target/learn_from and a default checked value inherited from an
earlier request - with proposed selection always kept apart from observed
publication.

Deterministic, local, standard library only: no network, no database, no model
call, no production surface, nothing skipped. Run from the repository root
with:

    python3 -m unittest discover -s candidate_next/m05 -p test_v27_workshop_auto_request_binding.py
"""
from __future__ import annotations

import ast
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import v27_workshop_auto_request_binding as wab  # noqa: E402

EPOCH = 1
ID_FRESH = "a" * 32
ID_SEEN = "b" * 32
ID_OTHER = "c" * 32
LEARN = "d" * 32
TARGET = "bilan"


def payload_of(**over):
    fields = dict(id=ID_FRESH, target=TARGET, auto=True)
    fields.update(over)
    return fields


def select(**over):
    """Issue one fresh user selection and return (consent, ledger)."""
    ledger = over.pop("ledger", None) or wab.ConsentLedger()
    defaults = dict(epoch=EPOCH, id=ID_FRESH, target=TARGET, auto=True)
    defaults.update(over)
    return ledger.select(**defaults), ledger


def row_of(**over):
    fields = dict(
        id=ID_FRESH, epoch=EPOCH, target=TARGET, auto=1, status="queued"
    )
    fields.update(over)
    return fields


class PayloadInspection(unittest.TestCase):
    """Exact payload (id, target, auto, optional learn_from)."""

    def test_exact_payload_is_parsed_with_optional_learn_from(self):
        payload = wab.parse_payload(
            {"id": ID_FRESH, "target": "suite", "auto": True, "learn_from": LEARN}
        )
        self.assertEqual(
            payload, wab.RequestPayload(ID_FRESH, "suite", True, LEARN)
        )
        self.assertIsNone(wab.parse_payload(payload_of()).learn_from)

    def test_missing_and_unknown_keys_refused(self):
        with self.assertRaisesRegex(wab.Refusal, "INPUT_INVALID") as ctx:
            wab.parse_payload({"id": ID_FRESH, "target": TARGET})
        self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.parse_payload(
                {"id": ID_FRESH, "target": TARGET, "auto": True, "action": "start"}
            )
        self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.parse_payload([("id", ID_FRESH)])
        self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)

    def test_non_bool_auto_is_its_own_refusal(self):
        for bad in (1, 0, "true", "False", None, 1.0, [], {}, b"\x01"):
            with self.subTest(auto=bad):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.parse_payload(payload_of(auto=bad))
                self.assertEqual(ctx.exception.reason, wab.AUTO_NOT_BOOLEAN)
        for good in (True, False):
            self.assertEqual(wab.parse_payload(payload_of(auto=good)).auto, good)

    def test_bad_id_target_and_learn_from_refused(self):
        for bad in ("a" * 31, "A" * 32, "a" * 32 + "0", 7, None):
            with self.subTest(id=bad):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.parse_payload(payload_of(id=bad))
                self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)
        for bad in ("", "BILAN", "bilan ", "inconnu"):
            with self.subTest(target=bad):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.parse_payload(payload_of(target=bad))
                self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)
        for bad in ("e" * 31, 5, "E" * 32):
            with self.subTest(learn_from=bad):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.parse_payload(payload_of(learn_from=bad))
                self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)
        self.assertEqual(wab.TARGETS, ("bilan", "suite", "preuves"))
        self.assertEqual(
            wab.IDEMPOTENCY_FIELDS, ("epoch", "target", "auto", "learn_from")
        )


class NewAutomaticTrial(unittest.TestCase):
    """A new automatic trial explicitly opted into, fresh selection."""

    def test_fresh_selection_binds_the_exact_request(self):
        consent, ledger = select()
        self.assertTrue(ledger.checked)
        verdict = wab.verify(
            payload_of(), epoch=EPOCH, consent=consent, ledger=ledger
        )
        self.assertEqual(verdict.schema, wab.SCHEMA)
        self.assertEqual(verdict.disposition, wab.VERIFIED_NEW_TRIAL)
        self.assertTrue(verdict.proposed_auto)
        self.assertEqual(verdict.consent_nonce, consent.nonce)
        self.assertEqual(
            (verdict.epoch, verdict.id, verdict.target, verdict.learn_from),
            (EPOCH, ID_FRESH, TARGET, None),
        )
        self.assertEqual(
            wab.idempotency_tuple(wab.parse_payload(payload_of()), EPOCH),
            (EPOCH, TARGET, True, None),
        )

    def test_new_trial_carries_no_observed_status_and_no_publication(self):
        consent, ledger = select()
        verdict = wab.verify(
            payload_of(), epoch=EPOCH, consent=consent, ledger=ledger
        )
        self.assertIsNone(verdict.observed_status)
        self.assertEqual(verdict.activation, wab.ACTIVATION_NOT_OBSERVED)
        self.assertFalse(verdict.published)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.claim_publication(verdict)
        self.assertEqual(ctx.exception.reason, wab.PUBLICATION_NOT_OBSERVED)
        self.assertIn("observed status is None", str(ctx.exception))

    def test_learn_from_request_is_bound_exactly(self):
        consent, ledger = select(learn_from=LEARN)
        verdict = wab.verify(
            payload_of(learn_from=LEARN),
            epoch=EPOCH,
            consent=consent,
            ledger=ledger,
        )
        self.assertEqual(verdict.learn_from, LEARN)
        self.assertEqual(verdict.disposition, wab.VERIFIED_NEW_TRIAL)


class CheckboxReset(unittest.TestCase):
    """The checkbox returns to unchecked once the request is issued."""

    def test_selection_is_spent_after_the_request(self):
        consent, ledger = select()
        first = wab.verify(
            payload_of(), epoch=EPOCH, consent=consent, ledger=ledger
        )
        self.assertEqual(first.disposition, wab.VERIFIED_NEW_TRIAL)
        ledger.consume(consent)
        self.assertFalse(ledger.checked)
        # Exact replay while no trial row is observed: ambiguous, fail closed.
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_NOT_FRESH)
        # The same selection cannot admit another request.
        other = payload_of(id=ID_OTHER)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(other, epoch=EPOCH, consent=consent, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_BOUND_ELSEWHERE)
        # A new independent selection is required and is admitted.
        second, ledger = select(id=ID_OTHER, ledger=ledger)
        self.assertNotEqual(second.nonce, consent.nonce)
        self.assertEqual(
            wab.verify(
                other, epoch=EPOCH, consent=second, ledger=ledger
            ).disposition,
            wab.VERIFIED_NEW_TRIAL,
        )

    def test_reset_alone_invalidates_a_pending_new_trial(self):
        consent, ledger = select()
        ledger.reset()
        self.assertFalse(ledger.checked)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_NOT_FRESH)

    def test_manual_request_needs_no_checkbox(self):
        verdict = wab.verify(payload_of(auto=False), epoch=EPOCH)
        self.assertEqual(verdict.disposition, wab.VERIFIED_MANUAL_ONLY)
        self.assertFalse(verdict.proposed_auto)
        self.assertIsNone(verdict.consent_nonce)

    def test_consent_ledger_is_required_for_a_new_automatic_trial(self):
        consent, _ledger = select()
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=consent)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_NOT_FRESH)
        # An exact repeat of an already observed request may still present it.
        verdict = wab.verify(
            payload_of(),
            epoch=EPOCH,
            consent=consent,
            trials=[row_of()],
        )
        self.assertEqual(verdict.disposition, wab.VERIFIED_IDEMPOTENT_ACK)


class RepeatedAcknowledgment(unittest.TestCase):
    """Exact repeat of an admitted request: no-op, status preserved."""

    def test_repeated_exact_acknowledgment_keeps_observed_status(self):
        consent, ledger = select()
        wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        ledger.consume(consent)
        for status in ("queued", "building", "testing", "staging", "ready", "rejected"):
            with self.subTest(status=status):
                verdict = wab.verify(
                    payload_of(),
                    epoch=EPOCH,
                    consent=consent,
                    ledger=ledger,
                    trials=[row_of(status=status, auto=1)],
                )
                self.assertEqual(
                    verdict.disposition, wab.VERIFIED_IDEMPOTENT_ACK
                )
                self.assertEqual(verdict.observed_status, status)
                self.assertEqual(verdict.activation, wab.ACTIVATION_NOT_OBSERVED)
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.claim_publication(verdict)
                self.assertEqual(
                    ctx.exception.reason, wab.PUBLICATION_NOT_OBSERVED
                )

    def test_only_an_explicit_live_status_supports_a_publication_claim(self):
        consent, ledger = select()
        wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        ledger.consume(consent)
        verdict = wab.verify(
            payload_of(),
            epoch=EPOCH,
            consent=consent,
            ledger=ledger,
            trials=[row_of(status="live", auto=1)],
        )
        self.assertEqual(verdict.observed_status, "live")
        self.assertEqual(verdict.activation, wab.ACTIVATION_OBSERVED_LIVE)
        self.assertEqual(wab.claim_publication(verdict), "live")

    def test_acknowledgment_is_pure_and_repeatable(self):
        rows = [row_of(status="ready", auto=0)]
        before = list(rows)
        verdicts = [
            wab.verify(payload_of(auto=False), epoch=EPOCH, trials=rows)
            for _ in range(3)
        ]
        self.assertEqual(len(set(verdicts)), 1)
        self.assertEqual(verdicts[0], verdicts[2])
        self.assertEqual(verdicts[0].observed_status, "ready")
        self.assertEqual(rows, before)


class ManualOnly(unittest.TestCase):
    """A manual-only request never needs and never claims activation."""

    def test_manual_request_without_consent(self):
        verdict = wab.verify(payload_of(auto=False), epoch=EPOCH)
        self.assertEqual(verdict.disposition, wab.VERIFIED_MANUAL_ONLY)
        self.assertIsNone(verdict.observed_status)
        self.assertEqual(verdict.activation, wab.ACTIVATION_NOT_OBSERVED)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.claim_publication(verdict)
        self.assertEqual(ctx.exception.reason, wab.PUBLICATION_NOT_OBSERVED)

    def test_manual_request_with_a_bound_manual_selection(self):
        consent, ledger = select(auto=False)
        self.assertFalse(ledger.checked)
        verdict = wab.verify(
            payload_of(auto=False), epoch=EPOCH, consent=consent, ledger=ledger
        )
        self.assertEqual(verdict.disposition, wab.VERIFIED_MANUAL_ONLY)
        self.assertEqual(verdict.consent_nonce, consent.nonce)

    def test_automatic_selection_cannot_back_a_manual_request(self):
        consent, ledger = select(auto=True)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(
                payload_of(auto=False), epoch=EPOCH, consent=consent, ledger=ledger
            )
        self.assertEqual(ctx.exception.reason, wab.CONSENT_BOUND_ELSEWHERE)

    def test_manual_acknowledgment_of_a_stored_manual_trial(self):
        verdict = wab.verify(
            payload_of(auto=False),
            epoch=EPOCH,
            trials=[row_of(auto=0, status="ready")],
        )
        self.assertEqual(verdict.disposition, wab.VERIFIED_IDEMPOTENT_ACK)
        self.assertEqual(verdict.observed_status, "ready")
        self.assertFalse(verdict.proposed_auto)


class ConflictingTrials(unittest.TestCase):
    """Stale or conflicting ids are refused on the server idempotency tuple."""

    def test_each_tuple_field_mismatch_is_refused(self):
        observed = row_of(status="queued")
        mutations = (
            ("epoch", {}, dict(epoch=2), 2),
            ("target", dict(target="suite"), dict(target="suite"), EPOCH),
            ("auto", dict(auto=False), dict(auto=False), EPOCH),
            ("learn_from", dict(learn_from=LEARN), dict(learn_from=LEARN), EPOCH),
        )
        for name, payload_over, consent_over, epoch in mutations:
            with self.subTest(field=name):
                consent, ledger = select(**consent_over)
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.verify(
                        payload_of(**payload_over),
                        epoch=epoch,
                        consent=consent,
                        ledger=ledger,
                        trials=[observed],
                    )
                self.assertEqual(ctx.exception.reason, wab.CONFLICTING_TRIAL)

    def test_stored_auto_as_integer_is_normalized_exactly(self):
        consent, ledger = select()
        for stored in (1, True):
            verdict = wab.verify(
                payload_of(),
                epoch=EPOCH,
                consent=consent,
                ledger=ledger,
                trials=[row_of(auto=stored)],
            )
            self.assertEqual(verdict.disposition, wab.VERIFIED_IDEMPOTENT_ACK)
        for stored in (0, 2, None, "1"):
            with self.subTest(auto=stored):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.verify(payload_of(), epoch=EPOCH, trials=[row_of(auto=stored)])
                expected = (
                    wab.CONFLICTING_TRIAL if stored == 0 else wab.INPUT_INVALID
                )
                self.assertEqual(ctx.exception.reason, expected)

    def test_duplicate_and_malformed_observed_rows_refused(self):
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, trials=[row_of(), row_of()])
        self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)
        for bad in ({}, {"id": ID_FRESH}, row_of(epoch=-1), row_of(status="")):
            with self.subTest(row=bad):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.verify(payload_of(), epoch=EPOCH, trials=[bad])
                self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)

    def test_unrelated_observed_trial_does_not_block_a_fresh_id(self):
        verdict = wab.verify(
            payload_of(id=ID_SEEN, auto=False),
            epoch=EPOCH,
            trials=[row_of(id=ID_OTHER, status="live")],
        )
        self.assertEqual(verdict.disposition, wab.VERIFIED_MANUAL_ONLY)
        self.assertIsNone(verdict.observed_status)


class EpochBinding(unittest.TestCase):
    """Exact tuple binding to a known epoch."""

    def test_unknown_epoch_is_refused(self):
        for bad in (-1, True, "1", 1.0, None):
            with self.subTest(epoch=bad):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.verify(payload_of(auto=False), epoch=bad)
                self.assertEqual(ctx.exception.reason, wab.EPOCH_UNKNOWN)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(auto=False), epoch=7, known_epochs={1, 2})
        self.assertEqual(ctx.exception.reason, wab.EPOCH_UNKNOWN)
        self.assertEqual(
            wab.verify(
                payload_of(auto=False), epoch=2, known_epochs={1, 2}
            ).epoch,
            2,
        )

    def test_consent_bound_to_another_epoch_is_refused(self):
        consent, ledger = select(epoch=2)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.EPOCH_MISMATCH)

    def test_observed_row_from_another_epoch_is_a_conflicting_id(self):
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, trials=[row_of(epoch=2)])
        self.assertEqual(ctx.exception.reason, wab.CONFLICTING_TRIAL)


class ConsentBinding(unittest.TestCase):
    """Fresh, exactly bound, non-inherited automatic consent."""

    def test_missing_consent_for_automatic_request(self):
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_REQUIRED)

    def test_selection_bound_to_another_request_is_refused(self):
        consent, ledger = select(id=ID_SEEN)
        for payload in (
            payload_of(),
            payload_of(target="suite"),
            payload_of(learn_from=LEARN),
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.verify(
                        payload, epoch=EPOCH, consent=consent, ledger=ledger
                    )
                self.assertEqual(ctx.exception.reason, wab.CONSENT_BOUND_ELSEWHERE)

    def test_default_checked_value_inherited_from_an_earlier_request(self):
        # Explicitly not a fresh user selection: the default checked value.
        consent, ledger = select(user_selected=False)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_NOT_FRESH)
        self.assertIn("inherited default", str(ctx.exception))
        # A selection issued for an earlier request cannot be inherited either.
        earlier, ledger = select(id=ID_SEEN)
        ledger.consume(earlier)
        ledger.reset()
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=earlier, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_BOUND_ELSEWHERE)

    def test_selection_not_issued_by_the_ledger_is_refused(self):
        consent, ledger = select()
        forged = replace(consent, nonce="f" * 32)
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=forged, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_NOT_FRESH)

    def test_spent_selection_cannot_admit_a_new_trial(self):
        consent, ledger = select()
        ledger.consume(consent)
        self.assertTrue(ledger.spent(consent))
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(), epoch=EPOCH, consent=consent, ledger=ledger)
        self.assertEqual(ctx.exception.reason, wab.CONSENT_NOT_FRESH)
        self.assertIn("spent", str(ctx.exception))

    def test_malformed_consent_records_refused(self):
        consent, ledger = select()
        for broken in (
            consent.__class__(
                nonce="x", epoch=EPOCH, id=ID_FRESH, target=TARGET, auto=True
            ),
            replace(consent, epoch=-1),
            replace(consent, target="inconnu"),
            replace(consent, auto=1),
            replace(consent, learn_from="d" * 31),
            replace(consent, user_selected="yes"),
            {"nonce": consent.nonce},
        ):
            with self.subTest(consent=broken):
                with self.assertRaises(wab.Refusal) as ctx:
                    wab.verify(
                        payload_of(), epoch=EPOCH, consent=broken, ledger=ledger
                    )
                self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)

    def test_manual_consent_shape_still_validated(self):
        with self.assertRaises(wab.Refusal) as ctx:
            wab.verify(payload_of(auto=False), epoch=EPOCH, consent="auto")
        self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)


class ScopeIsolation(unittest.TestCase):
    """No new endpoint, no actual request, no production surface."""

    SOURCE = Path(__file__).resolve().parent / "v27_workshop_auto_request_binding.py"

    def test_standard_library_only_and_no_side_effect_calls(self):
        tree = ast.parse(self.SOURCE.read_text(encoding="utf-8"))
        allowed = {
            "__future__",
            "collections",
            "dataclasses",
            "re",
            "typing",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertIn(alias.name.split(".")[0], allowed)
            elif isinstance(node, ast.ImportFrom):
                self.assertIn(node.module.split(".")[0], allowed)
            elif isinstance(node, ast.Call):
                name = node.func.id if isinstance(node.func, ast.Name) else ""
                self.assertNotIn(
                    name,
                    {"eval", "exec", "open", "__import__", "compile", "input"},
                )
                attr = (
                    node.func.attr
                    if isinstance(node.func, ast.Attribute)
                    else ""
                )
                self.assertNotIn(
                    attr,
                    {"connect", "send", "urlopen", "run", "Popen", "check_call"},
                )

    def test_no_route_or_endpoint_definition(self):
        source = self.SOURCE.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                lowered = node.name.lower()
                for marker in ("route", "endpoint", "handler", "serve", "listen"):
                    self.assertNotIn(marker, lowered, node.name)
        self.assertNotIn("http://", source)
        self.assertNotIn("https://", source)

    def test_verification_is_pure_over_frozen_records(self):
        consent, ledger = select()
        rows = [row_of()]
        verdict = wab.verify(
            payload_of(), epoch=EPOCH, consent=consent, ledger=ledger, trials=rows
        )
        self.assertEqual(rows, [row_of()])
        self.assertTrue(verdict.schema.startswith("V27-M05-"))
        self.assertIn(verdict.disposition, wab.DISPOSITIONS)
        self.assertIn(verdict.activation, wab.ACTIVATIONS)
        self.assertIsInstance(verdict, wab.Verdict)
        with self.assertRaises((TypeError, AttributeError)):
            verdict.disposition = "live"

    def test_refusals_carry_documented_reasons_only(self):
        self.assertEqual(
            wab.REASONS,
            (
                wab.INPUT_INVALID,
                wab.AUTO_NOT_BOOLEAN,
                wab.EPOCH_UNKNOWN,
                wab.CONFLICTING_TRIAL,
                wab.EPOCH_MISMATCH,
                wab.CONSENT_REQUIRED,
                wab.CONSENT_BOUND_ELSEWHERE,
                wab.CONSENT_NOT_FRESH,
                wab.PUBLICATION_NOT_OBSERVED,
            ),
        )
        with self.assertRaises(ValueError) as ctx:
            wab.Refusal("INVENTED_REASON")
        self.assertNotIsInstance(ctx.exception, wab.Refusal)
        refusal = wab.Refusal(wab.CONSENT_NOT_FRESH, "detail")
        self.assertEqual(refusal.reason, wab.CONSENT_NOT_FRESH)
        self.assertEqual(refusal.detail, "detail")
        self.assertIsInstance(refusal, ValueError)

    def test_claim_publication_requires_a_verdict(self):
        with self.assertRaises(wab.Refusal) as ctx:
            wab.claim_publication({"activation": wab.ACTIVATION_OBSERVED_LIVE})
        self.assertEqual(ctx.exception.reason, wab.INPUT_INVALID)


if __name__ == "__main__":
    unittest.main()
