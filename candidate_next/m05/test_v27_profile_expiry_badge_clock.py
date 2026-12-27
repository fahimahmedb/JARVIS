import unittest

from v27_profile_expiry_badge_clock import profile_expiry_badge


class ProfileExpiryBadgeClockTests(unittest.TestCase):
    def assertBadge(self, result, status, expires, remaining):
        self.assertEqual(
            result,
            {
                "status": status,
                "expires_epoch": expires,
                "remaining_s": remaining,
                "opening_extends": False,
            },
        )

    def test_active_ten_seconds(self):
        self.assertBadge(profile_expiry_badge(1000, 990), "ACTIVE", 1000, 10)

    def test_exact_deadline_and_past_are_expired(self):
        self.assertBadge(profile_expiry_badge(1000, 1000), "EXPIRED", 1000, 0)
        self.assertBadge(profile_expiry_badge(1000, 1001), "EXPIRED", 1000, 0)

    def test_zero_time_and_upper_bounds(self):
        self.assertBadge(profile_expiry_badge(0, 0), "EXPIRED", 0, 0)
        self.assertBadge(profile_expiry_badge(1, 0), "ACTIVE", 1, 1)
        self.assertBadge(
            profile_expiry_badge(4102444800, 0),
            "ACTIVE",
            4102444800,
            4102444800,
        )
        self.assertBadge(
            profile_expiry_badge(4102444800, 4102444800),
            "EXPIRED",
            4102444800,
            0,
        )

    def test_repeated_observation_then_expiry_without_extension(self):
        expires = 500
        first = profile_expiry_badge(expires, expires - 10)
        second = profile_expiry_badge(expires, expires - 10)
        self.assertBadge(first, "ACTIVE", expires, 10)
        self.assertEqual(first, second)
        self.assertBadge(profile_expiry_badge(expires, expires), "EXPIRED", expires, 0)
        self.assertFalse(first["opening_extends"])

    def test_invalid_values_are_unknown_without_positive_validity(self):
        bad_values = [
            None,
            "100",
            100.0,
            1.5,
            True,
            False,
            -1,
            4102444801,
            [],
            {},
            object(),
        ]
        for bad in bad_values:
            with self.subTest(expires=bad):
                self.assertBadge(profile_expiry_badge(bad, 100), "UNKNOWN", None, None)
            with self.subTest(now=bad):
                self.assertBadge(profile_expiry_badge(100, bad), "UNKNOWN", 100, None)

    def test_missing_values_are_unknown(self):
        self.assertBadge(profile_expiry_badge(), "UNKNOWN", None, None)
        self.assertBadge(
            profile_expiry_badge(expires_epoch=100), "UNKNOWN", 100, None
        )
        self.assertBadge(
            profile_expiry_badge(observed_now_epoch=100), "UNKNOWN", None, None
        )

    def test_result_has_only_scoped_fields(self):
        result = profile_expiry_badge(100, 90)
        self.assertEqual(
            set(result),
            {"status", "expires_epoch", "remaining_s", "opening_extends"},
        )


if __name__ == "__main__":
    unittest.main()
