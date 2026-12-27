import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from v27_owner_observation_schedule_shape import MAX_OBSERVATIONS, schedule


class ScheduleShapeTests(unittest.TestCase):
    def test_exact_sequence_and_source_order(self):
        specs = [
            {"path": "a", "queries": ["x", "y"]},
            {"path": "b", "queries": []},
            {"path": "c", "queries": ["z"]},
        ]
        self.assertEqual(schedule(specs, [2, 1, 1]), [
            {"path": "a", "index": 0},
            {"path": "a", "index": 1},
            {"path": "b", "index": 0},
            {"path": "c", "index": 0},
            {"path": "a", "find_many": ["x", "y"]},
            {"path": "c", "find_many": ["z"]},
        ])

    def test_fresh_results_and_query_copies(self):
        queries = ["x"]
        specs = [{"path": "a", "queries": queries}]
        counts = [1]
        first = schedule(specs, counts)
        queries.append("later")
        specs[0]["queries"] = ["changed"]
        second = schedule(specs, counts)
        self.assertEqual(first, [
            {"path": "a", "index": 0},
            {"path": "a", "find_many": ["x"]},
        ])
        self.assertEqual(second, [
            {"path": "a", "index": 0},
            {"path": "a", "find_many": ["changed"]},
        ])
        first[0]["index"] = 99
        self.assertEqual(schedule(specs, counts)[0], {"path": "a", "index": 0})

    def test_empty_and_exact_budget_boundary(self):
        self.assertEqual(schedule([], []), [])
        specs = [
            {"path": "a", "queries": ["q"]},
            {"path": "b", "queries": []},
        ]
        result = schedule(specs, [126, 1])
        self.assertEqual(len(result), MAX_OBSERVATIONS)
        self.assertEqual(result[-1], {"path": "a", "find_many": ["q"]})
        with self.assertRaises(ValueError):
            schedule(specs, [127, 1])

    def test_rejects_length_duplicate_and_count_errors(self):
        good = [{"path": "a", "queries": []}]
        for specs, counts in [
            (good, []),
            ([{"path": "a", "queries": []}, {"path": "a", "queries": []}], [1, 1]),
            (good, [True]),
            (good, [0]),
            (good, [-1]),
            (good, [1.0]),
            (good, ["1"]),
        ]:
            with self.assertRaises(ValueError):
                schedule(specs, counts)

    def test_rejects_query_and_spec_shape_errors(self):
        for specs, counts in [
            ([{"path": "a", "queries": ["q", "q"]}], [1]),
            ([{"path": "a", "queries": [1]}], [1]),
            ([{"path": "a", "queries": "q"}], [1]),
            ([{"path": 1, "queries": []}], [1]),
            ([{"path": "a"}], [1]),
            ([{"path": "a", "queries": [], "extra": 1}], [1]),
            (["not-a-dict"], [1]),
        ]:
            with self.assertRaises(ValueError):
                schedule(specs, counts)
        with self.assertRaises(ValueError):
            schedule("not-a-list", [])
        with self.assertRaises(ValueError):
            schedule([], "not-a-list")


if __name__ == "__main__":
    unittest.main()
