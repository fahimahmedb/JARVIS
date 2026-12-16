import os, pathlib, platform, sys, unittest
root=pathlib.Path(__file__).resolve().parent
sys.path[:0]=[str(root),str(root/'tests')]
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
blocked=[]
def forbid_external(event,args):
    if event.startswith('socket.') or event in ('subprocess.Popen','os.system','os.posix_spawn','os.exec'):
        blocked.append(event)
        raise RuntimeError('LOCAL_SCOPE_FIXTURE_EXTERNAL_OPERATION_REFUSED')
sys.addaudithook(forbid_external)
import test_m04_controller_scope as scope
import test_m04_supervisor_scope_composition as claim
import jarvis.m04_controller
assert pathlib.Path(jarvis.m04_controller.__file__).resolve()==root/'jarvis/m04_controller.py'
for module in (scope,claim):
    assert pathlib.Path(module.__file__).resolve().parent==root/'tests'
print('ENV',os.uname().sysname+" "+os.uname().release+" "+os.uname().machine,sys.version,flush=True)
print('SCOPE=ControllerScopeTests, ControllerClaimAdapterTests; mocked binder and LeaseScope fixture; no real transport or native registry',flush=True)
loader=unittest.defaultTestLoader
suite=unittest.TestSuite(loader.loadTestsFromTestCase(c) for c in (scope.ControllerScopeTests,claim.ControllerClaimAdapterTests))
print('COUNT',suite.countTestCases(),flush=True)
assert suite.countTestCases()==11
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),'blocked_external_attempts',len(blocked),flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped and not blocked else 1)
