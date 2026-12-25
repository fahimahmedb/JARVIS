"""Root discovery entry for the existing M05 immersive structural test suite."""
import importlib.util
import unittest
from pathlib import Path

_SOURCE = Path(__file__).resolve().parent / "docs" / "m05" / "20261224" / "test_immersive_design.py"
_SPEC = importlib.util.spec_from_file_location("test_immersive_design", _SOURCE)
_MODULE = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MODULE)
DesignTest = _MODULE.DesignTest


def load_tests(loader, tests, pattern):
    return loader.loadTestsFromTestCase(DesignTest)
