import os,sys,hashlib,json,unittest,platform
from pathlib import Path
root=Path(__file__).resolve().parent
print("M04_SOURCE_COMMIT d9196f1d64596e177740053e8749bf41d205f502",flush=True)
pins=json.loads((root/"pins.json").read_text())
assert len(pins)==9
for path,sha in pins.items():
 b=(root/path).read_bytes()
 assert hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==sha
 print("SOURCE_OK",path,sha,flush=True)
def audit(event,args):
 if event in ("socket.connect","socket.bind","socket.sendto","urllib.Request"):
  raise RuntimeError("DEV_NETWORK_DENIED")
 if event=="subprocess.Popen":
  exe=Path(args[0])
  if str(exe) not in ("git","/usr/bin/git",sys.executable) and not (exe.name=="gh-fixture" and exe.is_absolute() and exe.is_relative_to(root/"scratch")):
   raise RuntimeError("DEV_SUBPROCESS_DENIED")
sys.addaudithook(audit)
sys.path.insert(0,str(root))
print("ENV",platform.machine(),sys.version.split()[0],os.getuid(),flush=True)
suite=unittest.TestSuite([unittest.TestLoader().discover(str(root/"tests"),pattern=p) for p in ("test_m04_live_owner.py","test_m04_owner_document.py")])
res=unittest.TextTestRunner(verbosity=2).run(suite)
print("M04_LIVE_RESULT",res.testsRun,len(res.failures),len(res.errors),len(res.skipped),flush=True)
sys.exit(0 if res.wasSuccessful() and res.testsRun==14 and not res.skipped else 1)

