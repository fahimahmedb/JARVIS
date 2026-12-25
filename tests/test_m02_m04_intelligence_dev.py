"""Intègre les recettes DEV M02/M04 du lot vultr-1214-m02-m04 à la suite canonique.

Les modules d'origine restent inchangés dans dev/vultr-1214-m02-m04 et sont
exécutés ici sans fournisseur, réseau ni code généré.
"""
from pathlib import Path
import importlib
import sys
import unittest

DEV_DIR = Path(__file__).resolve().parents[1] / "dev" / "vultr-1214-m02-m04"
if str(DEV_DIR) not in sys.path:
    sys.path.insert(0, str(DEV_DIR))

MODULES = (
    "test_quality",
    "test_extended",
    "test_evaluation",
    "test_schema_reference",
    "test_supplement_matrix",
    "test_voice_turn",
)


def load_tests(loader, standard_tests, pattern):
    suite = unittest.TestSuite()
    suite.addTests(standard_tests)
    for name in MODULES:
        module = importlib.import_module(name)
        suite.addTests(loader.loadTestsFromModule(module))
    return suite
