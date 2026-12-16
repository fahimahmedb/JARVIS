import os, pathlib, sys, unittest
root=pathlib.Path(__file__).resolve().parent
tmp=(root/"tmp").resolve()
sys.path[:0]=[str(root),str(root/"tests")]
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
counts={"synthetic":0,"blocked":0}
def in_tmp(p):
    return p is not None and pathlib.Path(os.fsdecode(p)).resolve().is_relative_to(tmp)
def gate(event,args):
    if event=="subprocess.Popen":
        exe,argv,cwd,env=args
        if in_tmp(exe) and pathlib.Path(os.fsdecode(exe)).name=="gh-fixture" and argv[1:6]==["api","--hostname","github.com","--method","GET"] and argv[-1]=="repos/fixture/project/git/ref/heads/main" and env and env.get("GH_TOKEN")=="synthetic-only" and in_tmp(env.get("HOME")) and in_tmp(env.get("GH_CONFIG_DIR")):
            counts["synthetic"]+=1
            return
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_GUARD_FIXTURE_EXTERNAL_OPERATION_REFUSED")
    if event.startswith("socket.") or event in ("os.system","os.posix_spawn","os.exec"):
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_GUARD_FIXTURE_EXTERNAL_OPERATION_REFUSED")
sys.addaudithook(gate)
import test_m04_transport_boundaries as t
import jarvis.github_document as gd
assert pathlib.Path(t.__file__).resolve()==root/"tests/test_m04_transport_boundaries.py"
assert pathlib.Path(gd.__file__).resolve()==root/"jarvis/github_document.py"
print("ENV",os.uname().sysname,os.uname().release,os.uname().machine,sys.version,flush=True)
print("SCOPE=GuardTests only; synthetic process fixture; no real token",flush=True)
suite=unittest.defaultTestLoader.loadTestsFromTestCase(t.GuardTests)
assert suite.countTestCases()==5
result=unittest.TextTestRunner(verbosity=2).run(suite)
print("TERMINAL",result.testsRun,"failures",len(result.failures),"errors",len(result.errors),"skipped",len(result.skipped),"subprocess_counts",counts,flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped and not counts["blocked"] else 1)
