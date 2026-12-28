"""Tests for the M04 owner-thread binding diagnostic (admission summary).

Positive: the versioned ``Admission.assert_owner_thread`` contract is reused
and reported on fictional fixtures.
Negative: a discordant thread, a missing reference, a permissive contract or a
broken contract are never reported as favourable evidence and never grant an
admission or an authorization.
"""
import json
import pathlib
import subprocess
import sys
import threading
import types
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))

from jarvis.core import Refusal
from jarvis.document_bundle_fixture import Admission

from owner_1227f_bundle_admission_owner_thread_summary import (
    CONTRACT,
    REASONS,
    REASON_CONCORDANT,
    REASON_DISCORDANT,
    REASON_REFERENCE_UNAVAILABLE,
    SCOPE,
    STATUSES,
    SUMMARY_KEYS,
    THREAD_ASSERTION_REFUSED,
    THREAD_CONCORDANT,
    THREAD_DISCORDANT,
    THREAD_UNAVAILABLE,
    demo,
    fictional_admission,
    grants_admission,
    is_concordant,
    owner_thread_summary,
    to_json,
)

MODULE_PATH = pathlib.Path(__file__).resolve().parent / "owner_1227f_bundle_admission_owner_thread_summary.py"
ROOT = pathlib.Path(__file__).resolve().parents[2]


def _run_in_thread(fn):
    """Run fn in a worker thread and return its result or exception."""
    box = {}

    def target():
        try:
            box["result"] = fn()
        except BaseException as exc:  # noqa: BLE001 - surfaced to the test thread
            box["error"] = exc

    thread = threading.Thread(target=target)
    thread.start()
    thread.join(20)
    assert not thread.is_alive(), "worker thread did not finish"
    if "error" in box:
        raise box["error"]
    return box["result"]


class ContractReuseTests(unittest.TestCase):
    """The candidate must report the real versioned predicate, not an imitation."""

    def test_versioned_contract_passes_on_owner_thread(self):
        admission = fictional_admission(threading.get_ident())
        self.assertIsInstance(admission, Admission)
        self.assertIs(admission.assert_owner_thread(), None)  # no Refusal raised

    def test_versioned_contract_refusal_reason_is_reused(self):
        admission = fictional_admission(-1)
        with self.assertRaises(Refusal) as caught:
            admission.assert_owner_thread()
        self.assertEqual(str(caught.exception), REASON_DISCORDANT)
        summary = owner_thread_summary(admission)
        self.assertEqual(summary["reason"], REASON_DISCORDANT)
        self.assertEqual(summary["contract_reason"], str(caught.exception))
        self.assertEqual(summary["contract"], CONTRACT)

    def test_summary_contract_is_locked(self):
        summary = owner_thread_summary(fictional_admission(threading.get_ident()))
        self.assertEqual(set(summary), set(SUMMARY_KEYS))
        self.assertEqual(summary["scope"], SCOPE)
        self.assertIn(summary["status"], STATUSES)
        self.assertIn(summary["reason"], REASONS)
        # No field may ever suggest an admission or an authorization.
        self.assertFalse(summary["admission_granted"])
        self.assertFalse(summary["authorization_granted"])
        self.assertFalse(grants_admission(summary))


class ConcordantThreadTests(unittest.TestCase):
    """Positive case: the calling thread is the owner thread."""

    def test_concordant_summary_reports_reason_and_thread_reference(self):
        current = threading.get_ident()
        summary = owner_thread_summary(fictional_admission(current))
        self.assertEqual(summary["status"], THREAD_CONCORDANT)
        self.assertEqual(summary["reason"], REASON_CONCORDANT)
        self.assertEqual(summary["owner_thread"], current)
        self.assertEqual(summary["current_thread"], current)
        self.assertEqual(summary["thread_reference"], f"owner={current};current={current}")
        self.assertTrue(summary["owner_thread_match"])
        self.assertTrue(summary["contract_agrees"])
        self.assertTrue(is_concordant(summary))
        # Concordance covers thread identity only: never an admission.
        self.assertFalse(grants_admission(summary))

    def test_concordance_is_per_thread_and_not_transferable(self):
        # The admission is built and summarized inside the owner thread...
        def inside_thread():
            admission = fictional_admission(threading.get_ident())
            return admission, owner_thread_summary(admission)

        admission, inside = _run_in_thread(inside_thread)
        self.assertTrue(is_concordant(inside))
        self.assertFalse(grants_admission(inside))

        # ...and the very same admission is discordant from another thread.
        outside = owner_thread_summary(admission)
        self.assertEqual(outside["status"], THREAD_DISCORDANT)
        self.assertEqual(outside["reason"], REASON_DISCORDANT)
        self.assertFalse(is_concordant(outside))
        self.assertTrue(outside["contract_agrees"])
        self.assertFalse(outside["owner_thread_match"])
        self.assertFalse(grants_admission(outside))

    def test_summary_is_deterministic_json(self):
        summary = owner_thread_summary(fictional_admission(threading.get_ident()))
        again = owner_thread_summary(fictional_admission(threading.get_ident()))
        self.assertEqual(to_json(summary), to_json(again))
        self.assertEqual(json.loads(to_json(summary)), summary)

    def test_demo_covers_the_three_distinguised_outcomes(self):
        statuses = [s["status"] for s in demo()]
        self.assertEqual(statuses, [THREAD_CONCORDANT, THREAD_DISCORDANT, THREAD_UNAVAILABLE])
        for summary in demo():
            self.assertFalse(grants_admission(summary))

    def test_candidate_executes_standalone(self):
        proc = subprocess.run(
            [sys.executable, str(MODULE_PATH)],
            capture_output=True, text=True, timeout=60, cwd=str(ROOT),
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
        self.assertEqual(
            [line["status"] for line in lines],
            [THREAD_CONCORDANT, THREAD_DISCORDANT, THREAD_UNAVAILABLE],
        )
        for line in lines:
            self.assertFalse(line["admission_granted"])
            self.assertFalse(line["authorization_granted"])
            self.assertEqual(line["scope"], SCOPE)


class DiscordantThreadTests(unittest.TestCase):
    """Negative case: the calling thread is not the owner thread."""

    def test_discordant_thread_has_machine_reason_and_both_references(self):
        current = threading.get_ident()
        summary = owner_thread_summary(fictional_admission(current + 1 if current > 0 else -1))
        self.assertEqual(summary["status"], THREAD_DISCORDANT)
        self.assertEqual(summary["reason"], REASON_DISCORDANT)
        self.assertEqual(summary["current_thread"], current)
        self.assertIsInstance(summary["owner_thread"], int)
        self.assertNotEqual(summary["owner_thread"], current)
        self.assertIn("owner=", summary["thread_reference"])
        self.assertIn(f"current={current}", summary["thread_reference"])
        self.assertFalse(summary["owner_thread_match"])

    def test_discordance_is_distinct_from_unavailable_and_from_concordant(self):
        discordant = owner_thread_summary(fictional_admission(-1))
        unavailable = owner_thread_summary(fictional_admission(None))
        concordant = owner_thread_summary(fictional_admission(threading.get_ident()))
        self.assertEqual(discordant["status"], THREAD_DISCORDANT)
        self.assertEqual(unavailable["status"], THREAD_UNAVAILABLE)
        self.assertNotEqual(discordant["reason"], unavailable["reason"])
        self.assertNotEqual(discordant["status"], concordant["status"])
        self.assertNotEqual(unavailable["status"], concordant["status"])
        for summary in (discordant, unavailable, concordant):
            self.assertIn(summary["reason"], REASONS)
            self.assertFalse(grants_admission(summary))

    def test_discordant_summary_never_reads_as_favourable_evidence(self):
        for owner in (-1, 0, threading.get_ident() + 1):
            summary = owner_thread_summary(fictional_admission(owner))
            self.assertTrue(is_concordant(summary) is False)
            self.assertFalse(summary["admission_granted"])
            self.assertFalse(summary["authorization_granted"])
            self.assertNotEqual(summary["status"], THREAD_CONCORDANT)
            self.assertNotIn("admitted", summary)
            self.assertNotIn("authorized", summary)

    def test_cross_thread_refusal_is_not_waived_by_repetition(self):
        """Negative evidence stays negative: repeating the diagnostic does not flip it."""
        admission = fictional_admission(-1)
        results = [owner_thread_summary(admission) for _ in range(3)]
        self.assertTrue(all(r["status"] == THREAD_DISCORDANT for r in results))
        self.assertTrue(all(to_json(r) == to_json(results[0]) for r in results))
        self.assertFalse(any(grants_admission(r) for r in results))


class UnavailableReferenceTests(unittest.TestCase):
    """Negative case: the owner-thread reference cannot be evaluated."""

    def test_none_reference_is_unavailable_not_discordant(self):
        summary = owner_thread_summary(fictional_admission(None))
        self.assertEqual(summary["status"], THREAD_UNAVAILABLE)
        self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE)
        self.assertIsNone(summary["owner_thread"])
        self.assertIsNone(summary["owner_thread_match"])
        self.assertIsNone(summary["contract_agrees"])
        self.assertIn("owner=<unavailable>", summary["thread_reference"])
        self.assertIn("current=", summary["thread_reference"])
        self.assertFalse(grants_admission(summary))

    def test_non_integer_references_are_unavailable(self):
        for owner in (True, "123", 1.0, [], {"id": 1}):
            summary = owner_thread_summary(fictional_admission(owner))
            self.assertEqual(summary["status"], THREAD_UNAVAILABLE, owner)
            self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE, owner)
            self.assertIsNone(summary["owner_thread"])
            self.assertFalse(grants_admission(summary))

    def test_missing_admission_is_unavailable(self):
        summary = owner_thread_summary(None)
        self.assertEqual(summary["status"], THREAD_UNAVAILABLE)
        self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE)
        self.assertIn("admission is None", summary["detail"])
        self.assertFalse(grants_admission(summary))

    def test_missing_owner_thread_field_is_unavailable(self):
        foreign = types.SimpleNamespace(assert_owner_thread=lambda: None)
        summary = owner_thread_summary(foreign)
        self.assertEqual(summary["status"], THREAD_UNAVAILABLE)
        self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE)
        self.assertIn("absent", summary["detail"])
        self.assertFalse(grants_admission(summary))

    def test_missing_contract_method_is_unavailable_even_on_matching_reference(self):
        foreign = types.SimpleNamespace(owner_thread=threading.get_ident())
        summary = owner_thread_summary(foreign)
        self.assertEqual(summary["status"], THREAD_UNAVAILABLE)
        self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE)
        self.assertIn("not callable", summary["detail"])
        self.assertTrue(is_concordant(summary) is False)
        self.assertFalse(grants_admission(summary))

    def test_broken_contract_is_unavailable_never_favourable(self):
        class Broken:
            owner_thread = threading.get_ident()

            def assert_owner_thread(self):
                raise ValueError("boom")

        summary = owner_thread_summary(Broken())
        self.assertEqual(summary["status"], THREAD_UNAVAILABLE)
        self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE)
        self.assertIn("ValueError", summary["detail"])
        self.assertTrue(is_concordant(summary) is False)
        self.assertFalse(grants_admission(summary))

    def test_raising_owner_thread_reference_is_unavailable_never_favourable(self):
        class Hostile:
            @property
            def owner_thread(self):
                raise RuntimeError("reference gone")

            def assert_owner_thread(self):
                return None

        summary = owner_thread_summary(Hostile())
        self.assertEqual(summary["status"], THREAD_UNAVAILABLE)
        self.assertEqual(summary["reason"], REASON_REFERENCE_UNAVAILABLE)
        self.assertIn("RuntimeError", summary["detail"])
        self.assertIsNone(summary["owner_thread"])
        self.assertIsNone(summary["owner_thread_match"])
        self.assertIsNone(summary["contract_agrees"])
        self.assertTrue(is_concordant(summary) is False)
        self.assertFalse(grants_admission(summary))


class ContractDisagreementTests(unittest.TestCase):
    """A permissive or refusing contract can never fabricate concordance."""

    def test_permissive_contract_does_not_turn_discordance_into_favourable(self):
        class Permissive:
            owner_thread = -1

            def assert_owner_thread(self):
                return None

        summary = owner_thread_summary(Permissive())
        self.assertEqual(summary["status"], THREAD_DISCORDANT)
        self.assertEqual(summary["reason"], REASON_DISCORDANT)
        self.assertFalse(summary["contract_agrees"])
        self.assertIsNone(summary["contract_reason"])
        self.assertIn("without refusing", summary["detail"])
        self.assertFalse(summary["owner_thread_match"])
        self.assertFalse(grants_admission(summary))
        self.assertTrue(is_concordant(summary) is False)

    def test_refusing_contract_on_matching_thread_is_not_concordant(self):
        current = threading.get_ident()

        class Refusing:
            owner_thread = current

            def assert_owner_thread(self):
                raise Refusal(REASON_DISCORDANT)

        summary = owner_thread_summary(Refusing())
        self.assertEqual(summary["status"], THREAD_ASSERTION_REFUSED)
        self.assertEqual(summary["reason"], REASON_DISCORDANT)
        self.assertTrue(summary["owner_thread_match"])
        self.assertFalse(summary["contract_agrees"])
        self.assertFalse(grants_admission(summary))
        self.assertTrue(is_concordant(summary) is False)

    def test_unexpected_contract_reason_is_recorded_not_adopted_as_concordance(self):
        class ForeignRefusal:
            owner_thread = -1

            def assert_owner_thread(self):
                raise Refusal("SOME_OTHER_REASON")

        summary = owner_thread_summary(ForeignRefusal())
        self.assertEqual(summary["status"], THREAD_DISCORDANT)
        self.assertEqual(summary["contract_reason"], "SOME_OTHER_REASON")
        self.assertEqual(summary["reason"], "SOME_OTHER_REASON")
        # The contract outcome (refusal) agrees with the independent discordance
        # verdict, but its odd reason is only recorded, never read as a match.
        self.assertTrue(summary["contract_agrees"])
        self.assertFalse(summary["owner_thread_match"])
        self.assertTrue(is_concordant(summary) is False)
        self.assertFalse(grants_admission(summary))

    def test_never_favourable_property_over_all_outcomes(self):
        current = threading.get_ident()

        class Permissive:
            owner_thread = -1

            def assert_owner_thread(self):
                return None

        scenarios = [
            fictional_admission(current),
            fictional_admission(-1),
            fictional_admission(None),
            fictional_admission(True),
            None,
            types.SimpleNamespace(owner_thread=current),
            Permissive(),
        ]
        for summary in (owner_thread_summary(case) for case in scenarios):
            self.assertFalse(summary["admission_granted"])
            self.assertFalse(summary["authorization_granted"])
            self.assertEqual(summary["scope"], SCOPE)
            if summary["owner_thread_match"] is not True:
                self.assertNotEqual(summary["status"], THREAD_CONCORDANT)
            if summary["status"] == THREAD_CONCORDANT:
                self.assertTrue(summary["contract_agrees"])
                self.assertTrue(grants_admission(summary) is False)
            self.assertIn(summary["reason"], REASONS)


if __name__ == "__main__":
    unittest.main()
