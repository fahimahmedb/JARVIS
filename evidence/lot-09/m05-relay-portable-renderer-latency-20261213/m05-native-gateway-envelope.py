PROBE="import os,sys,stat,hashlib,json,pathlib,socket,asyncio\nfrom html.parser import HTMLParser\nfrom urllib.parse import urlsplit\nP=pathlib.Path\nassert (os.getuid(),os.getgid(),os.getgroups())==(994,987,[987])\nstatus=dict(x.split(\":\",1) for x in P(\"/proc/self/status\").read_text().splitlines() if \":\" in x)\nassert status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0\nassert not P(\"/var/lib/jarvis-qual\").exists() and not P(\"/home/user\").exists()\nassert {l.split(\":\",1)[0].strip() for l in P(\"/proc/self/net/dev\").read_text().splitlines() if \":\" in l}=={\"lo\"}\nroot=P(\"/renderer\")\ndef sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()\nmanifest=P(\"/proof/renderer-manifest.json\")\nassert sha(manifest)==\"df91b8dbe253ae29e8aa754a05398cbe577c5df2173c7e52ebe7a96a6bc9d243\"\nentries=json.loads(manifest.read_bytes())\nactual={str(p.relative_to(root)) for p in root.rglob(\"*\") if p.is_file()}\nassert actual=={x[\"path\"] for x in entries} and len(entries)==1218\nfor item in entries:\n p=root/item[\"path\"]; s=p.lstat()\n assert stat.S_ISREG(s.st_mode) and s.st_uid==0 and s.st_gid==987 and not s.st_mode&0o222 and s.st_size==item[\"bytes\"] and sha(p)==item[\"sha256\"]\nassert sha(root/\"hermes-build.json\")==\"cd33f667e5e1ed91a2a584f8fc1a4e654c733a1193862ac6d12f0c4011f69fd4\"\nassert os.statvfs(root).f_flag & os.ST_RDONLY\nprint(\"PASS_RENDERER_BOUND_RO_1218\",flush=True)\nsys.path.insert(0,\"/input/source\")\nos.chdir(\"/scratch/home\")\nsource=P(\"/input/source/tests/gateway/fixtures/webapp_gated_sign_out_peer.py\")\nraw=source.read_bytes()\nassert hashlib.sha1((\"blob \"+str(len(raw))+\"\\0\").encode()+raw).hexdigest()==\"3263588669a6bdb8dbdaafc3593a1a2d2c7c7caa\"\ntext=raw.decode()\ndef replace_exact(old,new):\n global text\n assert text.count(old)==1,old\n text=text.replace(old,new,1)\nreplace_exact('    dist = home / \"dist-webapp\"\\n    dist.mkdir()\\n    (dist / \"index.html\").write_text(\"<!doctype html><html><body>WEBAPP_BUNDLE</body></html>\", encoding=\"utf-8\")\\n    hermes_cli.webapp.webapp_dist_dir = lambda _root: dist  # the built bundle, without a build',\n'    dist = Path(os.environ[\"HERMES_WEBAPP_DIST\"])\\n    assert hermes_cli.webapp.webapp_dist_dir(Path(\"/input/source\")) == dist\\n    assert (dist / \"index.html\").is_file()')\nreplace_exact('        report[\"before_sign_in\"] = _refusal(await browser.get(\"/api/sessions\"))',\n'        report[\"before_sign_in\"] = _refusal(await browser.get(\"/api/sessions\"))\\n        report[\"page_before\"] = _refusal(await browser.get(\"/\", follow_redirects=False))')\nreplace_exact('        report[\"me_before\"] = (await browser.get(\"/api/auth/me\")).status_code',\n'        report[\"me_before\"] = (await browser.get(\"/api/auth/me\")).status_code\\n        report[\"renderer_assets\"] = await verify_assets(browser)')\nclass Links(HTMLParser):\n def __init__(self):super().__init__();self.urls=set()\n def handle_starttag(self,tag,attrs):\n  d=dict(attrs);v=d.get(\"src\") if tag==\"script\" else d.get(\"href\") if tag==\"link\" and d.get(\"rel\") in (\"stylesheet\",\"modulepreload\") else None\n  if v:self.urls.add(v)\nasync def verify_assets(browser):\n r=await browser.get(\"/\",follow_redirects=False)\n assert r.status_code==200\n parser=Links();parser.feed(r.text)\n expected=Links();expected.feed((root/\"index.html\").read_text())\n assert expected.urls and expected.urls<=parser.urls\n result=[]\n for url in sorted(expected.urls):\n  u=urlsplit(url)\n  assert not u.scheme and not u.netloc and not u.query and not u.fragment\n  p=(root/u.path.lstrip(\"/\")).resolve()\n  assert p.is_relative_to(root) and p.is_file()\n  response=await browser.get(\"/\"+str(p.relative_to(root)))\n  assert response.status_code==200 and hashlib.sha256(response.content).hexdigest()==sha(p)\n  result.append({\"path\":str(p.relative_to(root)),\"sha256\":sha(p),\"bytes\":len(response.content)})\n assert any(x[\"path\"].endswith(\".js\") for x in result)\n assert any(x[\"path\"].endswith(\".css\") for x in result)\n return result\n# Reuse only the exact RPC helper; its unrelated test-module imports require pytest.\nimport ast\nhelper=P(\"/input/source/tests/gateway/fixtures/local_recovery_probe.py\").read_bytes()\nassert hashlib.sha1((\"blob \"+str(len(helper))+\"\\0\").encode()+helper).hexdigest()==\"ddda02072f142e5fb13aa286ee6a3cac78acc233\"\nnodes=[x for x in ast.parse(helper).body if isinstance(x,ast.AsyncFunctionDef) and x.name==\"rpc\"]\nassert len(nodes)==1\nrpc_ns={\"asyncio\":asyncio,\"json\":json}\nexec(compile(ast.Module(body=nodes,type_ignores=[]),\"<exact upstream rpc>\",\"exec\"),rpc_ns)\nreplace_exact('    from tests.gateway.fixtures.local_recovery_probe import rpc','    # exact upstream rpc helper injected, no pytest dependency')\nns={\"__name__\":\"m05_native_fixture\",\"verify_assets\":verify_assets,\"rpc\":rpc_ns[\"rpc\"]}\nexec(compile(text,str(source),\"exec\"),ns)\nwith socket.socket() as sock:\n sock.bind((\"127.0.0.1\",0));port=sock.getsockname()[1]\nr=asyncio.run(ns[\"probe\"](port))\nassert r[\"gate_engaged\"] and r[\"surface\"]==\"webapp\"\nassert r[\"before_sign_in\"][0]==401 and r[\"page_before\"][0] in (302,303,307)\nfor key in (\"sign_in_status\",\"sessions_before\",\"me_before\",\"sign_in_again_status\",\"sessions_after_sign_in_again\"):assert r[key]==200,key\nfor key in (\"terminal_open\",\"chat_open\",\"sign_out_ok\",\"native_answers\"):assert r[key] is True,key\nassert r[\"chat_close\"]==4401 and r[\"terminal_close\"]==4401\nfor key in (\"sessions_after\",\"me_after\",\"terminal_ticket_after\",\"replayed_cookies_after\",\"stolen_access_token_after\",\"stolen_refresh_token_after\"):assert r[key][0]==401,key\nassert r[\"page_after\"][0] in (302,303,307) and r[\"old_terminal_ticket_after\"]==403\nwith socket.socket() as sock:\n sock.settimeout(1);assert sock.connect_ex((\"127.0.0.1\",port))!=0\n# No credentials, full status object or response bodies leave the fixture.\nsafe={k:v for k,v in r.items() if k not in (\"status\",\"sign_out_result\",\"api_origin\")}\nsafe[\"listener_closed\"]=True\nP(\"/scratch/receipt.json\").write_text(json.dumps(safe,sort_keys=True))\nprint(\"PASS_SCOPE_M05_NATIVE_GATEWAY_RENDERER_AUTH_REVOCATION_DEV_ONLY\",flush=True)\n"
"""M05: native gateway on private loopback only, synthetic state, read-only renderer."""
import os,sys,pathlib,tempfile,subprocess,shutil,time,hashlib,signal,json
P=pathlib.Path
assert os.geteuid()==0
base=P("/var/lib/jarvis-qual")
sealed=base/"m05-renderer-20261213-727cba566720"
src=base/"hermes-source"
prior=base/"pm-qual-20261213-sentinel-2a9892cf"
app=base/"app-qual-20261213-0152-r4/app"
for p in (sealed,src,prior/"store",app):assert p.resolve()==p and p.is_dir()
assert hashlib.sha256((sealed/"proof/seal.json").read_bytes()).hexdigest()=="350b81ff152b066ad6368c033f7a7d5c72b1fe7e04416674dce32dd1dd17c236"
def check(cmd):return subprocess.check_output(cmd,text=True,timeout=10)
assert not subprocess.run(["/usr/bin/ps","-u","994","-o","pid="],capture_output=True,text=True,timeout=5).stdout.strip(),"BLOCK_UID_ACTIVE"
assert not check(["/usr/bin/systemctl","list-units","--type=service","--state=activating,running","--no-legend","jarvis-m0*.service","--no-pager"]).strip(),"BLOCK_UNIT_ACTIVE"
assert shutil.disk_usage(base).free>=21110063104,"BLOCK_DISK_RESERVE"
temp=P(tempfile.mkdtemp(prefix="jarvis-m05-gateway-",dir="/run"));temp.chmod(0o755)
unit=temp.name+".service";root=temp/"root";scratch=temp/"scratch"
for p in ("usr/bin","usr/lib","usr/share","dev","proc","sys","run","tmp","etc","fixture","scratch","renderer","proof","input/source"):(root/p).mkdir(parents=True,mode=0o755,exist_ok=True)
(root/"lib").symlink_to("usr/lib");(root/"bin").symlink_to("usr/bin")
(root/"etc/passwd").write_text("root:x:0:0:root:/root:/usr/bin/false\njarvis-qual:x:994:987:synthetic:/scratch/home:/usr/bin/false\n")
(root/"etc/group").write_text("root:x:0:\njarvis-qual:x:987:\n")
(root/"etc/hosts").write_text("127.0.0.1 localhost\n")
(root/"etc/nsswitch.conf").write_text("hosts: files\npasswd: files\ngroup: files\n")
(root/"fixture/probe.py").write_text(PROBE)
for p in (scratch,*(scratch/x for x in ("home","state","tmp","app","store"))):
 p.mkdir(mode=0o700,exist_ok=True);os.chown(p,994,987)
ro=" ".join(("/usr/bin:/usr/bin","/usr/lib:/usr/lib","/usr/share:/usr/share",str(src)+":/input/source",str(prior/"store")+":/scratch/store",str(app)+":/scratch/app",str(sealed/"dist-webapp")+":/renderer",str(sealed/"proof")+":/proof"))
props={"User":"994","Group":"987","RootDirectory":str(root),"WorkingDirectory":"/scratch/home","MountAPIVFS":"yes","BindReadOnlyPaths":ro,"BindPaths":str(scratch)+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch","PrivateNetwork":"yes","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes","ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict","ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes","NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"","RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes","RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6","IPAccounting":"yes","MemoryMax":"1G","MemorySwapMax":"0","CPUQuota":"50%","TasksMax":"96","Nice":"15","LimitNOFILE":"1024","LimitCORE":"0","LimitFSIZE":"64M","RuntimeMaxSec":"150s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"}
env={"HOME":"/scratch/home","HERMES_HOME":"/scratch/state","HERMES_WEBAPP_DIST":"/renderer","HERMES_RUNTIME_DIR":"/scratch/store","TMPDIR":"/scratch/tmp","XDG_RUNTIME_DIR":"/scratch/tmp","PATH":"/scratch/app/bin:/usr/bin:/bin","LANG":"C","UV_OFFLINE":"1","UV_NO_CONFIG":"1","HERMES_DISABLE_LAZY_INSTALLS":"1","GIT_CONFIG_NOSYSTEM":"1"}
args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]+["--property="+k+"="+v for k,v in props.items()]+["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/scratch/app/bin/python","-I","-B","-u","/fixture/probe.py"]
print("M05_GATEWAY_UNIT",unit,flush=True)
def stop(sig,frame):raise InterruptedError("wrapper interrupted")
signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
rc=70
try:
 with (temp/"run.log").open("w") as log:
  proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
  start=time.monotonic()
  while proc.poll() is None:
   time.sleep(1)
   available=int(next(x.split()[1] for x in P("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")))
   others=check(["/usr/bin/systemctl","list-units","--type=service","--state=activating,running","--no-legend","jarvis-m0*.service","--no-pager"])
   if available<4500000 or any(x.strip() and unit not in x for x in others.splitlines()) or time.monotonic()-start>165:
    print("BLOCK_RESOURCE_OR_CONCURRENT",flush=True);subprocess.run(["/usr/bin/systemctl","stop",unit],timeout=12);break
  rc=proc.wait(timeout=15)
 print("M05_GATEWAY_EXIT",rc,"SECONDS",round(time.monotonic()-start,3),flush=True)
 if rc==0:
  report=json.loads((scratch/"receipt.json").read_text());print("M05_GATEWAY_RECEIPT",json.dumps(report,sort_keys=True),flush=True)
 else:
  # bounded diagnostic, exclude credentials/token-bearing log lines
  lines=(temp/"run.log").read_text(errors="replace").splitlines()
  for l in lines[-24:]:
   if not any(k in l.lower() for k in ("password","token","secret","cookie","authorization","ticket")):print("DIAG",l[:500],flush=True)
finally:
 state=subprocess.run(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"],capture_output=True,text=True,timeout=10).stdout
 if any("ActiveState="+x in state for x in ("active","activating","deactivating")):
  subprocess.run(["/usr/bin/systemctl","stop",unit],timeout=12)
  state=subprocess.run(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"],capture_output=True,text=True,timeout=10).stdout
 print("UNIT_AFTER",state.strip(),flush=True)
 if "ActiveState=inactive" in state and "SubState=dead" in state:
  shutil.rmtree(temp);print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
sys.exit(rc)
