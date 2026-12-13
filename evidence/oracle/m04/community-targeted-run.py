import os,sys,hashlib,platform,unittest,json
from pathlib import Path
root=Path(__file__).resolve().parent
print("M04_SOURCE_COMMIT 1a786048dbb41e619f91de05dd3e03245af4c11a",flush=True)
print("HERMES_SOURCE_COMMIT 750c82d8c6ea29fe0d431cd71d4baef86692eb64",flush=True)
print("ENV",platform.machine(),sys.version.split()[0],os.getuid(),flush=True)
pins=json.loads((root/"pins.json").read_text())
assert len(pins)==18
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
print("COMPONENT_TEST_ONLY real registry/context/arg_validation; utils facade and terminal package init omitted",flush=True)
from tools import registry as native
from tools.context import hosted_tool_refusal
assert hosted_tool_refusal("jarvis_document_page") is None
rc=0
for pattern,expected in [("test_m04_hermes_bridge.py",9),("test_m04_owner_document.py",8)]:
 print("RUN",pattern,flush=True)
 suite=unittest.TestLoader().discover(str(root/"tests"),pattern=pattern)
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 print("M04_SUITE_RESULT",pattern,result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
 if not result.wasSuccessful() or result.testsRun!=expected or result.skipped:rc=1
sys.exit(rc)

