# Inject records=[{"path":...,"sha":...,"content":...},...] in the order of the receipt before executing with python3 -I -B -c.
import sys, types, hashlib, unittest, platform, os
print("RUNTIME",platform.python_version(),"PID",os.getpid(),flush=True)
for record in records:
 b=record["content"].encode()
 sha=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
 assert sha==record["sha"],record["path"]
 print("PIN",record["path"],sha,flush=True)
def blocked(*args,**kwargs): raise AssertionError("real Store/Workspace forbidden in this render-only lane")
pkg=types.ModuleType("jarvis");pkg.__path__=[];sys.modules["jarvis"]=pkg
core=types.ModuleType("jarvis.core");core.Store=blocked;core.Refusal=type("Refusal",(Exception,),{});sys.modules[core.__name__]=core
pilot=types.ModuleType("jarvis.pilot");pilot.Workspace=blocked;sys.modules[pilot.__name__]=pilot
suite=unittest.TestSuite()
for record in records:
 path=record["path"]
 name="jarvis.dashboard" if path.startswith("jarvis/") else path.rsplit("/",1)[1][:-3]
 mod=types.ModuleType(name);mod.__file__=path;mod.__package__="jarvis" if name.startswith("jarvis.") else ""
 sys.modules[name]=mod
 if name=="jarvis.dashboard":pkg.dashboard=mod
 exec(compile(record["content"],path,"exec"),mod.__dict__)
 if name!="jarvis.dashboard":suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
result=unittest.TextTestRunner(verbosity=2).run(suite)
assert result.testsRun==20 and result.wasSuccessful(),(result.testsRun,result.errors,result.failures)
print("PASS_EXIT_0",flush=True)
