"""Offline developer tests. Does not launch missions."""

import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[2])]

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.discover(str(HERE / "tests"))
    sys.exit(not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful())
