import os,sys,hashlib,platform,unittest,json
from pathlib import Path
root=Path(__file__).resolve().parent
print("M04_SOURCE_COMMIT 41b57024d36a0f553007ed1c289e1935e927ce7f",flush=True)
print("HERMES_SOURCE_COMMIT 750c82d8c6ea29fe0d431cd71d4baef86692eb64",flush=True)
print("ENV",platform.machine(),sys.version.split()[0],os.getuid(),flush=True)
pins=json.loads((root/"pins.json").read_text())
assert len(pins)==16
for path,sha in pins.items():
 b=(root/path).read_bytes()
 assert hashlib.sha1(("blob "+str(len(b))+chr(0)).encode()+b).hexdigest()==sha,path
 print("SOURCE_OK",path,sha,flush=True)
def audit(event,args):
 if event in ("socket.connect","socket.bind","socket.sendto","urllib.Request"):
  raise RuntimeError("DEV_NETWORK_DENIED")
 if event=="subprocess.Popen" and args[0] not in ("git","/usr/bin/git"):
  raise RuntimeError("DEV_SUBPROCESS_DENIED")
sys.addaudithook(audit)
sys.path.insert(0,str(root))
os.chdir(root)
import utils
from utils.env import env_var_enabled
utils.env_var_enabled=env_var_enabled
print("COMPONENT_TEST_ONLY real registry/context/arg_validation/daemon_pool; package facades omitted; no approval callbacks installed",flush=True)
suite=unittest.TestLoader().discover(str(root/"tests"),pattern="test_m04_native_worker.py")
result=unittest.TextTestRunner(verbosity=2).run(suite)
print("M04_WORKER_RESULT",result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and result.testsRun==3 and not result.skipped else 1)

