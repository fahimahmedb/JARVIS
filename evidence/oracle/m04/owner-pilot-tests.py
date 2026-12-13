import os,sys,unittest,platform
from pathlib import Path
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root))
print("M04_SOURCE_COMMIT 3cc339096350f56e2229bfb5f2a063428571bb2c",flush=True)
print("ENV",platform.machine(),sys.version.split()[0],os.getuid(),flush=True)
def audit(event,args):
 if event in ("socket.connect","socket.bind","socket.sendto","urllib.Request"):
  raise RuntimeError("DEV_NETWORK_DENIED")
 if event=="subprocess.Popen" and args[0] not in ("git","/usr/bin/git"):
  raise RuntimeError("DEV_SUBPROCESS_DENIED")
sys.addaudithook(audit)
suite=unittest.defaultTestLoader.discover(str(root/"tests"),pattern="test_m04_owner_document.py")
result=unittest.TextTestRunner(verbosity=2).run(suite)
print("M04_OWNER_TEST_RESULT",result.testsRun,len(result.failures),len(result.errors),len(result.skipped),flush=True)
sys.exit(0 if result.wasSuccessful() and result.testsRun==6 and not result.skipped else 1)
