"""Run only five predeclared catalog-isolation tests in a private scratch."""
import ast, hashlib, json, os, pathlib, shutil, sqlite3, subprocess, sys
root=pathlib.Path(__file__).resolve().parent
assert root.name.startswith("m03-catalog-1440-")
def blob(s):
    b=s.encode()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
try:
    D={}
    for p in sorted(root.glob("inputs*.json")):
        data=json.loads(p.read_text())
        assert not D.keys() & data.keys()
        D.update(data)
    assert len(D)==15
    for name,(h,s) in D.items():
        assert blob(s)==h,(name,blob(s),h)
        print("PIN",name,h,flush=True)
    env={}
    exec(compile(D["reconcile.py"][1],"reconcile.py","exec"),env)
    core,sup=env["build"](D)
    tree=ast.parse(D["challenge.py"][1])
    correction=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="correct"]
    assert len(correction)==1
    namespace={}
    exec(compile(ast.Module(body=correction,type_ignores=[]),"challenge.py","exec"),namespace)
    sup=namespace["correct"](sup)
    assert blob(core)=="cdb44c1bc49caad04ea0dced00fd09ca143c688e"
    assert blob(sup)=="019d1394bb5ce0b2bfd39ee0a80a2475bdf6604d"
    print("BASELINE",blob(core),blob(sup),"PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,"PID",os.getpid(),flush=True)
    tree=ast.parse(D["catalog_witness.py"][1])
    correction=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="correct"]
    assert len(correction)==1
    namespace={}
    exec(compile(ast.Module(body=correction,type_ignores=[]),"catalog_witness.py","exec"),namespace)
    fixed=namespace["correct"](core,sup)
    print("CANDIDATE",*(blob(s) for s in fixed),flush=True)
    for name,(c,s),expected in [("baseline",(core,sup),(2,2,0,0)),("corrected",fixed,(5,0,0,0))]:
        run=root/name; run.mkdir(mode=0o700)
        (run/"jarvis").mkdir(); (run/"home").mkdir(); (run/"tmp").mkdir()
        for p in ["jarvis/__init__.py","jarvis/memory.py","jarvis/model.py","test_supervisor.py","catalog_witness.py"]:
            (run/p).write_text(D[p][1],encoding="utf-8")
        (run/"jarvis/core.py").write_text(c,encoding="utf-8")
        (run/"jarvis/supervisor.py").write_text(s,encoding="utf-8")
        child="""import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path.cwd()))
from catalog_witness import CatalogIsolation
names=['test_foreign_pending_cannot_be_claimed','test_foreign_pending_cannot_suppress_local_admission','test_foreign_expired_lease_is_not_reconciled','test_default_cycle_keeps_global_semantics','test_same_catalog_unbound_refuses_before_read']
if pathlib.Path.cwd().name=='baseline': names=[names[0],names[2]]
result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(CatalogIsolation(n) for n in names))
print('COUNTS',result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() else 1)
"""
        child_env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":str(run/"home"),"TMPDIR":str(run/"tmp"),"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","LANG":"C.UTF-8"}
        p=subprocess.run([sys.executable,"-I","-S","-B","-c",child],cwd=run,env=child_env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=60)
        print(name,p.returncode,p.stdout,flush=True)
        assert "COUNTS "+" ".join(map(str,expected)) in p.stdout
        assert p.returncode==(1 if expected[1] else 0)
        residue=list((run/"tmp").iterdir());print("TMP_RESIDUE",name,len(residue),flush=True);assert not residue
    print("PASS_SCOPE_M03_CATALOG_ISOLATION_5_OF_5",flush=True)
finally:
    shutil.rmtree(root)
    print("SCRATCH_REMOVED",not root.exists(),flush=True)
