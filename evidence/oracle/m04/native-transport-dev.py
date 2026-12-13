import os,sys,hashlib,platform,unittest
from pathlib import Path
root=Path(__file__).resolve().parent
print("M04_SOURCE_COMMIT 6f8a64daa1d7c81cbd69b147a34f1e379c2a648b",flush=True)
print("HERMES_SOURCE_COMMIT 750c82d8c6ea29fe0d431cd71d4baef86692eb64",flush=True)
print("ENV",platform.machine(),sys.version.split()[0],os.getuid(),flush=True)
for path,sha in {"jarvis/__init__.py":"0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51","jarvis/core.py":"c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601","jarvis/model.py":"7bb5dae15b35432b3efdf552f57cdeb5cb0722b4","jarvis/memory.py":"4d50312232c61ce0003e26a0d3edb9209c0171ae","jarvis/hermes_document.py":"e030a3abc914a247725f04a1fa8b38a53db955ba","tests/test_m04_hermes_bridge.py":"9906274b311f85d4b90a9eaf8d2f9901c5f0a232","tools/registry.py":"cdb33762d9fdf370ddba65d7f7445e7403ab9d7f","tools/arg_validation.py":"d1084f91c1c7c5f24e129d0b8a407d164aa27288","tools/__init__.py":"db946d0e2bc62d468804968c074f844b5fa0cbb3","hermes_constants.py":"6440f9a8d3b7b474a4adb17c48a1272b184ee1ac","hermes_scope.py":"caa32072c026e7e796c3b261ab3a150416821be0","tools/context.py":"c2dc13f0a12946b2cdfcc0045548dfb14aafdba4","utils/env.py":"5a595dc4f467c67532b225d336df34bfd91ab7af","terminal_backends/hosted_scope.py":"96d299f7828a08fb5baaa719e72203a8f0fa85d9","jarvis/github_document.py":"f1859f52bee89e001cd56e5256fbe1d50b9d5106","tests/test_m04_github_reader.py":"3452012a55b0adffefe12563f453577cf01e7e71","jarvis/__main__.py":"2e24af83ac209bdfbdd5d7f806b087bcc80f272b","jarvis/daemon.py":"e96c5e6f9fbbaab1dc9305a830b77d3122fa0169","jarvis/supervisor.py":"d707cdbcd34015486c00fbc61d5ea7aa6c70e1ea","jarvis/pilot.py":"9f36c0d420620c9ff4ff3a883047d98063b44ff0","jarvis/tools.py":"a70f72172a78d96e9d5f4e64d5d3599b2d87f2f7","tests/test_tools.py":"19917dd12a95fe97aa03826eef3004d979f0d784","tests/test_m04_document_tool.py":"de963ed2a9525d4020b46e5a4b10545e8d083624","tests/test_memory.py":"73413a9eb44fe265b07621b4b6976cc39d6316d9","tests/test_m04_reader.py":"f2fbada5f9ddcddda149f4770b0a5101a1199188"}.items():
 b=(root/path).read_bytes()
 assert hashlib.sha1(("blob "+str(len(b))+chr(0)).encode()+b).hexdigest()==sha,path
 print("SOURCE_OK",path,sha,flush=True)
def audit(event,args):
 if event in ("socket.connect","socket.bind","socket.sendto","urllib.Request"):
  raise RuntimeError("DEV_NETWORK_DENIED")
 if event=="subprocess.Popen":
  exe=Path(args[0])
  fixture=exe.name=="gh-fixture" and exe.is_absolute() and exe.resolve().is_relative_to(root/"scratch")
  if str(exe) not in ("git","/usr/bin/git") and not fixture:
   raise RuntimeError("DEV_SUBPROCESS_DENIED")
sys.addaudithook(audit)
sys.path.insert(0,str(root))
os.chdir(root)
# Import exact leaf utils/env.py without the unused YAML facade; namespace
# terminal_backends loads exact hosted_scope.py, not its unrelated package init.
import utils
from utils.env import env_var_enabled
utils.env_var_enabled=env_var_enabled
print("COMPONENT_TEST_ONLY real registry/context/arg_validation; utils facade and terminal package init omitted",flush=True)
from tools import registry as native
from tools.context import hosted_tool_refusal
assert hosted_tool_refusal("jarvis_document_page") is None
print("NATIVE_REGISTRY_FILE",native.__file__,flush=True)
total=0
rc=0
for pattern,expected in [("test_m04_hermes_bridge.py",5),("test_m04_github_reader.py",9),("test_m04_document_tool.py",11),("test_m04_reader.py",13),("test_memory.py",11),("test_tools.py",5)]:
 print("RUN",pattern,flush=True)
 suite=unittest.TestLoader().discover(str(root/"tests"),pattern=pattern)
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 passed=result.wasSuccessful() and result.testsRun==expected and not result.skipped
 print("M04_SUITE_RESULT",pattern,result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
 if not passed:rc=1
 total+=result.testsRun
print("M04_TOTAL",total,flush=True)
sys.exit(rc)

