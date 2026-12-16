import unittest

from ti08_deadline_contract import (
    FAIL_DEADLINE,
    PASS_DEADLINE,
    SOFT_MISS_PRE_REGISTERED_PENALTY,
    UNKNOWN,
    UNKNOWN_SOFT_POLICY,
    classify_deadline,
)


class TI08DeadlineContractTests(unittest.TestCase):
    def test_hard_deadline_verified_before_limit_passes(self):
        self.assertEqual(
            classify_deadline(
                "HARD", 100, 99, clock_trusted=True, finish_verified=True
            ),
            PASS_DEADLINE,
        )

    def test_hard_deadline_verified_after_limit_fails(self):
        self.assertEqual(
            classify_deadline(
                "HARD", 100, 101, clock_trusted=True, finish_verified=True
            ),
            FAIL_DEADLINE,
        )

    def test_low_human_effort_does_not_mask_hard_miss(self):
        human_minutes = 1
        result = classify_deadline(
            "HARD", 100, 101, clock_trusted=True, finish_verified=True
        )
        self.assertEqual(human_minutes, 1)
        self.assertEqual(result, FAIL_DEADLINE)

    def test_declared_but_unverified_finish_is_unknown(self):
        self.assertEqual(
            classify_deadline(
                "HARD", 100, 99, clock_trusted=True, finish_verified=False
            ),
            UNKNOWN,
        )

    def test_untrusted_clock_or_time_provenance_is_unknown(self):
        self.assertEqual(
            classify_deadline(
                "HARD", 100, 101, clock_trusted=False, finish_verified=True
            ),
            UNKNOWN,
        )

    def test_soft_miss_without_preregistered_penalty_is_unknown_policy(self):
        self.assertEqual(
            classify_deadline(
                "SOFT", 100, 101, clock_trusted=True, finish_verified=True
            ),
            UNKNOWN_SOFT_POLICY,
        )

    def test_soft_miss_with_preregistered_penalty_is_reported_separately(self):
        self.assertEqual(
            classify_deadline(
                "SOFT",
                100,
                101,
                clock_trusted=True,
                finish_verified=True,
                soft_penalty_preregistered=True,
            ),
            SOFT_MISS_PRE_REGISTERED_PENALTY,
        )

    def test_invalid_finish_timestamp_is_unknown(self):
        self.assertEqual(
            classify_deadline(
                "HARD",
                100,
                "not-a-timestamp",
                clock_trusted=True,
                finish_verified=True,
            ),
            UNKNOWN,
        )


if __name__ == "__main__":
    unittest.main()
