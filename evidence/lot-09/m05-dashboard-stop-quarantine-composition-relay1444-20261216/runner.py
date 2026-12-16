import difflib,hashlib,io,sys,types,unittest,platform,os
def blob(s):
 b=s.encode();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
print("PYTHON",platform.python_version(),"PID",os.getpid(),flush=True)
for k,pin in PINS.items():
 assert blob(globals()[k])==pin
 print("PIN",k,pin)
base=BASE.splitlines(keepends=True)
def edits(src):
 lines=src.splitlines(keepends=True)
 return [(i,j,lines[k:l]) for op,i,j,k,l in difflib.SequenceMatcher(a=base,b=lines,autojunk=False).get_opcodes() if op!="equal"]
a,b=edits(STOP),edits(QUAR)
for i,j,_ in a:
 for k,l,_ in b:
  assert (j<k or l<i),(i,j,k,l)
print("DISJOINT_EDIT_RANGES",[(i,j) for i,j,_ in a],[(i,j) for i,j,_ in b])
combined=base[:]
for i,j,new in sorted(a+b,key=lambda x:x[0],reverse=True):combined[i:j]=new
combined="".join(combined)
pkg=types.ModuleType("jarvis");pkg.__path__=[];sys.modules["jarvis"]=pkg
def forbidden(*a,**k):raise AssertionError("store/workspace construction forbidden")
for name,attrs in (("core",{"Store":forbidden,"Refusal":RuntimeError}),("pilot",{"Workspace":forbidden})):
 m=types.ModuleType("jarvis."+name);m.__dict__.update(attrs);sys.modules[m.__name__]=m
def run(label,source,stest):
 m=types.ModuleType("jarvis.dashboard");sys.modules[m.__name__]=m;exec(compile(source,"dashboard.py","exec"),m.__dict__)
 suite=unittest.TestSuite()
 for name,src in (("test_stop",stest),("test_quarantine",QTEST)):
  t=types.ModuleType(name);exec(compile(src,name+".py","exec"),t.__dict__)
  suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(t))
 out=io.StringIO(); result=unittest.TextTestRunner(stream=out,verbosity=2).run(suite)
 print(label,"methods",result.testsRun,"failures",len(result.failures),"errors",len(result.errors))
 print(out.getvalue())
 return result
red=run("COMPOSITION_RED",combined,STEST)
assert red.testsRun==7 and len(red.failures)==1 and len(red.errors)==0
assert "test_quarantine_reason_survives_resume_without_claiming_completion" in str(red.failures[0][0])
old="aucun STOP projet enregistré"; new="aucun arrêt propre au projet enregistré"
assert STOP.count(old)==1 and combined.count(old)==1 and STEST.count(old)==2
corrected=combined.replace(old,new)
newtest=STEST.replace(old,new)
green=run("COMPOSITION_GREEN",corrected,newtest)
assert green.testsRun==7 and green.wasSuccessful()
print("REVISED_STOP",blob(STOP.replace(old,new)),"REVISED_TEST",blob(newtest),"COMBINED",blob(corrected),"QTEST_UNCHANGED",blob(QTEST))
print("PASS_EXIT_0",flush=True)
