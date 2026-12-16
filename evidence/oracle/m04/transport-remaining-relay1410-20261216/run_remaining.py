import hashlib, json, os, pathlib, sys, unittest
root=pathlib.Path(__file__).resolve().parent
tmp=(root/"tmp").resolve()
sys.path[:0]=[str(root),str(root/"tests")]
for i in range(7):
    p=json.loads((root/f"pin-{i}.json").read_text())
    b=(root/p["path"]).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==p["sha"]
print("RECHECK_PINS=7/7",flush=True)
assert not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY"))
counts={"git":0,"synthetic":0,"blocked":0}
def in_tmp(p):
    return p is not None and pathlib.Path(os.fsdecode(p)).resolve().is_relative_to(tmp)
def gate(event,args):
    if event=="subprocess.Popen":
        exe,argv,cwd,env=args
        if os.fsdecode(exe)=="git" and in_tmp(cwd) and argv[:9]==["git","-c","protocol.allow=never","-c","core.hooksPath=/dev/null","-c","user.name=Fixture","-c","user.email=fixture@local.invalid"] and argv[9] in ("init","add","commit","rev-parse","ls-tree","cat-file","status") and env and not any(k in env for k in ("GH_TOKEN","GITHUB_TOKEN")):
            counts["git"]+=1
            return
        if in_tmp(exe) and pathlib.Path(os.fsdecode(exe)).name=="gh-fixture" and argv[1:6]==["api","--hostname","github.com","--method","GET"] and argv[-1]=="repos/fixture/project/git/ref/heads/main" and env and env.get("GH_TOKEN")=="fixture-token" and in_tmp(env.get("HOME")) and in_tmp(env.get("GH_CONFIG_DIR")):
            counts["synthetic"]+=1
            return
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_TRANSPORT_FIXTURE_EXTERNAL_OPERATION_REFUSED")
    if event.startswith("socket.") or event in ("os.system","os.posix_spawn","os.exec"):
        counts["blocked"]+=1
        raise RuntimeError("LOCAL_TRANSPORT_FIXTURE_EXTERNAL_OPERATION_REFUSED")
sys.addaudithook(gate)
import test_m04_transport_boundaries as t
import test_m04_github_reader as r
names=("test_exact_membership_and_pagination","test_same_blob_other_path_not_granted","test_tree_forgery_truncation_and_duplicate","test_wrong_blob_and_size","test_drift_before_and_after","test_symlink_and_empty","test_wrong_grant_and_commit_mapping")
suite=unittest.TestSuite([t.EnabledReaderRegression(n) for n in names])
suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(r.GhGetTests))
assert suite.countTestCases()==10
print("ENV",os.uname().sysname,os.uname().release,os.uname().machine,sys.version,flush=True)
print("SCOPE=7 inherited cache-enabled methods, 3 direct transport fixture methods; no real token",flush=True)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print("TERMINAL",result.testsRun,"failures",len(result.failures),"errors",len(result.errors),"skipped",len(result.skipped),"subprocess_counts",counts,flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped and not counts["blocked"] else 1)
