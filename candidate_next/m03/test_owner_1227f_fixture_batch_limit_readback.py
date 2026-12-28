"""Substantive positive/negative tests for the fixture-batch limit readback.

Stdlib ``unittest`` only: no skip, no network, no provider, no store, no
fixture pass.  The versioned ``jarvis/document_batch_fixture.py`` is reused
as the contract anchor: the real ``FixtureBatch.advance`` is executed
against a stub whose ``_run`` only records the resolved ``limit``, so the
actual ``BATCH_INVALID_BUDGET`` gate, the owner/reconciliation gates and the
returned mapping's keys are checked without admitting, claiming, rendering or
storing a single fixture order — no real execution anywhere.

Verification:
    python3 -m unittest discover -s candidate_next/m03 \
        -p test_owner_1227f_fixture_batch_limit_readback.py
"""

from __future__ import annotations

import re
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import owner_1227f_fixture_batch_limit_readback as cand
from owner_1227f_fixture_batch_limit_readback import (  # noqa: F401
    BOUNDARIES,
    MAX_OBSERVATION_BUDGET,
    OBSERVATION_UNIT,
    RESULT_FIELDS,
    BudgetReadback,
    LimitProgress,
    Progress,
)

from jarvis.core import Refusal
from jarvis.document_batch_fixture import FixtureBatch

ROOT = Path(__file__).resolve().parents[2]
BATCH_PATH = ROOT / "jarvis" / "document_batch_fixture.py"
BATCH_SRC = BATCH_PATH.read_text(encoding="utf-8")
CAND_SRC = Path(cand.__file__).read_text(encoding="utf-8")

INVALID = "BATCH_PROGRESS_INVALID"
CONTRADICTION = "BATCH_PROGRESS_CONTRADICTION"
INVALID_BUDGET = "BATCH_INVALID_BUDGET"


def step(task_id, status, *, project="proj", reason=None,
         observation="DEV_REVIEWED_PREVIEW_RENDERED"):
    """One record shaped like FixtureBatch._consume's step entry."""
    return {
        "project": project,
        "task_id": task_id,
        "priority": 10,
        "previous_turn": 0,
        "status": status,
        "reason": reason,
        "observation": observation,
    }


def result(**overrides):
    """A coherent FixtureBatch._run mapping over five fixture orders.

    Base: one DONE and one BLOCK consumed, three orders left unattempted
    (1 + 1 + 3 == 5), one withheld dependency, ``BATCH_INVALID``-free shape.
    """
    base = {
        "boundary": "DEPENDENCY_NOT_MET",
        "steps": [step("proj/a", "DONE_VERIFIED"), step("proj/b", "BLOCK")],
        "unattempted": 3,
        "withheld_by_dependency": {"proj/c": "PREREQUISITE_UNKNOWN"},
        "skipped_by_condition": [],
        "blocked": ["proj/b"],
        "consumed": 1,
        "authority_granted": False,
        "live_mission_finish": "NOT_EXECUTED",
    }
    base.update(overrides)
    return base


def budget(**overrides):
    base = {
        "unit": OBSERVATION_UNIT,
        "total": 40,
        "reserved": 10,
        "charged": 6,
        "available": 24,  # (40 - 10) - 6
        "withheld": {},
    }
    base.update(overrides)
    return base


class RecordedAdvance:
    """The real FixtureBatch.advance bound to a stub that never consumes.

    ``_run`` only records the limit it was handed, which is exactly what the
    limit-gate compatibility check needs: a refused limit must reach no
    execution path at all.
    """

    def __init__(self, orders=5, *, thread=None, running=False, halted=False):
        self._orders = ["order-%d" % i for i in range(orders)]
        self._thread = threading.get_ident() if thread is None else thread
        self._running = running
        self._halted = halted
        self.resolved = []

    def _run(self, limit):
        self.resolved.append(limit)
        return {"resolved": limit}


class ReadbackTestCase(unittest.TestCase):
    """Shared assertion: a refusal never moves a counter."""

    def assert_refused(self, progress, mapping, reason, *, limit=None):
        snapshot = (progress.calls, progress.observed_total, progress.remaining,
                    progress.observed_ids, progress.blocked_ids)
        with self.assertRaises(Refusal) as ctx:
            progress.observe(mapping, limit=limit)
        self.assertEqual(str(ctx.exception), reason)
        self.assertEqual(
            snapshot,
            (progress.calls, progress.observed_total, progress.remaining,
             progress.observed_ids, progress.blocked_ids),
            "a refused readback must leave every counter untouched",
        )


class LimitGateTests(ReadbackTestCase):
    """advance(limit=...) semantics, mirrored and cross-checked for real."""

    def setUp(self):
        self.progress = LimitProgress(total_orders=5)

    def test_none_limit_resolves_to_the_whole_order_set(self):
        self.assertEqual(self.progress.requested(), 5)
        self.assertEqual(self.progress.requested(None), 5)

    def test_integer_limit_inside_bounds_is_accepted(self):
        self.assertEqual(self.progress.requested(1), 1)
        self.assertEqual(self.progress.requested(5), 5)

    def test_zero_limit_is_refused_before_any_count_is_read(self):
        with self.assertRaises(Refusal) as ctx:
            self.progress.requested(0)
        self.assertEqual(str(ctx.exception), INVALID_BUDGET)
        # A mapping full of steps cannot smuggle a zero budget through.
        self.assert_refused(self.progress, result(), INVALID_BUDGET, limit=0)
        self.assertEqual(
            (self.progress.calls, self.progress.observed_total,
             self.progress.remaining),
            (0, 0, 5),
        )

    def test_non_integer_counter_is_refused_before_any_count_is_read(self):
        for limit in ("2", 2.0, 1.0, True, False, b"2",
                      [1], {"limit": 1}, object()):
            with self.subTest(limit=limit):
                with self.assertRaises(Refusal) as ctx:
                    self.progress.requested(limit)
                self.assertEqual(str(ctx.exception), INVALID_BUDGET)
                self.assert_refused(self.progress, result(), INVALID_BUDGET,
                                    limit=limit)
        self.assertEqual(
            (self.progress.calls, self.progress.observed_total,
             self.progress.remaining),
            (0, 0, 5),
        )

    def test_negative_and_out_of_range_limit_is_refused(self):
        for limit in (-1, -200, 6, 200):
            with self.subTest(limit=limit):
                with self.assertRaises(Refusal) as ctx:
                    self.progress.requested(limit)
                self.assertEqual(str(ctx.exception), INVALID_BUDGET)

    def test_total_orders_follows_the_versioned_batch_bounds(self):
        for total in (0, -1, 201):
            with self.subTest(total=total):
                with self.assertRaises(Refusal) as ctx:
                    LimitProgress(total_orders=total)
                self.assertEqual(str(ctx.exception), "BATCH_ORDERS")
        self.assertEqual(LimitProgress(total_orders=1).total_orders, 1)
        self.assertEqual(LimitProgress(total_orders=200).total_orders, 200)

    def test_real_advance_limit_gate_matches_the_readback(self):
        """Execute the versioned gate itself; the stub _run executes nothing."""
        for limit in (None, 1, 5):
            with self.subTest(limit=limit):
                stub = RecordedAdvance(5)
                outcome = FixtureBatch.advance(stub, limit=limit)
                expected = 5 if limit is None else limit
                self.assertEqual(outcome, {"resolved": expected})
                self.assertEqual(stub.resolved, [expected])
                self.assertEqual(self.progress.requested(limit), expected)
        for limit in (0, -1, 6, "2", 2.0, 1.0, True, False, [], {}):
            with self.subTest(limit=limit):
                stub = RecordedAdvance(5)
                with self.assertRaises(Refusal) as real:
                    FixtureBatch.advance(stub, limit=limit)
                with self.assertRaises(Refusal) as mine:
                    self.progress.requested(limit)
                self.assertEqual(str(real.exception), str(mine.exception))
                # The refused gate reached no _run at all, and the
                # readback counted nothing.
                self.assertEqual(stub.resolved, [])
                self.assertEqual(
                    (self.progress.calls, self.progress.observed_total,
                     self.progress.remaining),
                    (0, 0, 5),
                )

    def test_real_advance_owner_and_reconciliation_gates_execute_nothing(self):
        for kwargs, message in ((dict(running=True), "BATCH_OWNER_ONLY"),
                                (dict(halted=True), "BATCH_RECONCILIATION_REQUIRED"),
                                (dict(thread=threading.get_ident() + 1),
                                 "BATCH_OWNER_ONLY")):
            with self.subTest(kwargs=kwargs):
                stub = RecordedAdvance(5, **kwargs)
                with self.assertRaises(Refusal) as ctx:
                    FixtureBatch.advance(stub, limit=2)
                self.assertEqual(str(ctx.exception), message)
                self.assertEqual(stub.resolved, [])


class PositiveProjectionTests(ReadbackTestCase):
    """Requested, observed and remaining stay three distinct quantities."""

    def test_full_readback_distinguishes_requested_observed_remaining(self):
        progress = LimitProgress(total_orders=5)
        projected = progress.observe(result())
        self.assertIsInstance(projected, Progress)
        self.assertEqual(projected.requested, 5)
        self.assertEqual(projected.observed, 2)
        self.assertEqual(projected.observed_ids, ("proj/a", "proj/b"))
        self.assertEqual(projected.remaining, 3)
        self.assertEqual(projected.boundary, "DEPENDENCY_NOT_MET")
        self.assertEqual(projected.blocked, ("proj/b",))
        self.assertEqual(projected.consumed, 1)
        self.assertEqual(projected.withheld_by_dependency,
                         (("proj/c", "PREREQUISITE_UNKNOWN"),))
        self.assertEqual(projected.skipped_by_condition, ())
        self.assertIs(projected.authority_granted, False)
        self.assertEqual(projected.live_mission_finish, "NOT_EXECUTED")
        self.assertFalse(projected.exhausted)
        self.assertEqual(
            (progress.calls, progress.observed_total, progress.remaining),
            (1, 2, 3),
        )

    def test_explicit_limit_is_the_requested_number(self):
        progress = LimitProgress(total_orders=5)
        projected = progress.observe(
            result(steps=[step("proj/a", "DONE_VERIFIED")], unattempted=4,
                   withheld_by_dependency={}, blocked=[], consumed=1),
            limit=1,
        )
        self.assertEqual(projected.requested, 1)
        self.assertEqual(projected.observed, 1)
        self.assertEqual(projected.remaining, 4)
        self.assertEqual(progress.requested(1), projected.requested)

    def test_limit_gate_precedes_result_reading(self):
        # Observed 2 records, but limit=0 must refuse before counting them.
        progress = LimitProgress(total_orders=5)
        self.assert_refused(progress, result(), INVALID_BUDGET, limit=0)
        self.assertEqual((progress.calls, progress.observed_total), (0, 0))

    def test_two_successive_readbacks_accumulate_without_double_counting(self):
        progress = LimitProgress(total_orders=5)
        first = progress.observe(result())
        self.assertEqual(first.observed, 2)
        # Ledger grows: proj/a and proj/b done/blocked, proj/d now consumed,
        # proj/c and proj/e still withheld (2 + 1 + 2 == 5).
        second = progress.observe(
            result(steps=[step("proj/d", "DONE_VERIFIED")], unattempted=2,
                   withheld_by_dependency={"proj/c": "PREREQUISITE_UNKNOWN",
                                          "proj/e": "PREREQUISITE_MET"},
                   blocked=["proj/b"], consumed=2),
            limit=1,
        )
        self.assertEqual(second.requested, 1)
        self.assertEqual(second.observed, 1)
        self.assertEqual(second.remaining, 2)
        self.assertEqual(
            (progress.calls, progress.observed_total, progress.remaining),
            (2, 3, 2),
        )
        self.assertEqual(progress.observed_ids,
                          frozenset({"proj/a", "proj/b", "proj/d"}))
        self.assertEqual(progress.blocked_ids, frozenset({"proj/b"}))
        # Nothing admissible is left: the rest stays withheld.
        third = progress.observe(
            result(steps=[], unattempted=2,
                   withheld_by_dependency={"proj/c": "PREREQUISITE_UNKNOWN",
                                          "proj/e": "PREREQUISITE_MET"},
                   blocked=["proj/b"], consumed=2),
        )
        self.assertEqual(third.observed, 0)
        self.assertEqual(third.remaining, 2)
        self.assertEqual(progress.observed_total, 3)

    def test_stop_may_win_while_orders_remain(self):
        progress = LimitProgress(total_orders=5)
        projected = progress.observe(
            result(boundary="STOP", steps=[step("proj/a", "DONE_VERIFIED")],
                   unattempted=4, withheld_by_dependency={}, blocked=[],
                   consumed=1),
        )
        self.assertEqual(projected.boundary, "STOP")
        self.assertEqual(projected.remaining, 4)
        self.assertFalse(projected.exhausted)

    def test_exhausted_batch_projects_nothing_remaining(self):
        progress = LimitProgress(total_orders=2)
        projected = progress.observe(
            result(boundary="NO_REMAINING_FIXTURE_ORDER",
                   steps=[step("proj/a", "DONE_VERIFIED"),
                          step("proj/b", "BLOCK")],
                   unattempted=0, withheld_by_dependency={}, blocked=["proj/b"],
                   consumed=1),
        )
        self.assertTrue(projected.exhausted)
        self.assertEqual(projected.remaining, 0)
        self.assertEqual(progress.remaining, 0)

    def test_observation_budget_readback_and_monotone_charge(self):
        progress = LimitProgress(total_orders=5)
        first = progress.observe(
            result(boundary="OBSERVATION_LIMIT", steps=[], unattempted=5,
                   withheld_by_dependency={}, blocked=[], consumed=0,
                   observation_budget=budget(
                       withheld={"proj/c": "OBSERVATION_LIMIT"})),
        )
        self.assertIsInstance(first.observation_budget, BudgetReadback)
        self.assertEqual(first.observation_budget.unit, OBSERVATION_UNIT)
        self.assertEqual(
            (first.observation_budget.total, first.observation_budget.reserved,
             first.observation_budget.charged,
             first.observation_budget.available),
            (40, 10, 6, 24),
        )
        self.assertEqual(first.observation_budget.withheld,
                         (("proj/c", "OBSERVATION_LIMIT"),))
        second = progress.observe(
            result(boundary="OBSERVATION_LIMIT", steps=[], unattempted=5,
                   withheld_by_dependency={}, blocked=[], consumed=0,
                   observation_budget=budget(charged=9, available=21)),
        )
        self.assertEqual(second.observation_budget.charged, 9)
        self.assertEqual(progress.calls, 2)

    def test_refused_readback_is_ignored_then_corrected_readback_counts(self):
        progress = LimitProgress(total_orders=5)
        progress.observe(result())
        # Contradictory state (accounting off by one) is refused...
        self.assert_refused(
            progress,
            result(steps=[step("proj/d", "DONE_VERIFIED")], unattempted=1,
                   blocked=["proj/b"], consumed=3),
            CONTRADICTION,
        )
        # ...and the corrected readback is accepted with exact counts.
        projected = progress.observe(
            result(steps=[step("proj/d", "DONE_VERIFIED")], unattempted=2,
                   withheld_by_dependency={"proj/c": "PREREQUISITE_UNKNOWN",
                                          "proj/e": "PREREQUISITE_MET"},
                   blocked=["proj/b"], consumed=2),
        )
        self.assertEqual(projected.observed, 1)
        self.assertEqual(
            (progress.calls, progress.observed_total, progress.remaining),
            (2, 3, 2),
        )


class ContradictionTests(ReadbackTestCase):
    """Contradictory states are refused and never counted."""

    def progress(self):
        return LimitProgress(total_orders=5)

    def test_more_observed_operations_than_requested(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[step("proj/a", "DONE_VERIFIED"),
                          step("proj/b", "DONE_VERIFIED")],
                   unattempted=3, withheld_by_dependency={}, blocked=[],
                   consumed=2),
            CONTRADICTION, limit=1,
        )

    def test_ledger_accounting_must_sum_to_the_order_set(self):
        progress = self.progress()
        self.assert_refused(
            progress, result(unattempted=2), CONTRADICTION)

    def test_negative_unattempted_is_refused(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[], unattempted=-1, withheld_by_dependency={},
                   blocked=[], consumed=6),
            CONTRADICTION,
        )

    def test_duplicate_operation_inside_one_readback(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[step("proj/a", "DONE_VERIFIED"),
                          step("proj/a", "DONE_VERIFIED")],
                   unattempted=3, withheld_by_dependency={}, blocked=[],
                   consumed=2),
            CONTRADICTION,
        )

    def test_replayed_operation_is_never_counted_twice(self):
        progress = self.progress()
        progress.observe(result())
        self.assert_refused(
            progress,
            result(steps=[step("proj/a", "DONE_VERIFIED")], unattempted=3,
                   withheld_by_dependency={}, blocked=["proj/b"], consumed=2),
            CONTRADICTION,
        )
        self.assertEqual((progress.calls, progress.observed_total), (1, 2))

    def test_blocked_record_requires_its_row_in_the_blocked_list(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[step("proj/b", "BLOCK")], unattempted=4,
                   withheld_by_dependency={}, blocked=[], consumed=1),
            CONTRADICTION,
        )

    def test_done_operation_can_never_be_reported_blocked(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[step("proj/a", "DONE_VERIFIED")], unattempted=3,
                   withheld_by_dependency={}, blocked=["proj/a"],
                   consumed=1),
            CONTRADICTION,
        )

    def test_blocked_list_never_shrinks(self):
        progress = self.progress()
        progress.observe(result())
        self.assert_refused(
            progress,
            result(steps=[step("proj/d", "DONE_VERIFIED")], unattempted=2,
                   withheld_by_dependency={"proj/c": "PREREQUISITE_UNKNOWN"},
                   blocked=[], consumed=2),
            CONTRADICTION,
        )

    def test_done_operation_never_becomes_blocked_later(self):
        progress = self.progress()
        progress.observe(result())
        self.assert_refused(
            progress,
            result(steps=[step("proj/d", "DONE_VERIFIED")], unattempted=2,
                   withheld_by_dependency={"proj/c": "PREREQUISITE_UNKNOWN"},
                   blocked=["proj/a"], consumed=2),
            CONTRADICTION,
        )

    def test_withheld_order_can_never_be_an_observed_operation(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[step("proj/a", "DONE_VERIFIED")], unattempted=4,
                   withheld_by_dependency={"proj/a": "PREREQUISITE_MET"},
                   blocked=[], consumed=1),
            CONTRADICTION,
        )

    def test_withheld_and_skipped_sets_are_disjoint(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[], unattempted=5, blocked=[], consumed=0,
                   withheld_by_dependency={"proj/c": "DISCOVERY_NOT_REQUIRED"},
                   skipped_by_condition=["proj/c"]),
            CONTRADICTION,
        )

    def test_withheld_values_are_never_the_skipped_condition(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[], unattempted=5, blocked=[], consumed=0,
                   withheld_by_dependency={"proj/c": "DISCOVERY_NOT_REQUIRED"},
                   skipped_by_condition=[]),
            CONTRADICTION,
        )

    def test_withheld_and_skipped_must_fit_in_the_remaining_orders(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(steps=[], unattempted=1, blocked=[], consumed=4,
                   withheld_by_dependency={"proj/c": "PREREQUISITE_UNKNOWN",
                                          "proj/d": "PREREQUISITE_UNKNOWN"},
                   skipped_by_condition=["proj/e"]),
            CONTRADICTION,
        )

    def test_withheld_order_previously_observed_is_refused(self):
        progress = self.progress()
        progress.observe(result())
        self.assert_refused(
            progress,
            result(steps=[step("proj/d", "DONE_VERIFIED")], unattempted=2,
                   withheld_by_dependency={"proj/a": "PREREQUISITE_MET"},
                   blocked=["proj/b"], consumed=2),
            CONTRADICTION,
        )

    def test_remaining_orders_never_grow_across_readbacks(self):
        progress = self.progress()
        progress.observe(result())
        self.assert_refused(
            progress,
            result(steps=[], unattempted=4, withheld_by_dependency={},
                   blocked=["proj/b"], consumed=1),
            CONTRADICTION,
        )

    def test_consumed_orders_never_shrink_across_readbacks(self):
        progress = self.progress()
        progress.observe(result())
        self.assert_refused(
            progress,
            result(steps=[], unattempted=5, withheld_by_dependency={},
                   blocked=[], consumed=0),
            CONTRADICTION,
        )

    def test_unobserved_ledger_growth_between_readbacks_is_refused(self):
        progress = self.progress()
        progress.observe(result())
        # A lost return or a foreign writer leaves a ledger that grew
        # without a single observed operation: count it as nothing.
        self.assert_refused(
            progress,
            result(steps=[], unattempted=1, blocked=["proj/b"], consumed=3),
            CONTRADICTION,
        )
        self.assertEqual((progress.calls, progress.observed_total,
                          progress.remaining), (1, 2, 3))

    def test_yield_requires_exactly_the_requested_count(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(boundary="YIELD",
                   steps=[step("proj/a", "DONE_VERIFIED")],
                   unattempted=4, withheld_by_dependency={}, blocked=[],
                   consumed=1),
            CONTRADICTION, limit=2,
        )

    def test_yield_requires_remaining_orders(self):
        progress = LimitProgress(total_orders=2)
        self.assert_refused(
            progress,
            result(boundary="YIELD",
                   steps=[step("proj/a", "DONE_VERIFIED"),
                          step("proj/b", "DONE_VERIFIED")],
                   unattempted=0, withheld_by_dependency={}, blocked=[],
                   consumed=2),
            CONTRADICTION, limit=2,
        )

    def test_no_remaining_boundary_requires_an_empty_remainder(self):
        progress = self.progress()
        self.assert_refused(
            progress,
            result(boundary="NO_REMAINING_FIXTURE_ORDER", steps=[],
                   unattempted=1, withheld_by_dependency={}, blocked=[],
                   consumed=4),
            CONTRADICTION,
        )

    def test_empty_remainder_requires_the_exhausted_boundary(self):
        progress = LimitProgress(total_orders=2)
        self.assert_refused(
            progress,
            result(boundary="DEPENDENCY_NOT_MET",
                   steps=[step("proj/a", "DONE_VERIFIED"),
                          step("proj/b", "BLOCK")],
                   unattempted=0, withheld_by_dependency={},
                   blocked=["proj/b"], consumed=1),
            CONTRADICTION,
        )

    def test_observation_budget_charge_never_refunds(self):
        progress = LimitProgress(total_orders=5)
        progress.observe(
            result(boundary="OBSERVATION_LIMIT", steps=[], unattempted=5,
                   withheld_by_dependency={}, blocked=[], consumed=0,
                   observation_budget=budget()),
        )
        self.assert_refused(
            progress,
            result(boundary="OBSERVATION_LIMIT", steps=[], unattempted=5,
                   withheld_by_dependency={}, blocked=[], consumed=0,
                   observation_budget=budget(charged=3, available=27)),
            CONTRADICTION,
        )
        self.assertEqual(progress.calls, 1)

    def test_observation_budget_arithmetic_must_hold(self):
        progress = LimitProgress(total_orders=5)
        self.assert_refused(
            progress,
            result(boundary="OBSERVATION_LIMIT", steps=[], unattempted=5,
                   withheld_by_dependency={}, blocked=[], consumed=0,
                   observation_budget=budget(available=25)),
            CONTRADICTION,
        )

    def test_observation_budget_reservations_must_fit_the_ceiling(self):
        progress = LimitProgress(total_orders=5)
        self.assert_refused(
            progress,
            result(boundary="OBSERVATION_LIMIT", steps=[], unattempted=5,
                   withheld_by_dependency={}, blocked=[], consumed=0,
                   observation_budget=budget(
                       reserved=MAX_OBSERVATION_BUDGET + 1)),
            CONTRADICTION,
        )

    def test_observation_budget_withheld_order_must_be_remaining(self):
        progress = LimitProgress(total_orders=5)
        self.assert_refused(
            progress,
            result(boundary="OBSERVATION_LIMIT",
                   steps=[step("proj/a", "DONE_VERIFIED")], unattempted=4,
                   withheld_by_dependency={}, blocked=[], consumed=1,
                   observation_budget=budget(
                       withheld={"proj/a": "OBSERVATION_LIMIT"})),
            CONTRADICTION,
        )


class InvalidShapeTests(ReadbackTestCase):
    """Wrong shapes, types and false claims are refused before any count."""

    def progress(self):
        return LimitProgress(total_orders=5)

    def test_result_must_be_the_versioned_mapping(self):
        for mapping in ([], "steps", 7, None):
            with self.subTest(mapping=mapping):
                self.assert_refused(self.progress(), mapping, INVALID)

    def test_missing_field_is_refused(self):
        broken = result()
        del broken["consumed"]
        self.assert_refused(self.progress(), broken, INVALID)

    def test_smuggled_declared_count_field_is_refused(self):
        self.assert_refused(self.progress(), result(observed=5), INVALID)

    def test_unknown_boundary_is_refused(self):
        self.assert_refused(self.progress(), result(boundary="FINISHED"),
                            INVALID)

    def test_boundary_must_be_a_string(self):
        self.assert_refused(self.progress(), result(boundary=7), INVALID)

    def test_steps_must_be_a_sequence(self):
        self.assert_refused(self.progress(), result(steps={}), INVALID)

    def test_step_record_must_be_complete(self):
        self.assert_refused(
            self.progress(), result(steps=[{"task_id": "proj/a"}]), INVALID)

    def test_step_status_must_be_a_final_fixture_state(self):
        self.assert_refused(
            self.progress(),
            result(steps=[step("proj/a", "PENDING")], unattempted=3,
                   withheld_by_dependency={}, blocked=[], consumed=1),
            INVALID,
        )

    def test_count_fields_must_be_integers(self):
        for field, value in (("unattempted", 3.0), ("consumed", True),
                             ("unattempted", "3"), ("consumed", 1.5)):
            with self.subTest(field=field, value=value):
                self.assert_refused(self.progress(),
                                    result(**{field: value}), INVALID)

    def test_withheld_must_be_a_string_to_string_mapping(self):
        self.assert_refused(
            self.progress(), result(withheld_by_dependency=[]), INVALID)
        self.assert_refused(
            self.progress(),
            result(withheld_by_dependency={"proj/c": 3}), INVALID)

    def test_false_authority_and_execution_claims_are_refused(self):
        self.assert_refused(
            self.progress(), result(authority_granted=True), INVALID)
        self.assert_refused(
            self.progress(), result(live_mission_finish="EXECUTED"), INVALID)

    def test_observation_budget_unit_and_shape_are_strict(self):
        self.assert_refused(
            self.progress(),
            result(observation_budget=budget(unit="SOMETHING_ELSE")),
            INVALID,
        )
        broken = budget()
        del broken["available"]
        self.assert_refused(
            self.progress(),
            result(observation_budget=broken), INVALID)


class NoExecutionTests(unittest.TestCase):
    """The candidate is a pure readback: it owns no execution surface."""

    FORBIDDEN = (
        "socket", "subprocess", "urllib", "sqlite3", "tempfile", "shutil",
        "multiprocessing", "threading", "requests", "http", "os.system",
        "popen(", "eval(", "exec(", "__import__", "open(", "write_text",
        "mkdir(", "sleep(", "FixtureBatch(", "Supervisor(", "Store(",
        "cycle(", "_run(", "admit_next",
    )

    def test_candidate_source_has_no_execution_or_io_surface(self):
        for token in self.FORBIDDEN:
            with self.subTest(token=token):
                self.assertNotIn(token, CAND_SRC)

    def test_candidate_only_reuses_declared_contracts(self):
        imports = set(re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][\w.]*)",
                                  CAND_SRC, re.M))
        self.assertEqual(
            imports,
            {"__future__", "dataclasses", "typing",
             "jarvis.core", "jarvis.document_bundle_fixture"},
        )

    def test_refusal_identity_comes_from_the_versioned_core(self):
        self.assertIs(cand.Refusal, Refusal)


class VersionedContractAnchorTests(unittest.TestCase):
    """The readback tracks the real advance contract, not an invented one."""

    def test_advance_limit_gate_is_the_versioned_predicate(self):
        self.assertIn(
            "need(limit is None or (type(limit) is int "
            "and 1 <= limit <= len(self._orders)),",
            BATCH_SRC,
        )
        self.assertIn('"BATCH_INVALID_BUDGET"', BATCH_SRC)
        self.assertIn("len(self._orders) if limit is None else limit",
                      BATCH_SRC)
        self.assertIn("1 <= len(orders) <= 200", BATCH_SRC)
        self.assertEqual(cand.MAX_BATCH_ORDERS, 200)

    def test_advance_result_keys_are_exactly_the_readback_fields(self):
        start = BATCH_SRC.index("return dict(boundary=")
        end = BATCH_SRC.index("**budget_report)", start)
        keys = re.findall(r"([a-z_]+)=", BATCH_SRC[start:end])
        self.assertEqual(keys, list(RESULT_FIELDS))
        for fragment in ('steps=records', "unattempted=len(remaining)",
                         "withheld_by_dependency=", "skipped_by_condition=",
                         "blocked=sorted(", "consumed=sum(1 for",
                         "authority_granted=False",
                         'live_mission_finish="NOT_EXECUTED"'):
            with self.subTest(fragment=fragment):
                self.assertIn(fragment, BATCH_SRC)

    def test_accepted_boundaries_are_exactly_the_versioned_literals(self):
        found = set()
        for match in re.finditer(r"boundary\s*=", BATCH_SRC):
            window = BATCH_SRC[match.start():match.start() + 260]
            found.update(re.findall(r'"([A-Z][A-Z0-9_]+)"', window))
        self.assertEqual(found, set(BOUNDARIES))

    def test_advance_execution_gates_are_read_but_not_reimplemented(self):
        # The real gates belong to the batch; this component only reads
        # mappings and therefore implements no owner/reconciliation gate of
        # its own, nor any scheduler or timer.
        for token in ("_halted", "_running", "_checkpoint", "admit_next",
                      "threading.get_ident"):
            with self.subTest(token=token):
                self.assertNotIn(token, CAND_SRC)


if __name__ == "__main__":
    unittest.main()
