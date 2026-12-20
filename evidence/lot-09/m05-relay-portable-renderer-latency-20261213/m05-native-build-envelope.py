"""M05 DEV-only reuse of the existing transient systemd isolation envelope.
No persistent service, no gateway, no model, no real projects. Root is used only
to construct/clean the temporary root and supervise the dedicated UID cgroup."""
import os,sys,pathlib,tempfile,subprocess,socket,time,shutil,signal,ipaddress,re
os.umask(0o022)
assert os.geteuid()==0
phase=sys.argv[1]
assert phase in ("deps","build","test")
scratch=pathlib.Path(sys.argv[2])
assert scratch.parent==pathlib.Path("/var/lib/jarvis-qual") and re.fullmatch(r"m05-build-20261213-[a-z0-9_]+",scratch.name)
assert scratch.resolve()==scratch and scratch.stat().st_uid==994 and scratch.stat().st_gid==987
assert (scratch/"STAGE_PASS").is_file()
assert not (scratch/{"deps":"DEPS_PASS","build":"ARTIFACT_PASS","test":"TEST_PASS"}[phase]).exists()
if phase!="deps":assert (scratch/"DEPS_PASS").is_file()
if phase=="test":assert (scratch/"ARTIFACT_PASS").is_file()
def check(cmd,timeout=10):return subprocess.check_output(cmd,text=True,timeout=timeout)
p=subprocess.run(["/usr/bin/ps","-u","994","-o","pid="],capture_output=True,text=True,timeout=5)
if p.stdout.strip():raise RuntimeError("BLOCK_DEDICATED_UID_ACTIVE "+p.stdout.strip())
active=check(["/usr/bin/systemctl","list-units","--type=service","--state=activating,running","--no-legend","jarvis-m0*.service","--no-pager"])
if active.strip():raise RuntimeError("BLOCK_ACTIVE_OTHER_UNIT "+active.strip())
ips=[]
if phase=="deps":
 ips=sorted({x[4][0] for x in socket.getaddrinfo("registry.npmjs.org",443,socket.AF_INET,socket.SOCK_STREAM)})
 assert ips and all(ipaddress.ip_address(x).is_global for x in ips)
print("REGISTRY_IP_COUNT",len(ips),flush=True)
base=pathlib.Path(tempfile.mkdtemp(prefix="jarvis-m05-"+phase+"-",dir="/run"));base.chmod(0o755)
unit="jarvis-m05-"+phase+"-"+base.name.rsplit("-",1)[-1]+".service"
root=base/"root";root.mkdir(mode=0o755)
for p in ("usr/bin","usr/lib","usr/share","etc/ssl/certs","dev","proc","sys","run","tmp","fixture","scratch"):(root/p).mkdir(parents=True,mode=0o755,exist_ok=True)
(root/"lib").symlink_to("usr/lib");(root/"bin").symlink_to("usr/bin")
(root/"etc/passwd").write_text("root:x:0:0:root:/root:/usr/bin/false\njarvis-qual:x:994:987:synthetic:/scratch/home:/usr/bin/false\n")
(root/"etc/group").write_text("root:x:0:\njarvis-qual:x:987:\n")
(root/"etc/hosts").write_text("127.0.0.1 localhost\n"+"\n".join(x+" registry.npmjs.org" for x in ips)+"\n")
(root/"etc/nsswitch.conf").write_text("hosts: files\npasswd: files\ngroup: files\n")
(root/"etc/resolv.conf").write_text("options attempts:1 timeout:1\n")
(root/"fixture/runner.py").write_text("import os,sys,pathlib,subprocess,time\nroot=pathlib.Path(\"/scratch\")\nphase=os.environ[\"M05_PHASE\"]\nassert phase in (\"deps\",\"build\",\"test\")\nassert (os.getuid(),os.getgid(),os.getgroups())==(994,987,[987])\nstatus=dict(x.split(\":\",1) for x in pathlib.Path(\"/proc/self/status\").read_text().splitlines() if \":\" in x)\nassert status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0\nassert not pathlib.Path(\"/var/lib/jarvis-qual\").exists()\nassert not pathlib.Path(\"/home/user\").exists()\nassert (root/\"STAGE_PASS\").read_text().strip()==\"PASS_M05_ARM_NATIVE_TOOLCHAIN_PATCHED_SOURCE\"\nruntime=pathlib.Path(os.environ[\"XDG_RUNTIME_DIR\"])\nassert runtime.is_dir() and runtime.stat().st_uid==994 and runtime.stat().st_mode&0o777==0o700\ncgp=pathlib.Path(\"/sys/fs/cgroup\")/next(x.split(\"::\",1)[1].lstrip(\"/\") for x in pathlib.Path(\"/proc/self/cgroup\").read_text().splitlines() if x.startswith(\"0::\"))\nfor n,v in [(\"memory.max\",\"3221225472\" if phase==\"deps\" else \"4294967296\"),(\"memory.swap.max\",\"0\"),(\"pids.max\",\"96\")]:\n actual=(cgp/n).read_text().strip();print(\"CGROUP\",n,actual,flush=True);assert actual==v\nif phase!=\"deps\":\n assert {l.split(\":\",1)[0].strip() for l in pathlib.Path(\"/proc/self/net/dev\").read_text().splitlines() if \":\" in l}=={\"lo\"}\n assert (root/\"DEPS_PASS\").read_text().strip()==\"PASS_M05_NATIVE_DEPS_ONLY\"\nenv=dict(os.environ)\nnode=str(root/\"node/bin/node\");src=root/\"src\";script=src/\"apps/desktop/scripts/build-webapp.mjs\"\ndef source_hash():\n return subprocess.check_output([node,\"--input-type=module\",\"-e\",\"import {sourceHash} from './scripts/build/freshness.mjs'; console.log(sourceHash(process.cwd(),'webapp'))\"],cwd=src,env=env,text=True,timeout=20).strip()\nprobe=source_hash()\nprint(\"SOURCE_HASH_BEFORE\",probe,flush=True)\nsaved=root/\"sourceHash.txt\"\nif saved.exists():assert saved.read_text().strip()==probe\nelse:saved.write_text(probe+\"\\n\")\nif phase==\"test\":\n import hashlib\n assert (root/\"ARTIFACT_PASS\").read_text().strip()==\"PASS_M05_NATIVE_RENDERER_ARTIFACT\"\n ws=src/\".build/webapp-workspace\"\n def blob(p):\n  b=p.read_bytes()\n  return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\n assert blob(ws/\"scripts/vitest-worker-slots.mjs\")==\"ea42a1a3611b5113f7d9138a7c8d5652605605b7\"\n assert blob(ws/\"apps/desktop/src/app/chat/index.tsx\")==\"4a0f70ceabe693a3181643c594d12cc9d3ff994d\"\n assert blob(ws/\"apps/desktop/src/app/chat/runtime-backfill.test.tsx\")==\"214b2525012be5547284536d551f05f3594c5280\"\n desktop=ws/\"apps/desktop\"\n t=time.monotonic()\n r=subprocess.run([node,str(desktop/\"node_modules/vitest/vitest.mjs\"),\"run\",\"--project\",\"ui\",\"--maxWorkers=1\",\"src/app/chat/runtime-backfill.test.tsx\"],cwd=desktop,env=env,stdin=subprocess.DEVNULL)\n print(\"NATIVE_TEST_EXIT\",r.returncode,\"SECONDS\",round(time.monotonic()-t,3),flush=True)\n if r.returncode==0:\n  (root/\"TEST_PASS\").write_text(\"PASS_M05_NATIVE_PAGING_TEST\\n\")\n  print(\"PASS_M05_NATIVE_PAGING_TEST\",flush=True)\n sys.exit(r.returncode)\nt=time.monotonic()\nr=subprocess.run([node,str(script),\"--deps-only\" if phase==\"deps\" else \"--no-install\"],cwd=src,env=env,stdin=subprocess.DEVNULL)\nprint(phase.upper()+\"_EXIT\",r.returncode,\"SECONDS\",round(time.monotonic()-t,3),flush=True)\nif r.returncode:sys.exit(r.returncode)\nassert source_hash()==probe\nif phase==\"deps\":\n (root/\"DEPS_PASS\").write_text(\"PASS_M05_NATIVE_DEPS_ONLY\\n\")\n print(\"PASS_M05_NATIVE_DEPS_ONLY\",flush=True)\nelse:\n import json,hashlib\n out=src/\"apps/desktop/dist-webapp\"; receipt=out/\"hermes-build.json\"\n assert (out/\"index.html\").is_file() and receipt.is_file() and not (out/\".hermes-stale\").exists()\n r=json.loads(receipt.read_bytes())\n print(\"RENDERER_RECEIPT\",json.dumps(r,sort_keys=True),flush=True)\n print(\"RECEIPT_SHA256\",hashlib.sha256(receipt.read_bytes()).hexdigest(),flush=True)\n assert r[\"inputs\"][\"sourceHash\"]==probe\n subprocess.run([node,\"--input-type=module\",\"-e\",\"import {outputIntact} from './scripts/build/freshness.mjs'; if (!outputIntact('./apps/desktop/dist-webapp','webapp')) process.exit(1); console.log('PASS_NATIVE_OUTPUT_INTACT')\"],cwd=src,env=env,check=True,timeout=30)\n (root/\"BUILD_PASS\").write_text(\"PASS_M05_NATIVE_RENDERER_BUILD\\n\")\n print(\"PASS_M05_NATIVE_RENDERER_BUILD\",flush=True)\n")
logpath=scratch/(unit.removesuffix(".service")+".log")
fd=os.open(str(logpath),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o640)
os.fchown(fd,994,987)
log=os.fdopen(fd,"w",buffering=1)
props={"User":"994","Group":"987","RootDirectory":str(root),"WorkingDirectory":"/scratch/src","MountAPIVFS":"yes","BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share /etc/ssl/certs:/etc/ssl/certs","BindPaths":str(scratch)+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes","ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict","ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes","NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"","RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes","RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6","IPAccounting":"yes","MemoryMax":"3G" if phase=="deps" else "4G","MemorySwapMax":"0","CPUQuota":"100%","TasksMax":"96","Nice":"15","LimitNOFILE":"1024","LimitCORE":"0","LimitFSIZE":"256M","RuntimeMaxSec":"90s" if phase=="test" else "240s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"}
if phase=="deps":
 props.update({"IPAddressDeny":"any","IPAddressAllow":" ".join(x+"/32" for x in ips)})
else:props["PrivateNetwork"]="yes"
env={"HOME":"/scratch/home","TMPDIR":"/scratch/tmp","XDG_RUNTIME_DIR":"/scratch/tmp","PATH":"/scratch/node/bin:/scratch/pnpm:/usr/bin:/bin","LD_LIBRARY_PATH":"/scratch/compat/usr/lib/aarch64-linux-gnu","LANG":"C","CI":"1","XDG_CONFIG_HOME":"/scratch/home/config","XDG_CACHE_HOME":"/scratch/home/cache","XDG_DATA_HOME":"/scratch/home/data","XDG_STATE_HOME":"/scratch/home/state","GIT_CONFIG_NOSYSTEM":"1","GIT_TERMINAL_PROMPT":"0","pnpm_config_registry":"https://registry.npmjs.org/","pnpm_config_store_dir":"/scratch/pnpm-store","pnpm_config_cache_dir":"/scratch/pnpm-cache","pnpm_config_state_dir":"/scratch/pnpm-state","pnpm_config_ignore_scripts":"true","pnpm_config_fetch_retries":"0","pnpm_config_network_concurrency":"4","pnpm_config_child_concurrency":"1","pnpm_config_verify_store_integrity":"true","NODE_OPTIONS":"--max-old-space-size=2048" if phase=="deps" else "--max-old-space-size=3072","UV_THREADPOOL_SIZE":"2","ELECTRON_SKIP_BINARY_DOWNLOAD":"1","SSL_CERT_FILE":"/etc/ssl/certs/ca-certificates.crt","NODE_EXTRA_CA_CERTS":"/etc/ssl/certs/ca-certificates.crt","M05_PHASE":phase}
args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]+["--property="+k+"="+v for k,v in props.items()]+["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/runner.py"]
print("M05_UNIT",unit,"LOG",logpath,flush=True);log.write("UNIT "+unit+"\n")
proc=None;rc=70;stop_reason="";peak=0;netpeak=0;minmem=10**12
def stop(sig=None,frame=None):raise InterruptedError("wrapper interrupted")
signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
try:
 proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
 start=time.monotonic()
 while proc.poll() is None:
  time.sleep(1)
  avail=int(next(x.split()[1] for x in pathlib.Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))
  minmem=min(minmem,avail)
  vals=check(["/usr/bin/systemctl","show",unit,"-p","IPIngressBytes","-p","MemoryCurrent","-p","ActiveState","-p","ControlGroup"])
  d=dict(x.split("=",1) for x in vals.splitlines() if "=" in x)
  if d.get("ActiveState") in ("active","activating"):
   n=d.get("IPIngressBytes","")
   if phase=="deps" and (not n.isdecimal() or int(n)>=2**63):stop_reason="BLOCK_IP_ACCOUNTING_UNAVAILABLE";break
   if n.isdecimal():netpeak=max(netpeak,int(n))
   m=d.get("MemoryCurrent","")
   if m.isdecimal():peak=max(peak,int(m))
   if phase=="deps" and netpeak>350000000:stop_reason="BLOCK_DOWNLOAD_CAP";break
   if avail<4500000:stop_reason="BLOCK_HOST_MEMORY_RESERVE";break
   if shutil.disk_usage(scratch).free<18000000*1024:stop_reason="BLOCK_DISK_RESERVE";break
   others=check(["/usr/bin/systemctl","list-units","--type=service","--state=activating,running","--no-legend","jarvis-m0*.service","--no-pager"])
   if any(x.strip() and unit not in x for x in others.splitlines()):stop_reason="BLOCK_CONCURRENT_JARVIS_UNIT";break
  if time.monotonic()-start>(105 if phase=="test" else 255):stop_reason="BLOCK_WALL_CAP";break
 if stop_reason:
  log.write(stop_reason+"\n");subprocess.run(["/usr/bin/systemctl","stop",unit],timeout=12,check=False)
 rc=proc.wait(timeout=15)
 print("M05_TERMINAL",phase,rc,stop_reason,"network_peak",netpeak,"memory_peak",peak,"min_host_KiB",minmem,flush=True)
 log.write("TERMINAL "+repr((rc,stop_reason,netpeak,peak,minmem))+"\n")
except Exception as e:
 print("BLOCK_M05_WRAPPER",type(e).__name__,str(e),flush=True);log.write("WRAPPER_ERROR "+repr(e)+"\n")
finally:
 state=subprocess.run(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"],capture_output=True,text=True,timeout=10).stdout
 if any("ActiveState="+x in state for x in ("active","activating","deactivating")):
  subprocess.run(["/usr/bin/systemctl","stop",unit],timeout=12,check=False)
  state=subprocess.run(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"],capture_output=True,text=True,timeout=10).stdout
 print("UNIT_AFTER",state.strip(),flush=True);log.write("UNIT_AFTER "+state)
 if "ActiveState=inactive" in state and "SubState=dead" in state:
  shutil.rmtree(base);log.write("PASS_OWN_TRANSIENT_CLEANUP\n");print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
 log.close()
sys.exit(rc if not stop_reason else 71)
