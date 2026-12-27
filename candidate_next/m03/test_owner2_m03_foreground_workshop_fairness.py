"""Caller-shaped, offline tests for the M03 fairness DEV candidate."""

import unittest

from owner2_m03_foreground_workshop_fairness import (
    DISABLED,
    ELIGIBLE,
    FOREGROUND,
    IDLE,
    REVOKED,
    STOPPED,
    UNCERTAIN,
    WORKSHOP,
    FairnessAdapter,
    choose_next_action,
)


class ModeledProcess:
    """Exact process call shape; outcomes are a frozen input sequence."""

    def __init__(self, outcomes, calls):
        self.outcomes = iter(outcomes)
        self.calls = calls

    def __call__(self, *, check_model=False):
        self.calls.append((FOREGROUND, check_model))
        outcome = next(self.outcomes)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class ModeledWorkshop:
    """Exact workshop.step(owner) call shape, without the real module."""

    def __init__(self, outcomes, calls):
        self.outcomes = iter(outcomes)
        self.calls = calls

    def step(self, owner):
        self.calls.append((WORKSHOP, owner))
        outcome = next(self.outcomes)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def actions(calls):
    return [entry[0] for entry in calls]


class ForegroundWorkshopFairnessTests(unittest.TestCase):
    def setUp(self):
        self.owner = object()

    def adapter(self, foreground, workshop, statuses, burst=3):
        calls = []
        status_calls = []
        remaining = iter(statuses)
        fallback = statuses[-1]

        def status():
            status_calls.append("status")
            return next(remaining, fallback)

        adapter = FairnessAdapter(
            process=ModeledProcess(foreground, calls),
            workshop=ModeledWorkshop(workshop, calls),
            owner=self.owner,
            status=status,
            max_foreground_burst=burst,
        )
        return adapter, calls, status_calls

    def test_frozen_sustained_sequence_quantitatively_bounds_workshop_wait(self):
        # Same fixed sequence for both workers: ten successful foreground turns
        # and a workshop which remains continuously eligible and productive.
        fixed_input = [True] * 10

        legacy_calls = []
        legacy_process = ModeledProcess(fixed_input, legacy_calls)
        legacy_workshop = ModeledWorkshop([], legacy_calls)
        for _ in fixed_input:
            # Actual worker expression: True short-circuits workshop.step.
            legacy_process(check_model=True) or legacy_workshop.step(self.owner)

        candidate, calls, status_calls = self.adapter(
            foreground=[True] * 8,
            workshop=[True, True],
            statuses=[ELIGIBLE],
            burst=3,
        )
        results = [candidate.run_one() for _ in fixed_input]

        self.assertEqual(actions(legacy_calls), [FOREGROUND] * 10)
        self.assertEqual(
            actions(calls),
            [
                FOREGROUND,
                FOREGROUND,
                FOREGROUND,
                WORKSHOP,
                FOREGROUND,
                FOREGROUND,
                FOREGROUND,
                WORKSHOP,
                FOREGROUND,
                FOREGROUND,
            ],
        )
        # Waiting steps before first workshop: legacy remains pending after
        # ten, while the adapter waits exactly the configured three.
        legacy_wait = 10
        candidate_wait = actions(calls).index(WORKSHOP)
        self.assertEqual((legacy_wait, candidate_wait), (10, 3))
        self.assertEqual(actions(calls).count(WORKSHOP), 2)
        self.assertEqual(actions(calls).count(FOREGROUND), 8)
        self.assertTrue(all(result.progressed for result in results))
        self.assertEqual(len(calls), 10)  # never two dispatches in one cycle
        self.assertEqual(len(status_calls), 10)  # one admission read per cycle
        for index, action in enumerate(actions(calls)):
            if action == WORKSHOP:
                self.assertEqual(results[index].reason, "foreground_burst_reached")
                self.assertEqual(actions(calls)[index + 1], FOREGROUND)
        self.assertTrue(all(call[1] is True for call in legacy_calls))
        self.assertTrue(
            all(call[1] is True for call in calls if call[0] == FOREGROUND)
        )
        self.assertTrue(
            all(call[1] is self.owner for call in calls if call[0] == WORKSHOP)
        )

    def test_configured_burst_of_one_alternates_without_starving_foreground(self):
        candidate, calls, _ = self.adapter(
            foreground=[True, True, True],
            workshop=[True, True, True],
            statuses=[ELIGIBLE],
            burst=1,
        )
        results = [candidate.run_one() for _ in range(6)]
        self.assertEqual(
            actions(calls),
            [FOREGROUND, WORKSHOP, FOREGROUND, WORKSHOP, FOREGROUND, WORKSHOP],
        )
        self.assertTrue(all(result.progressed for result in results))

    def test_model_readiness_failure_offers_authorized_workshop_next_cycle(self):
        # False is the actual process result when model readiness prevents all
        # queued interactive candidates from being selected.
        candidate, calls, _ = self.adapter(
            foreground=[False, True],
            workshop=[True],
            statuses=[ELIGIBLE],
            burst=3,
        )
        first = candidate.run_one()
        second = candidate.run_one()
        third = candidate.run_one()

        self.assertEqual(actions(calls), [FOREGROUND, WORKSHOP, FOREGROUND])
        self.assertFalse(first.progressed)
        self.assertEqual(second.action, WORKSHOP)
        self.assertEqual(second.reason, "foreground_not_ready")
        self.assertTrue(second.progressed)
        self.assertEqual(third.action, FOREGROUND)
        self.assertEqual(candidate.foreground_streak, 1)

    def test_noneligible_or_uncertain_state_never_uses_elapsed_burst_as_grant(self):
        states = (DISABLED, REVOKED, UNCERTAIN, None, "future-state", {})
        for state in states:
            with self.subTest(state=repr(state)):
                current = [ELIGIBLE]
                calls = []
                candidate = FairnessAdapter(
                    process=ModeledProcess([True, True, True], calls),
                    workshop=ModeledWorkshop([True], calls),
                    owner=self.owner,
                    status=lambda: current[0],
                    max_foreground_burst=2,
                )
                candidate.run_one()
                candidate.run_one()
                self.assertEqual(candidate.foreground_streak, 2)

                current[0] = state
                refused = candidate.run_one()
                self.assertEqual(refused.action, FOREGROUND)
                self.assertEqual(actions(calls), [FOREGROUND] * 3)
                expected = state if state in (DISABLED, REVOKED, UNCERTAIN) else UNCERTAIN
                self.assertEqual(refused.reason, "workshop_" + expected)

                # Eligibility is re-read, rather than permanently latching a
                # previous denial or treating the burst as authorization.
                current[0] = ELIGIBLE
                admitted = candidate.run_one()
                self.assertEqual(admitted.action, WORKSHOP)
                self.assertEqual(admitted.reason, "foreground_burst_reached")

    def test_global_stop_at_burst_boundary_dispatches_nothing(self):
        current = [ELIGIBLE]
        calls = []
        candidate = FairnessAdapter(
            process=ModeledProcess([True, True], calls),
            workshop=ModeledWorkshop([], calls),
            owner=self.owner,
            status=lambda: current[0],
            max_foreground_burst=2,
        )
        candidate.run_one()
        candidate.run_one()
        current[0] = STOPPED

        stopped = candidate.run_one()
        stopped_again = candidate.run_one()
        self.assertEqual(stopped.action, IDLE)
        self.assertEqual(stopped.reason, "global_stop")
        self.assertIsNone(stopped.progressed)
        self.assertEqual(stopped_again.action, IDLE)
        self.assertEqual(actions(calls), [FOREGROUND, FOREGROUND])

    def test_foreground_exception_has_no_same_cycle_workshop_fallback(self):
        candidate, calls, _ = self.adapter(
            foreground=[RuntimeError("ambiguous foreground effect")],
            workshop=[True],
            statuses=[ELIGIBLE],
        )
        with self.assertRaisesRegex(RuntimeError, "ambiguous foreground"):
            candidate.run_one()
        self.assertEqual(actions(calls), [FOREGROUND])

    def test_workshop_exception_is_not_immediately_duplicated(self):
        candidate, calls, _ = self.adapter(
            foreground=[True, True],
            workshop=[RuntimeError("ambiguous workshop effect")],
            statuses=[ELIGIBLE],
            burst=1,
        )
        candidate.run_one()
        with self.assertRaisesRegex(RuntimeError, "ambiguous workshop"):
            candidate.run_one()
        following = candidate.run_one()
        self.assertEqual(following.action, FOREGROUND)
        self.assertEqual(actions(calls), [FOREGROUND, WORKSHOP, FOREGROUND])

    def test_non_boolean_worker_result_fails_closed_without_second_dispatch(self):
        candidate, calls, _ = self.adapter(
            foreground=[1],
            workshop=[True],
            statuses=[ELIGIBLE],
        )
        with self.assertRaisesRegex(TypeError, "process must return bool"):
            candidate.run_one()
        self.assertEqual(actions(calls), [FOREGROUND])

    def test_invalid_burst_is_refused_before_any_dispatch(self):
        for invalid in (0, -1, True, 1.5, "2", None):
            with self.subTest(invalid=repr(invalid)):
                with self.assertRaises(ValueError):
                    choose_next_action(
                        ELIGIBLE,
                        foreground_streak=0,
                        foreground_idle=False,
                        max_foreground_burst=invalid,
                    )


if __name__ == "__main__":
    unittest.main()
