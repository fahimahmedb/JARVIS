import hashlib,io,sys,types,unittest,platform,os
def blob(s):
 b=s.encode();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
print("PYTHON",platform.python_version(),"PID",os.getpid(),flush=True)
assert blob(BASE)==PIN,(blob(BASE),PIN)
print("BASE",blob(BASE),"CANDIDATE",blob(CAND),"TEST",blob(TEST),flush=True)
pkg=types.ModuleType("jarvis");pkg.__path__=[];sys.modules["jarvis"]=pkg
def forbidden(*a,**k):raise AssertionError("store/workspace construction forbidden")
for name,attrs in (("core",{"Store":forbidden,"Refusal":RuntimeError}),("pilot",{"Workspace":forbidden})):
 m=types.ModuleType("jarvis."+name);m.__dict__.update(attrs);sys.modules[m.__name__]=m
def run(label,source):
 m=types.ModuleType("jarvis.dashboard");sys.modules[m.__name__]=m;exec(compile(source,"dashboard.py","exec"),m.__dict__)
 t=types.ModuleType("test_dashboard_stop_scope");exec(compile(TEST,"test_dashboard_stop_scope.py","exec"),t.__dict__)
 out=io.StringIO(); result=unittest.TextTestRunner(stream=out,verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(t))
 print(label,"methods",result.testsRun,"failures",len(result.failures),"errors",len(result.errors),flush=True)
 print(out.getvalue() if label=="GREEN" else "\n".join(x for x in out.getvalue().splitlines() if x.startswith(("FAIL:","Ran ","FAILED"))),flush=True)
 return result
red=run("RED",BASE);assert red.testsRun==2 and not red.wasSuccessful() and len(red.errors)==0
green=run("GREEN",CAND);assert green.testsRun==2 and green.wasSuccessful()
print("PASS_EXIT_0",flush=True)
