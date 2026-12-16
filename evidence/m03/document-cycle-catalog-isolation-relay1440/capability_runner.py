"""Run capability challenge on exact catalog candidate and 10 tests on corrected subject."""
import ast, hashlib, json, os, pathlib, shutil, sqlite3, subprocess, sys
root=pathlib.Path(__file__).resolve().parent
assert root.name.startswith("m03-capability-1440-")
def blob(s):
    b=s.encode()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def get_correct(s):
    tree=ast.parse(s)
    f=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="correct"]
    assert len(f)==1
    namespace={}
    exec(compile(ast.Module(body=f,type_ignores=[]),"correct.py","exec"),namespace)
    return namespace["correct"]
try:
    D={}
    for p in sorted(root.glob("inputs*.json")):
        data=json.loads(p.read_text())
        assert not D.keys() & data.keys()
        D.update(data)
    assert len(D)==16
    for name,(h,s) in D.items():
        assert blob(s)==h,(name,blob(s),h)
        print("PIN",name,h,flush=True)
    env={}
    exec(compile(D["reconcile.py"][1],"reconcile.py","exec"),env)
    core,sup=env["build"](D)
    sup=get_correct(D["challenge.py"][1])(sup)
    assert blob(core)=="cdb44c1bc49caad04ea0dced00fd09ca143c688e"
    assert blob(sup)=="019d1394bb5ce0b2bfd39ee0a80a2475bdf6604d"
    core,sup=get_correct(D["catalog_witness.py"][1])(core,sup)
    assert blob(core)=="b9b480dbcf5847aefcf73803223a67473f65b57d"
    assert blob(sup)=="145b258cca67e900521bfe708d3bf7209aef7e48"
    print("BASELINE",blob(core),blob(sup),"PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,"PID",os.getpid(),flush=True)
    fixed=get_correct(D["capability_witness.py"][1])(core,sup)
    print("CANDIDATE",*(blob(s) for s in fixed),flush=True)
    for name,(c,s),expected in [("baseline",(core,sup),(5,4,0,0)),("corrected",fixed,(10,0,0,0))]:
        run=root/name; run.mkdir(mode=0o700)
        (run/"jarvis").mkdir(); (run/"home").mkdir(); (run/"tmp").mkdir()
        for p in ["jarvis/__init__.py","jarvis/memory.py","jarvis/model.py","test_supervisor.py","catalog_witness.py","capability_witness.py"]:
            (run/p).write_text(D[p][1],encoding="utf-8")
        (run/"jarvis/core.py").write_text(c,encoding="utf-8")
        (run/"jarvis/supervisor.py").write_text(s,encoding="utf-8")
        child="""import pathlib,sys,unittest
sys.path.insert(0,str(pathlib.Path.cwd()))
from capability_witness import CapabilityIsolation as C
from catalog_witness import CatalogIsolation as I
names=['test_existing_mac_pending_does_not_starve_local','test_high_priority_mac_not_admitted_by_local_route','test_mac_only_returns_idle_without_mutation','test_expired_mac_lease_unchanged_local_progress','test_legacy_global_cycle_still_parks_mac_and_then_progresses']
tests=[C(n) for n in names]
if pathlib.Path.cwd().name=='corrected':
    tests.extend(I(n) for n in ['test_foreign_pending_cannot_be_claimed','test_foreign_pending_cannot_suppress_local_admission','test_foreign_expired_lease_is_not_reconciled','test_default_cycle_keeps_global_semantics','test_same_catalog_unbound_refuses_before_read'])
result=unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(tests))
print('COUNTS',result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() else 1)
"""
        child_env={"PATH":os.environ.get("PATH","/usr/bin:/bin"),"HOME":str(run/"home"),"TMPDIR":str(run/"tmp"),"GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","LANG":"C.UTF-8"}
        p=subprocess.run([sys.executable,"-I","-S","-B","-c",child],cwd=run,env=child_env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=90)
        print(name,p.returncode,p.stdout,flush=True)
        assert "COUNTS "+" ".join(map(str,expected)) in p.stdout
        assert p.returncode==(1 if expected[1] else 0)
        residue=list((run/"tmp").iterdir());print("TMP_RESIDUE",name,len(residue),flush=True);assert not residue
    print("PASS_SCOPE_M03_CATALOG_AND_CAPABILITY_ISOLATION_10_OF_10",flush=True)
finally:
    shutil.rmtree(root)
    print("SCRATCH_REMOVED",not root.exists(),flush=True)
