import os, pathlib, platform, sys, unittest
root=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root/'tests')]
import test_m04_projection_controller as projection
import test_m04_mission_budget as mission
import jarvis.m04_controller
assert pathlib.Path(jarvis.m04_controller.__file__).resolve()==root/'jarvis/m04_controller.py'
assert pathlib.Path(projection.__file__).resolve()==root/'tests/test_m04_projection_controller.py'
assert pathlib.Path(mission.__file__).resolve()==root/'tests/test_m04_mission_budget.py'
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
print('ENV',platform.platform(),sys.version,flush=True)
print('SCOPE=ProjectionTests, ControllerProjectionTests, MissionBudgetRegression; local synthetic Git and synthetic executable only',flush=True)
loader=unittest.defaultTestLoader
suite=unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (projection.ProjectionTests,projection.ControllerProjectionTests,mission.MissionBudgetRegression))
print('COUNT',suite.countTestCases(),flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
