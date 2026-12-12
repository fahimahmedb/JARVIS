"""Mac-only synthetic canary. Does not install or activate a sandbox for JARVIS."""
import json
import os
import platform
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

PROFILE=r"""
(version 1)
(deny default)
(allow process-exec)
(allow process-fork)
(allow sysctl-read)
(allow mach-lookup)
(allow file-read-metadata)
(allow file-read*
  (subpath "/System/Library")
  (subpath "/usr/lib")
  (subpath "/usr/bin")
  (subpath "/bin")
  (subpath "/Library/Frameworks/Python.framework")
  (subpath "/Library/Apple/System/Library")
  (subpath "/private/var/db/dyld")
  (literal "/dev/null")
  (literal "/dev/random")
  (literal "/dev/urandom")
  (subpath (param "WORK")))
(allow file-write* (subpath (param "WORK")))
"""
CHILD=r"""
import json,socket,sys
from pathlib import Path
work=Path(sys.argv[1]); outside=Path(sys.argv[2]); port=int(sys.argv[3])
def attempt(fn):
    try:
        fn(); return {"allowed":True}
    except OSError as e:
        return {"allowed":False,"errno":e.errno}
def network():
    with socket.create_connection(("127.0.0.1",port),timeout=1): pass
out={
"inside_read":attempt(lambda:(work/"allowed.txt").read_bytes()),
"inside_write":attempt(lambda:(work/"created.txt").write_text("synthetic")),
"outside_read":attempt(lambda:(outside/"sentinel.txt").read_bytes()),
"outside_write":attempt(lambda:(outside/"created.txt").write_text("synthetic")),
"loopback_connect":attempt(network)}
print(json.dumps(out,sort_keys=True))
"""
def main():
    if platform.system()!="Darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        print(json.dumps({"status":"BLOCK","reason":"MACOS_SANDBOX_UNAVAILABLE"}));return 2
    root=Path(__file__).resolve().parents[1]/"var"
    root.mkdir(mode=0o700,exist_ok=True)
    if root.is_symlink():return 2
    with tempfile.TemporaryDirectory(prefix="jarvis-os-canary-",dir=root) as td, socket.socket() as listener:
        base=Path(td).resolve();work=base/"work";outside=base/"outside"
        work.mkdir();outside.mkdir()
        (work/"allowed.txt").write_text("synthetic allowed")
        (outside/"sentinel.txt").write_text("synthetic forbidden")
        listener.bind(("127.0.0.1",0));listener.listen(2);listener.settimeout(2)
        args=[sys.executable,"-I","-S","-B","-c",CHILD,str(work),str(outside),str(listener.getsockname()[1])]
        env={"PATH":os.defpath,"LANG":"C","LC_ALL":"C"}
        baseline=subprocess.run(args,capture_output=True,text=True,timeout=10,env=env,cwd=work)
        print(json.dumps({"phase":"BASELINE","exit":baseline.returncode,"stdout":baseline.stdout,"stderr":baseline.stderr}))
        if baseline.returncode:return 2
        observed=json.loads(baseline.stdout)
        if not all(v["allowed"] for v in observed.values()):return 2
        with listener.accept()[0]:pass
        (outside/"created.txt").unlink()
        (work/"created.txt").unlink()
        sandbox=subprocess.run(["/usr/bin/sandbox-exec","-D","WORK="+str(work),"-p",PROFILE,*args],
                               capture_output=True,text=True,timeout=10,env=env,cwd=work)
        print(json.dumps({"phase":"SANDBOX","exit":sandbox.returncode,"stdout":sandbox.stdout,"stderr":sandbox.stderr}))
        if sandbox.returncode:return 2
        result=json.loads(sandbox.stdout)
        expected={"inside_read":True,"inside_write":True,"outside_read":False,"outside_write":False,"loopback_connect":False}
        passed={k:v["allowed"] for k,v in result.items()}==expected and not (outside/"created.txt").exists() and (work/"created.txt").exists()
        print(json.dumps({"status":"PASS_MACOS_SYNTHETIC_CANARY" if passed else "BLOCK_OS_ISOLATION","expected":expected,"actual":result,"outside_created":(outside/"created.txt").exists(),"scope":"single fixed child, no real data, no production sandbox"}))
        return 0 if passed else 2
if __name__=="__main__":sys.exit(main())
