"""R08 synthetic design counterexample: labels are not proof of independence."""
from fractions import Fraction
from math import comb
import unittest

N = 59
ERROR_RATE = Fraction(1, 20)

def binomial_lower_tail(n, errors, q):
    return sum(
        Fraction(comb(n, k)) * q**k * (1 - q)**(n - k)
        for k in range(errors + 1)
    )

class IndependenceUnitCounterexample(unittest.TestCase):
    def test_unique_labels_can_share_one_true_cluster(self):
        origins = [f"origin-{i:02d}" for i in range(N)]
        families = [f"family-{i:02d}" for i in range(N)]
        true_clusters = ["shared-upstream-cluster"] * N
        self.assertEqual(len(set(origins)), N)
        self.assertEqual(len(set(families)), N)
        self.assertEqual(len(set(true_clusters)), 1)

    def test_same_family_distinct_origins_separates_two_axes(self):
        origins = ["origin-A", "origin-B"]
        families = ["same-family", "same-family"]
        self.assertEqual(len(set(origins)), 2)   # potentially independent samples
        self.assertEqual(len(set(families)), 1)  # not out-of-family transfer

    def test_distinct_families_shared_cluster_do_not_prove_independence(self):
        origins = ["origin-A", "origin-B"]
        families = ["family-A", "family-B"]
        true_clusters = ["shared-cluster", "shared-cluster"]
        self.assertEqual(len(set(origins)), 2)
        self.assertEqual(len(set(families)), 2)
        self.assertEqual(len(set(true_clusters)), 1)

    def test_same_marginal_rate_has_different_zero_error_probability(self):
        independent = binomial_lower_tail(N, 0, ERROR_RATE)
        perfectly_clustered = 1 - ERROR_RATE
        self.assertEqual(independent, Fraction(19, 20) ** N)
        self.assertEqual(perfectly_clustered, Fraction(19, 20))
        self.assertLess(independent, ERROR_RATE)
        self.assertGreater(perfectly_clustered, ERROR_RATE)
        self.assertAlmostEqual(float(independent), 0.048494525249423236, places=15)

if __name__ == "__main__":
    print("MODEL=59 distinct origin labels + 59 distinct family labels")
    print("TRUE_DEPENDENCE_CLUSTERS=1")
    print(f"ERROR_MARGINAL={ERROR_RATE} ({float(ERROR_RATE):.2%})")
    print(f"P_ZERO_ERRORS_IF_INDEPENDENT={float(binomial_lower_tail(N, 0, ERROR_RATE)):.15f}")
    print(f"P_ZERO_ERRORS_IF_PERFECTLY_CLUSTERED={float(1 - ERROR_RATE):.15f}")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(IndependenceUnitCounterexample)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"ASSERTIONS={result.testsRun} TESTS; FAILURES={len(result.failures)}; ERRORS={len(result.errors)}")
    raise SystemExit(0 if result.wasSuccessful() else 1)
