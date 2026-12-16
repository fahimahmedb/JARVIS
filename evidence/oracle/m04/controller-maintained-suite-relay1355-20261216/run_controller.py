import os,pathlib,sys,unittest
root=pathlib.Path(__file__).resolve().parent
tmp=(root/'tmp').resolve()
sys.path[:0]=[str(root),str(root/'tests')]
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
counts={'git':0,'synthetic':0,'blocked':0}
def in_tmp(p):
    return p is not None and pathlib.Path(os.fsdecode(p)).resolve().is_relative_to(tmp)
def gate(event,args):
    if event=='subprocess.Popen':
        exe,argv,cwd,env=args
        if os.fsdecode(exe)=='git' and in_tmp(cwd) and argv[:3]==['git','-c','protocol.allow=never'] and 'core.hooksPath=/dev/null' in argv and env and 'GH_TOKEN' not in env:
            counts['git']+=1
            return
        if in_tmp(exe) and pathlib.Path(os.fsdecode(exe)).name=='gh-synthetic' and argv[1:6]==['api','--hostname','github.com','--method','GET'] and argv[-1].startswith('repos/fixture/project/git/') and env and env.get('GH_TOKEN')=='synthetic-only' and in_tmp(env.get('HOME')):
            counts['synthetic']+=1
            return
        counts['blocked']+=1
        raise RuntimeError('LOCAL_CONTROLLER_FIXTURE_EXTERNAL_OPERATION_REFUSED')
    if event.startswith('socket.') or event in ('os.system','os.posix_spawn','os.exec'):
        counts['blocked']+=1
        raise RuntimeError('LOCAL_CONTROLLER_FIXTURE_EXTERNAL_OPERATION_REFUSED')
sys.addaudithook(gate)
import test_m04_controller as controller
import jarvis.m04_controller
assert pathlib.Path(jarvis.m04_controller.__file__).resolve()==root/'jarvis/m04_controller.py'
assert pathlib.Path(controller.__file__).resolve()==root/'tests/test_m04_controller.py'
print('ENV',os.uname().sysname,os.uname().release,os.uname().machine,sys.version,flush=True)
print('SCOPE=ControllerTests only; isolated local Git, fixture gh-synthetic, no real token',flush=True)
suite=unittest.defaultTestLoader.loadTestsFromTestCase(controller.ControllerTests)
assert suite.countTestCases()==4
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),'subprocess_counts',counts,flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped and not counts['blocked'] else 1)
