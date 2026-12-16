import os,pathlib,sys,unittest
root=pathlib.Path(__file__).resolve().parent
tmp=(root/'tmp').resolve()
sys.path[:0]=[str(root),str(root/'tests')]
assert not any(k in os.environ for k in ('GH_TOKEN','GITHUB_TOKEN','OPENAI_API_KEY'))
counts={'git':0,'blocked':0}
allowed_git={'init','add','commit','rev-parse','ls-tree','cat-file','status'}
def gate(event,args):
    if event=='subprocess.Popen':
        exe,argv,cwd,env=args
        if os.fsdecode(exe)=='git' and cwd is not None and pathlib.Path(os.fsdecode(cwd)).resolve().is_relative_to(tmp) and argv[:9]==['git','-c','protocol.allow=never','-c','core.hooksPath=/dev/null','-c','user.name=Fixture','-c','user.email=fixture@local.invalid'] and len(argv)>9 and argv[9] in allowed_git and env and 'GH_TOKEN' not in env and 'GITHUB_TOKEN' not in env and env.get('GIT_CONFIG_GLOBAL')=='/dev/null':
            counts['git']+=1
            return
        counts['blocked']+=1
        raise RuntimeError('LOCAL_CACHE_FIXTURE_EXTERNAL_OPERATION_REFUSED')
    if event.startswith('socket.') or event in ('os.system','os.posix_spawn','os.exec'):
        counts['blocked']+=1
        raise RuntimeError('LOCAL_CACHE_FIXTURE_EXTERNAL_OPERATION_REFUSED')
sys.addaudithook(gate)
import test_m04_transport_boundaries as boundary
import jarvis.github_document
assert pathlib.Path(jarvis.github_document.__file__).resolve()==root/'jarvis/github_document.py'
assert pathlib.Path(boundary.__file__).resolve()==root/'tests/test_m04_transport_boundaries.py'
print('ENV',os.uname().sysname,os.uname().release,os.uname().machine,sys.version,flush=True)
print('SCOPE=CacheTests only; tree cache enabled, document cache default off; local Git, no gh, no network',flush=True)
suite=unittest.defaultTestLoader.loadTestsFromTestCase(boundary.CacheTests)
assert suite.countTestCases()==10
result=unittest.TextTestRunner(verbosity=2).run(suite)
print('TERMINAL',result.testsRun,'failures',len(result.failures),'errors',len(result.errors),'skipped',len(result.skipped),'subprocess_counts',counts,flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped and not counts['blocked'] else 1)
