"""Text-only checks of the stage guard wiring; never execute the shell script."""
from pathlib import Path
import unittest


STAGE = Path(__file__).resolve().parents[1] / "deploy" / "oracle_stage.sh"


def unique_line(lines, expected):
    positions = [i for i, line in enumerate(lines) if line == expected]
    if len(positions) != 1:
        raise AssertionError(f"expected one line {expected!r}, got {len(positions)}")
    return positions[0]


def adjacent(lines, *expected):
    indices = [unique_line(lines, line) for line in expected]
    if indices != list(range(indices[0], indices[0] + len(indices))):
        raise AssertionError("expected adjacent lines in the declared order")
    return indices[0]


class StageCallsiteContractTests(unittest.TestCase):
    def setUp(self):
        self.lines = STAGE.read_text(encoding="utf-8").splitlines()

    def test_log_guard_wiring(self):
        prefix = adjacent(self.lines, "set -Eeuo pipefail", "umask 077",
                          'cd "$(dirname "$0")/.."',
                          "# M01_STAGE_LOG_PARENT_GUARD_BEGIN",
                          "prepare_stage_var_dir() {")
        guard_end = adjacent(self.lines, "# M01_STAGE_LOG_PARENT_GUARD_END",
                             "prepare_stage_var_dir || exit 2",
                             "exec > >(tee var/oracle-stage.log) 2>&1")
        self.assertLess(prefix, guard_end)

    def test_quant_guard_wiring(self):
        begin = unique_line(self.lines, "# M01_QUANT_NO_REACTIVATION_BEGIN")
        define = unique_line(self.lines, "assert_quant_units_inactive() {")
        gate = adjacent(self.lines, "# M01_QUANT_NO_REACTIVATION_END",
                        "assert_quant_units_inactive",
                        'echo "QUANT_WORKERS_QUIESCENT"')
        self.assertLess(begin, define)
        self.assertLess(define, gate)
        # The bare top-level call relies on errexit. Pin its current declaration.
        self.assertLess(unique_line(self.lines, "set -Eeuo pipefail"), begin)
        for prefix in ("python3 -m unittest discover ",
                       "python3 tools/check_governance.py",
                       'DEMO="$(python3 tools/create_demo_workspace.py)"',
                       'python3 -m jarvis.pilot --workspace "$DEMO" '):
            positions = [i for i, line in enumerate(self.lines) if line.startswith(prefix)]
            with self.subTest(prefix=prefix):
                self.assertTrue(positions)
                self.assertTrue(all(i > gate + 2 for i in positions))

    def test_text_helper_rejects_missing_duplicate_or_reordered_labels(self):
        self.assertEqual(adjacent(["alpha", "beta"], "alpha", "beta"), 0)
        for lines in (["alpha"], ["alpha", "alpha", "beta"],
                      ["beta", "alpha"], ["alpha", "middle", "beta"]):
            with self.subTest(lines=lines):
                with self.assertRaises(AssertionError):
                    adjacent(lines, "alpha", "beta")


if __name__ == "__main__":
    unittest.main()
