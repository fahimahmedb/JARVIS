"""R08 synthetic counterexample: participant-average and cluster-average estimands."""
from dataclasses import dataclass
from fractions import Fraction
import unittest
import sys


@dataclass(frozen=True)
class Cluster:
    origin: str
    family: str
    size: int
    errors: int


def validate(clusters):
    if type(clusters) is not tuple or not 1 <= len(clusters) <= 256:
        raise ValueError("invalid cluster collection")
    origins = set()
    for c in clusters:
        if (
            type(c) is not Cluster
            or type(c.origin) is not str or not c.origin.strip()
            or type(c.family) is not str or not c.family.strip()
            or type(c.size) is not int or c.size <= 0
            or type(c.errors) is not int or not 0 <= c.errors <= c.size
        ):
            raise ValueError("invalid cluster row")
        if c.origin in origins:
            raise ValueError("duplicate origin label")
        origins.add(c.origin)


def participant_average(clusters):
    """Each individual/task receives equal weight."""
    validate(clusters)
    return Fraction(sum(c.errors for c in clusters), sum(c.size for c in clusters))


def cluster_average(clusters):
    """Each cluster/origin receives equal weight."""
    validate(clusters)
    return sum((Fraction(c.errors, c.size) for c in clusters), Fraction(0, 1)) / len(clusters)


def informative_size_fixture():
    # The larger cluster has a higher observed error rate.
    return (
        Cluster("origin-small", "family-shared", 1, 0),
        Cluster("origin-large", "family-shared", 9, 9),
    )


class EstimandWeightingCounterexample(unittest.TestCase):
    def test_informative_cluster_size_changes_target_average(self):
        rows = informative_size_fixture()
        self.assertEqual(participant_average(rows), Fraction(9, 10))
        self.assertEqual(cluster_average(rows), Fraction(1, 2))
        self.assertEqual(participant_average(rows) - cluster_average(rows), Fraction(2, 5))

    def test_equal_cluster_sizes_positive_control(self):
        rows = (
            Cluster("origin-A", "family-shared", 2, 0),
            Cluster("origin-B", "family-shared", 2, 2),
        )
        self.assertEqual(participant_average(rows), Fraction(1, 2))
        self.assertEqual(cluster_average(rows), Fraction(1, 2))

    def test_origin_and_transfer_family_are_separate_axes(self):
        rows = informative_size_fixture()
        self.assertEqual(len({c.origin for c in rows}), 2)
        self.assertEqual(len({c.family for c in rows}), 1)

    def test_duplicate_origin_label_is_rejected(self):
        rows = (
            Cluster("origin-A", "family-shared", 1, 0),
            Cluster("origin-A", "family-shared", 9, 9),
        )
        with self.assertRaisesRegex(ValueError, "duplicate origin label"):
            participant_average(rows)


def main():
    rows = informative_size_fixture()
    print(f"PYTHON={sys.version.split()[0]}")
    print("SYNTHETIC_ONLY=True")
    print("INDEPENDENCE_ATTESTED=False; P_VALUE=NOT_COMPUTED")
    print("ORIGINS=2; TRANSFER_FAMILIES=1")
    print("CLUSTER_SIZES=1,9; ERRORS=0,9")
    print(f"PARTICIPANT_AVERAGE={participant_average(rows)}")
    print(f"CLUSTER_AVERAGE={cluster_average(rows)}")
    print(f"ABSOLUTE_DIFFERENCE={participant_average(rows) - cluster_average(rows)}")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(EstimandWeightingCounterexample)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(f"ASSERTIONS={result.testsRun} TESTS; FAILURES={len(result.failures)}; ERRORS={len(result.errors)}")
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
