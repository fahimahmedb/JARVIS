import os, pathlib, platform, sys, unittest
root=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root/'tests')]
import test_m04_controller_size_recovery as recovery
assert pathlib.Path(recovery.__file__).resolve()==root/'tests/test_m04_controller_size_recovery.py'
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
print('ENV',platform.platform(),sys.version,flush=True)
print('SCOPE=only previously failing maintained recovery method; unchanged 15 methods not replayed',flush=True)
suite=unittest.TestSuite([recovery.ControllerRecoveryTests('test_explicit_recovery_page_and_search_same_controller')])
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
