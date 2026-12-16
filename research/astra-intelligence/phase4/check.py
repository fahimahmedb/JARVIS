"""Run offline regressions. Use python3 -I -B check.py [test_module ...]."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lab

tests = lab.ROOT / "tests"
sys.path.insert(0, str(tests))
if __name__ == "__main__":
    if len(sys.argv) > 1:
        unittest.main(module=None, verbosity=2)
    else:
        suite = unittest.defaultTestLoader.discover(str(tests))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(not result.testsRun or not result.wasSuccessful())
