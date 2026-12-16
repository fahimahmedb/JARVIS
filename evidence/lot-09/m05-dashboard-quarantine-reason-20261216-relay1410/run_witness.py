import importlib.util
import sys
import types
import unittest
from pathlib import Path

root = Path(__file__).resolve().parent
pkg = types.ModuleType("jarvis")
pkg.__path__ = []
sys.modules["jarvis"] = pkg
core = types.ModuleType("jarvis.core")
pilot = types.ModuleType("jarvis.pilot")
class Unused:
    def __init__(self, *args, **kwargs):
        raise AssertionError("Store/Workspace not part of this render-only test")
core.Store = pilot.Workspace = Unused
core.Refusal = RuntimeError
sys.modules["jarvis.core"] = core
sys.modules["jarvis.pilot"] = pilot
spec = importlib.util.spec_from_file_location("jarvis.dashboard", root / sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
spec = importlib.util.spec_from_file_location("test_dashboard_quarantine_reason", root / "test_dashboard_quarantine_reason.py")
tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tests)
result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(tests))
raise SystemExit(not result.wasSuccessful())
