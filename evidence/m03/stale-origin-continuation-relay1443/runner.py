import hashlib, pathlib, sys, os, sqlite3, unittest
root=pathlib.Path(__file__).resolve().parent
assert root.name.startswith("m03-stale-origin-1443.") and root.stat().st_mode & 0o777 == 0o700
sys.path.insert(0,str(root))
pins={"bridge_core":"8d94f837c7c40f39e9478fda6715012883c5c6fe","bridge_supervisor":"1abc6f00e0433c47b7ce999c20a2a374989b14cb","cycle_core":"6ee851cedb498dce873345b23a62550961ce6610","cycle_supervisor":"a2d1f7049a74037612a70315e46b7fba0257bb63","f84936e590f625d967c75014aff4b6e45da11db9":"f84936e590f625d967c75014aff4b6e45da11db9","a389aeecdaad23733a5ddaa9943ddff1d6a85b2b":"a389aeecdaad23733a5ddaa9943ddff1d6a85b2b","1743b468295663196943b0d060c203e34d951845":"1743b468295663196943b0d060c203e34d951845","f62bcbd7a21a8be9183f8d1cb02586f0baa77017":"f62bcbd7a21a8be9183f8d1cb02586f0baa77017","reconcile.py":"c284d502fbf73302a442cb6ccb480a7c0fc4cad1","challenge.py":"1504ae4149d10570bc157768b614987b2c265ee1","init.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","memory.py":"74fe8113f3512d58450d3342d33ed8cdaebd8d56","model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","test_supervisor.py":"32065d1261db066994b594afd66f85fdc8238181","witness.py":"297f523c6a0d3b133045cbf43d071819db1996fa","stale_witness.py":"cee0266f5ab62bd0915c592cf81e4306c7bcc176"}
D={}
for n,h in pins.items():
    b=(root/n).read_bytes()
    actual=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
    print("PIN",n,actual,flush=True)
    assert actual==h,(n,actual,h)
    D[n]=(h,b.decode())
from reconcile import build, blob
core,sup=build(D)
assert blob(core)=="cdb44c1bc49caad04ea0dced00fd09ca143c688e"
pkg=root/"jarvis"
pkg.mkdir(mode=0o700)
for n in ("memory.py","model.py"):
    (pkg/n).write_bytes((root/n).read_bytes())
(pkg/"__init__.py").write_bytes((root/"init.py").read_bytes())
(pkg/"core.py").write_text(core)
(pkg/"supervisor.py").write_text(sup)
from challenge import correct
sup=correct(sup)
assert blob(sup)=="019d1394bb5ce0b2bfd39ee0a80a2475bdf6604d"
(pkg/"supervisor.py").write_text(sup)
# challenge imports the historical witness (which imports Supervisor); remove those
# cached modules so the test imports the final corrected exact candidate.
for k in list(sys.modules):
    if k=="jarvis" or k.startswith("jarvis.") or k in ("witness","test_supervisor","challenge"):
        del sys.modules[k]
print("SUBJECT",blob(core),blob(sup),"PYTHON",sys.version.split()[0],"SQLITE",sqlite3.sqlite_version,"PID",os.getpid(),flush=True)
from stale_witness import StaleOriginContinuation
suite=unittest.TestSuite([StaleOriginContinuation("test_unchanged_source_after_head_drift")])
result=unittest.TextTestRunner(verbosity=2).run(suite)
print("COUNTS",result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
residue=list(pathlib.Path(os.environ["TMPDIR"]).iterdir())
print("TMP_RESIDUE",len(residue),flush=True)
sys.exit(0 if result.wasSuccessful() and not residue else 1)
