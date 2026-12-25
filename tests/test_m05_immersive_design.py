"""Discover the merged M05 immersive design suite without rewriting its source."""
import importlib.util
from pathlib import Path
import sys
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "docs/m05/20261224/test_immersive_design.py"


def load_tests(loader, standard_tests, pattern):
    spec = importlib.util.spec_from_file_location("m05_immersive_design_source", SOURCE)
    module = importlib.util.module_from_spec(spec)
    sys.modules["m05_immersive_design_source"] = module
    spec.loader.exec_module(module)
    return loader.loadTestsFromModule(module)


if __name__ == "__main__":
    unittest.main(verbosity=2)
