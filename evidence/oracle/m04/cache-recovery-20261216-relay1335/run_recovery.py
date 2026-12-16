import os, pathlib, platform, sys, unittest
root=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root/'tests')]
import test_m04_head_drift_latch as drift
import test_m04_cache_size_recovery as cache
import test_m04_controller_size_recovery as controller
for module in (drift,cache,controller):
    assert pathlib.Path(module.__file__).resolve().parent==root/'tests'
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
print('ENV',platform.platform(),sys.version,flush=True)
print('SCOPE=HeadDriftLatchTests, SizeRecoveryTests, ControllerRecoveryTests; local synthetic Git and synthetic executable only',flush=True)
loader=unittest.defaultTestLoader
suite=unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (drift.HeadDriftLatchTests,cache.SizeRecoveryTests,controller.ControllerRecoveryTests))
print('COUNT',suite.countTestCases(),flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
