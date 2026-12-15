"""Run selected DEV cases, never remote services. Launch with python3 -I -B."""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(x) for x in (HERE, HERE / "tests", HERE.parent / "phase2", HERE.parent)]
if __name__ == "__main__":
    if not __debug__ or not sys.flags.isolated or not sys.dont_write_bytecode:
        raise SystemExit("use python3 -I -B check.py")
    if len(sys.argv) > 1:
        unittest.main(module=None, verbosity=2)
    else:
        suite = unittest.defaultTestLoader.discover(str(HERE / "tests"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(not result.wasSuccessful() or not result.testsRun)
