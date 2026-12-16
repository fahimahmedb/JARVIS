"""M05 DEV review candidate: tmpfs native consultation build; NOT ADMITTED OR EXECUTED.
M05 DEV-only reuse of the existing transient systemd isolation envelope.
No persistent service, no gateway, no model, no real projects. Root is used only
to construct/clean the temporary root and supervise the dedicated UID cgroup."""
import os,sys,pathlib,tempfile,subprocess,socket,time,shutil,signal,ipaddress,re,hashlib
# OWNER support candidate: sampled resource gates, not an atomic quota.
import stat
from dataclasses import dataclass
GIB=1024**3
ROOT_FLOOR=24156209421
MEM_FLOOR_KIB=4500000
TMPFS_CAP=7*GIB//4
PHASE_LIMIT={"deps":3*GIB,"build":4*GIB,"test":4*GIB}
TMPFS=pathlib.Path("/dev/shm")
PHASE_MARKER={"deps":("DEPS_PASS",b"PASS_M05_NATIVE_DEPS_ONLY\n"),"build":("BUILD_PASS",b"PASS_M05_NATIVE_RENDERER_BUILD\n"),"test":("TEST_PASS",b"PASS_M05_NATIVE_CONSULTATION_DOM_TEST\n")}

@dataclass(frozen=True)
class Sample:
 root_free_bytes:int
 tmpfs_total_bytes:int
 tmpfs_used_bytes:int
 tmpfs_available_bytes:int
 mem_available_kib:int
 mounts_verified:bool
 no_conflict:bool

def current_reasons(s):
 if not isinstance(s,Sample):return ("UNKNOWN_SAMPLE",)
 values=(s.root_free_bytes,s.tmpfs_total_bytes,s.tmpfs_used_bytes,s.tmpfs_available_bytes,s.mem_available_kib)
 if any(type(x) is not int or x<0 for x in values):return ("UNKNOWN_COUNTER",)
 if s.tmpfs_total_bytes<=0 or s.tmpfs_used_bytes>s.tmpfs_total_bytes or s.tmpfs_available_bytes>s.tmpfs_total_bytes-s.tmpfs_used_bytes:return ("INCONSISTENT_TMPFS_COUNTERS",)
 reasons=[]
 if s.mounts_verified is not True:reasons.append("UNVERIFIED_MOUNTS")
 if s.no_conflict is not True:reasons.append("CONFLICT_OR_UNKNOWN")
 if s.root_free_bytes<ROOT_FLOOR:reasons.append("ROOT_RESERVE")
 if s.mem_available_kib<MEM_FLOOR_KIB:reasons.append("HOST_MEMORY_RESERVE")
 if s.tmpfs_used_bytes>TMPFS_CAP:reasons.append("TMPFS_GLOBAL_CAP")
 return tuple(reasons)

def preflight(phase,s):
 if type(phase) is not str or phase not in PHASE_LIMIT:return ("UNKNOWN_PHASE",)
 reasons=current_reasons(s)
 if reasons:return reasons
 growth=TMPFS_CAP-s.tmpfs_used_bytes
 if s.tmpfs_available_bytes<growth:reasons+=("INSUFFICIENT_TMPFS_CAPACITY",)
 if s.mem_available_kib*1024<MEM_FLOOR_KIB*1024+PHASE_LIMIT[phase]+growth:reasons+=("INSUFFICIENT_CONSERVATIVE_HEADROOM",)
 return reasons

def terminal_reasons(s,*,returncode,stop_reason,phase_marker_verified,unit_quiescent,transient_cleanup_verified):
 reasons=current_reasons(s)
 if type(returncode) is not int or returncode!=0:reasons+=("CHILD_NONZERO_OR_UNKNOWN",)
 if type(stop_reason) is not str or stop_reason!="":reasons+=("STOP_OR_UNKNOWN",)
 if phase_marker_verified is not True:reasons+=("PHASE_MARKER_UNVERIFIED",)
 if unit_quiescent is not True:reasons+=("UNIT_QUIESCENCE_UNVERIFIED",)
 if transient_cleanup_verified is not True:reasons+=("TRANSIENT_CLEANUP_UNVERIFIED",)
 return reasons

def mount_record_ok(text):
 matches=[]
 for line in text.splitlines():
  left,sep,right=line.partition(" - ")
  fields=left.split(); after=right.split()
  if len(fields)>5 and fields[4]=="/dev/shm":
   if not sep or len(after)<3:return False
   matches.append((fields,after))
 if len(matches)!=1:return False
 fields,after=matches[0]; opts=set(fields[5].split(",")); super_opts=set(after[2].split(","))
 return fields[3]=="/" and after[0]=="tmpfs" and {"rw","nosuid","nodev"}<=opts and "noexec" not in opts|super_opts

def scratch_mounts_verified(scratch):
 try:
  parent=scratch.parent
  if parent.parent!=TMPFS or not re.fullmatch(r"jarvis-m05-build-[A-Za-z0-9_]+",parent.name) or not re.fullmatch(r"m05-build-[0-9]{8}-[a-z0-9_]+",scratch.name):return False
  if not (TMPFS.resolve()==TMPFS and parent.resolve()==parent and scratch.resolve()==scratch):return False
  ps=parent.lstat(); ss=scratch.lstat(); ts=TMPFS.stat()
  if not (stat.S_ISDIR(ps.st_mode) and ps.st_uid==0 and stat.S_IMODE(ps.st_mode)==0o700 and stat.S_ISDIR(ss.st_mode) and (ss.st_uid,ss.st_gid)==(994,987) and stat.S_IMODE(ss.st_mode)==0o700):return False
  if not (ss.st_dev==ps.st_dev==ts.st_dev and ts.st_dev!=pathlib.Path("/").stat().st_dev):return False
  return mount_record_ok(pathlib.Path("/proc/self/mountinfo").read_text())
 except (OSError,ValueError,RuntimeError):return False

def take_sample(scratch,no_conflict):
 r=os.statvfs("/"); t=os.statvfs(TMPFS)
 rows=[x.split() for x in pathlib.Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemAvailable:")]
 if len(rows)!=1 or len(rows[0])!=3 or rows[0][2]!="kB" or not rows[0][1].isdecimal():raise RuntimeError("UNKNOWN_MEMAVAILABLE")
 return Sample(r.f_bavail*r.f_frsize,t.f_blocks*t.f_frsize,(t.f_blocks-t.f_bfree)*t.f_frsize,t.f_bavail*t.f_frsize,int(rows[0][1]),scratch_mounts_verified(scratch),no_conflict)

def marker_verified(scratch,phase):
 name,expected=PHASE_MARKER[phase]
 try:
  fd=os.open(scratch/name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
  with os.fdopen(fd,"rb") as f:
   st=os.fstat(f.fileno())
   return stat.S_ISREG(st.st_mode) and st.st_uid==994 and st.st_gid==987 and f.read(len(expected)+1)==expected
 except OSError:return False

import json, re, subprocess, time

RESOURCE_MESSAGE_ID = 'ae8f7b866b0347b9af31fe1c80b127c0'
INGRESS_CAP = 350000000
STAGE_MARKER_BYTES = b"PASS_M05_ARM_NATIVE_TOOLCHAIN_PATCHED_SOURCE\n"
STAGE_BODY_EXPECTED = 56942892
STAGE_INGRESS_CAP = 95000000
STAGE_RECEIPT_FIELDS = frozenset(("unit", "invocation", "boot", "sourceHash", "ingress", "body_expected", "stage_log_sha256"))
ACCOUNT_FIELDS = 'MESSAGE_ID,UNIT,INVOCATION_ID,IP_METRIC_INGRESS_BYTES,_BOOT_ID,_PID,_UID'


def accounting_id(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{32}', value) is not None and value != '0'*32


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError('DUPLICATE_FIELD')
        obj[key] = value
    return obj


def counter(value):
    if not isinstance(value, str) or re.fullmatch(r'[0-9]{1,20}', value) is None:
        raise ValueError('INVALID_COUNTER')
    n = int(value)
    if n >= 2**63:
        raise ValueError('INVALID_COUNTER')
    return n


def final_ingress(text, unit, invocation, boot, since_us, sampled):
    if not accounting_id(invocation) or not accounting_id(boot):
        raise ValueError('UNVERIFIED_INVOCATION_OR_BOOT')
    if type(since_us) is not int or since_us < 0 or type(sampled) is not int or sampled < 0:
        raise ValueError('INVALID_OBSERVATION')
    lines = text.splitlines()
    if len(lines) != 1:
        raise ValueError('MISSING_OR_MULTIPLE_FINAL_RECORDS')
    obj = json.loads(lines[0], object_pairs_hook=unique_object)
    if not isinstance(obj, dict):
        raise ValueError('INVALID_RECORD')
    expected = {'MESSAGE_ID':RESOURCE_MESSAGE_ID, 'UNIT':unit, 'INVOCATION_ID':invocation, '_BOOT_ID':boot, '_PID':'1', '_UID':'0'}
    if any(obj.get(k) != v for k,v in expected.items()):
        raise ValueError('UNTRUSTED_OR_WRONG_RECORD')
    if counter(obj.get('__MONOTONIC_TIMESTAMP')) < since_us:
        raise ValueError('STALE_RECORD')
    total = counter(obj.get('IP_METRIC_INGRESS_BYTES'))
    if total < sampled:
        raise ValueError('COUNTER_REGRESSION')
    if total > INGRESS_CAP:
        raise ValueError('FINAL_DOWNLOAD_CAP')
    return total


def read_final_ingress(unit, invocation, boot, since_us, sampled):
    if not accounting_id(invocation) or not accounting_id(boot):
        raise ValueError('UNVERIFIED_INVOCATION_OR_BOOT')
    args = ['/usr/bin/journalctl','--no-pager','-n','2','-o','json','--output-fields='+ACCOUNT_FIELDS,'UNIT='+unit,'MESSAGE_ID='+RESOURCE_MESSAGE_ID,'INVOCATION_ID='+invocation,'_BOOT_ID='+boot,'_PID=1','_UID=0']
    for attempt in range(3):
        result = subprocess.run(args,capture_output=True,text=True,timeout=3,check=True)
        if result.stdout.strip():
            return final_ingress(result.stdout,unit,invocation,boot,since_us,sampled)
        if attempt != 2:
            time.sleep(0.25)
    raise ValueError('MISSING_OR_MULTIPLE_FINAL_RECORDS')

# Outer wrapper only: the existing root-owned private scratch parent is the seal boundary.
def acceptance_path(scratch, phase):
 return scratch.parent/(scratch.name+"."+phase+".accepted")

def acceptance_payload(scratch, phase):
 fd=os.open(scratch/"sourceHash.txt",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 with os.fdopen(fd,"rb") as f:
  st=os.fstat(f.fileno())
  if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or (st.st_uid,st.st_gid)!=(994,987) or stat.S_IMODE(st.st_mode)!=0o600:raise ValueError("SOURCE_HASH_NOT_TRUSTED")
  b=f.read(66)
  if len(b)!=st.st_size:raise ValueError("SOURCE_HASH_SIZE")
 if not re.fullmatch(rb"[0-9a-f]{64}\n",b):raise ValueError("SOURCE_HASH_INVALID")
 return phase.encode("ascii")+b"\n"+b

def phase_accepted(scratch, phase):
 try:
  expected=acceptance_payload(scratch,phase)
  fd=os.open(acceptance_path(scratch,phase),os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
  with os.fdopen(fd,"rb") as f:
   s=os.fstat(f.fileno())
   return stat.S_ISREG(s.st_mode) and s.st_uid==0 and stat.S_IMODE(s.st_mode)==0o600 and f.read(len(expected)+1)==expected
 except (OSError,ValueError):return False

def publish_acceptance(scratch, phase, returncode, reasons, expected_source_hash):
 if type(returncode) is not int or returncode!=0 or reasons!=():return False
 if not isinstance(expected_source_hash,str) or re.fullmatch(r"[0-9a-f]{64}",expected_source_hash) is None:return False
 expected=acceptance_payload(scratch,phase)
 if expected!=phase.encode("ascii")+b"\n"+expected_source_hash.encode("ascii")+b"\n":return False
 fd=os.open(acceptance_path(scratch,phase),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
 with os.fdopen(fd,"wb") as f:f.write(expected)
 return phase_accepted(scratch,phase)


def stage_pass_verified(scratch):
    """Accept only the root-sealed staging receipt and its exact terminal log."""
    def read_owned(path, owner, group, mode, limit):
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if (not stat.S_ISREG(st.st_mode) or st.st_nlink != 1
                    or (st.st_uid, st.st_gid) != (owner, group)
                    or stat.S_IMODE(st.st_mode) != mode):
                raise ValueError("UNTRUSTED_STAGE_FILE")
            raw = f.read(limit + 1)
            if len(raw) > limit or len(raw) != st.st_size:
                raise ValueError("UNTRUSTED_STAGE_FILE_SIZE")
            return raw

    try:
        parent = scratch.parent
        ps = parent.lstat()
        ss = scratch.lstat()
        if (not stat.S_ISDIR(ps.st_mode) or (ps.st_uid, ps.st_gid) != (0, 0)
                or stat.S_IMODE(ps.st_mode) != 0o700 or parent.resolve() != parent
                or not stat.S_ISDIR(ss.st_mode) or (ss.st_uid, ss.st_gid) != (994, 987)
                or stat.S_IMODE(ss.st_mode) != 0o700 or scratch.resolve() != scratch):
            return False

        marker = read_owned(scratch / "STAGE_PASS", 0, 987, 0o440, 128)
        if marker != STAGE_MARKER_BYTES:
            return False

        source_hash = read_owned(scratch / "sourceHash.txt", 994, 987, 0o600, 66)
        if not re.fullmatch(rb"[0-9a-f]{64}\n", source_hash):
            return False

        raw = read_owned(parent / "stage.accepted.json", 0, 0, 0o600, 4096)
        receipt = json.loads(raw, object_pairs_hook=unique_object)
        if type(receipt) is not dict or set(receipt) != STAGE_RECEIPT_FIELDS:
            return False
        if receipt["sourceHash"] != source_hash[:-1].decode("ascii"):
            return False
        if (not isinstance(receipt["unit"], str)
                or re.fullmatch(r"jarvis-m05-stage-[A-Za-z0-9_]+\.service", receipt["unit"]) is None
                or not accounting_id(receipt["invocation"])
                or not accounting_id(receipt["boot"])):
            return False
        if type(receipt["body_expected"]) is not int or receipt["body_expected"] != STAGE_BODY_EXPECTED:
            return False
        if (type(receipt["ingress"]) is not int
                or not receipt["body_expected"] <= receipt["ingress"] <= STAGE_INGRESS_CAP):
            return False
        if (not isinstance(receipt["stage_log_sha256"], str)
                or re.fullmatch(r"[0-9a-f]{64}", receipt["stage_log_sha256"]) is None):
            return False

        stage_log = read_owned(parent / "stage.log", 0, 0, 0o600, 1024 * 1024)
        if hashlib.sha256(stage_log).hexdigest() != receipt["stage_log_sha256"]:
            return False
        lines = stage_log.splitlines()
        if (lines.count(b"PASS_M05_STAGE_CHILD_ONLY") != 1
                or sum(line.startswith(b"PASS_STAGE_ARCHIVES 56942892 ") for line in lines) != 1):
            return False
        return source_hash[:-1].decode("ascii")
    except (OSError, ValueError, TypeError, RuntimeError):
        return False

os.umask(0o022)
assert os.geteuid()==0
phase=sys.argv[1]
assert phase in ("deps","build","test")
scratch=pathlib.Path(sys.argv[2])
if not scratch_mounts_verified(scratch):raise RuntimeError("BLOCK_UNVERIFIED_PRIVATE_TMPFS_SCRATCH")
marker=scratch/PHASE_MARKER[phase][0]
if marker.exists() or marker.is_symlink() or acceptance_path(scratch,phase).exists() or acceptance_path(scratch,phase).is_symlink():raise RuntimeError("BLOCK_PREEXISTING_PHASE_MARKER")
stage_source_hash=stage_pass_verified(scratch)
if not stage_source_hash:raise RuntimeError("BLOCK_UNVERIFIED_STAGE_ACCEPTANCE")
assert not (scratch/{"deps":"DEPS_PASS","build":"ARTIFACT_PASS","test":"TEST_PASS"}[phase]).exists()
if phase!="deps":assert (scratch/"DEPS_PASS").is_file()
if phase=="test":assert (scratch/"ARTIFACT_PASS").is_file()
for prior in (("deps",) if phase=="build" else ("deps","build") if phase=="test" else ()):
 if not phase_accepted(scratch,prior) or not marker_verified(scratch,prior):raise RuntimeError("BLOCK_UNACCEPTED_PRIOR_PHASE "+prior)
def check(cmd,timeout=10):return subprocess.check_output(cmd,text=True,timeout=timeout)
def quiet_uid():
 p=subprocess.run(["/usr/bin/ps","-u","994","-o","pid="],capture_output=True,text=True,timeout=5)
 return p.returncode in (0,1) and not p.stderr.strip() and not p.stdout.strip()
def no_other_units(own=None):
 lines=check(["/usr/bin/systemctl","list-units","--type=service","--state=active,activating,deactivating","--plain","--no-legend","jarvis-m0*.service","--no-pager"]).splitlines()
 return all(not x.strip() or x.split()[0]==own for x in lines)
def admit_phase():
 reasons=preflight(phase,take_sample(scratch,quiet_uid() and no_other_units()))
 if reasons:raise RuntimeError("BLOCK_PREFLIGHT "+",".join(reasons))
admit_phase()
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
(root/"fixture/runner.py").write_text("import os,sys,pathlib,subprocess,time,json,hashlib,stat\nroot=pathlib.Path(\"/scratch\")\nphase=os.environ[\"M05_PHASE\"]\nassert phase in (\"deps\",\"build\",\"test\")\nassert (os.getuid(),os.getgid(),os.getgroups())==(994,987,[987])\nstatus=dict(x.split(\":\",1) for x in pathlib.Path(\"/proc/self/status\").read_text().splitlines() if \":\" in x)\nassert status[\"NoNewPrivs\"].strip()==\"1\" and int(status[\"CapEff\"].strip(),16)==0\nassert not pathlib.Path(\"/var/lib/jarvis-qual\").exists()\nassert not pathlib.Path(\"/home/user\").exists()\nstage_fd=os.open(root/\"STAGE_PASS\",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)\nwith os.fdopen(stage_fd,\"rb\") as stage_file:\n stage_stat=os.fstat(stage_file.fileno())\n assert stat.S_ISREG(stage_stat.st_mode) and stage_stat.st_nlink==1 and (stage_stat.st_uid,stage_stat.st_gid)==(0,987) and stat.S_IMODE(stage_stat.st_mode)==0o440\n assert stage_file.read(129)==b\"PASS_M05_ARM_NATIVE_TOOLCHAIN_PATCHED_SOURCE\\n\"\nruntime=pathlib.Path(os.environ[\"XDG_RUNTIME_DIR\"])\nassert runtime.is_dir() and runtime.stat().st_uid==994 and runtime.stat().st_mode&0o777==0o700\ncgp=pathlib.Path(\"/sys/fs/cgroup\")/next(x.split(\"::\",1)[1].lstrip(\"/\") for x in pathlib.Path(\"/proc/self/cgroup\").read_text().splitlines() if x.startswith(\"0::\"))\nfor n,v in [(\"memory.max\",\"3221225472\" if phase==\"deps\" else \"4294967296\"),(\"memory.swap.max\",\"0\"),(\"pids.max\",\"96\")]:\n actual=(cgp/n).read_text().strip();print(\"CGROUP\",n,actual,flush=True);assert actual==v\nif phase!=\"deps\":\n assert {l.split(\":\",1)[0].strip() for l in pathlib.Path(\"/proc/self/net/dev\").read_text().splitlines() if \":\" in l}=={\"lo\"}\n assert (root/\"DEPS_PASS\").read_text().strip()==\"PASS_M05_NATIVE_DEPS_ONLY\"\nenv=dict(os.environ)\nnode=str(root/\"node/bin/node\");src=root/\"src\";script=src/\"apps/desktop/scripts/build-webapp.mjs\"\ndef blob(p):\n b=p.read_bytes()\n return hashlib.sha1((\"blob \"+str(len(b))+\"\\0\").encode()+b).hexdigest()\npins={\n \"apps/desktop/src/entry.ts\":\"d0f0a4cffdccb901c4428f04d27945bd99b64cf7\",\n \"hermes_cli/web_server_dashboard.py\":\"a1ff84bd5dac4cdd3a1c7de9178140fd52d757b3\",\n \"apps/desktop/src/app/shell/m05-consultation-core.ts\":\"b98e569f635597d8f5cf5a63660de4f85ee58592\",\n \"apps/desktop/src/app/shell/m05-consultation-summary.ts\":\"3731b4306767f8c4592f65c8c0a6f54d77aedb56\",\n \"apps/desktop/src/app/shell/m05-consultation-view.tsx\":\"17f0ba74e647e8b2afe6842d79a1cf873f842272\",\n \"apps/desktop/src/app/shell/m05-consultation-view.test.tsx\":\"ba42e9ff78b43a5c8866006ee41455c157b3e5db\",\n \"apps/desktop/src/app/shell/m05-consultation-projection.fixture.json\":\"979100eaf07db4b9183ea510e83e01c0e26cbf1e\",\n \"apps/desktop/src/app/chat/index.tsx\":\"4a0f70ceabe693a3181643c594d12cc9d3ff994d\",\n \"apps/desktop/src/app/chat/runtime-backfill.test.tsx\":\"214b2525012be5547284536d551f05f3594c5280\",\n \"scripts/vitest-worker-slots.mjs\":\"ea42a1a3611b5113f7d9138a7c8d5652605605b7\",\n \"hermes_cli/dashboard_auth/routes.py\":\"309d84f4c723cc3a838b028af668f71062c55705\",\n \"hermes_cli/dashboard_auth/middleware.py\":\"d3178caf4a6073211e63bbca012712f6702227f9\",\n \"hermes_cli/web_server_surface.py\":\"9d16817952d0e4e95a19bdcda94690bb17d2fabe\",\n \"hermes_cli/dashboard_auth/cookies.py\":\"4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e\",\n \"hermes_cli/dashboard_auth/refresh_singleflight.py\":\"ce37a6c1e8ea20076f9f14876365174131f282b6\",\n \"hermes_cli/dashboard_auth/request_utils.py\":\"aa4085c9b64efb56fbdd04c62e28f38c44e7995c\",\n}\nfor rel,digest in pins.items():\n if blob(src/rel)!=digest:raise RuntimeError(\"BLOCK_SOURCE_PIN \"+rel)\nprint(\"PASS_M05_CONSULTATION_INPUT_PINS\",len(pins),flush=True)\n# Inner runner only: require all exact consultation cases, not a generic exit-zero.\nDOM_TITLES={\n \"renders the reported M04 summary, exact proof on demand and UNKNOWN on observed raw states\",\n \"clears immediately on refresh and does not restore an older response after 401\",\n \"clears on pagehide, rejects late data, and does not refetch after logout submission\",\n \"refuses to present inconsistent reported counts, even though transport returned 200\",\n \"preserves disclosure preference only for a continuous successful read of the same proof\",\n \"does not reopen changed decoded proof under identical advertised pins\",\n \"keeps reported summary but hides raw detail containing unrecognized evaluator-only fields\",\n \"keeps the summary but hides raw detail when a search has an unrecognized evaluator-only field\",\n \"keeps the summary but hides raw detail when a match has an unrecognized evaluator-only field\",\n \"consults without WebCrypto, but does not restore an earlier raw detail automatically\",\n \"distinguishes the browser network hint from actual source availability\",\n}\n\ndef dom_report_ok(report, expected_file):\n if not isinstance(report,dict) or report.get(\"success\") is not True:return False\n for key,value in ((\"numTotalTests\",len(DOM_TITLES)),(\"numPassedTests\",len(DOM_TITLES)),(\"numFailedTests\",0),(\"numPendingTests\",0),(\"numTodoTests\",0)):\n  if type(report.get(key)) is not int or report[key]!=value:return False\n files=report.get(\"testResults\")\n if not isinstance(files,list) or len(files)!=1 or not isinstance(files[0],dict):return False\n f=files[0]\n if f.get(\"name\")!=str(expected_file) or f.get(\"status\")!=\"passed\":return False\n cases=f.get(\"assertionResults\")\n if not isinstance(cases,list) or len(cases)!=len(DOM_TITLES):return False\n if not all(isinstance(x,dict) and x.get(\"status\")==\"passed\" and isinstance(x.get(\"title\"),str) for x in cases):return False\n return {x[\"title\"] for x in cases}==DOM_TITLES\nimport hashlib, os, stat\n\ndef mirror_test_helper(src, ws, expected):\n    rel = 'scripts/vitest-worker-slots.mjs'\n    source = src/rel\n    target = ws/rel\n    for folder in (src, src/'scripts', ws, ws/'scripts'):\n        if not stat.S_ISDIR(folder.lstat().st_mode):\n            raise ValueError('BLOCK_HELPER_PARENT')\n    def read_exact(path):\n        fd = os.open(path, os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)\n        with os.fdopen(fd, 'rb') as f:\n            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):\n                raise ValueError('BLOCK_HELPER_TYPE')\n            b = f.read(65537)\n        if len(b)>65536 or hashlib.sha1(('blob '+str(len(b))+'\\0').encode()+b).hexdigest()!=expected:\n            raise ValueError('BLOCK_HELPER_PIN')\n        return b\n    source_bytes = read_exact(source)\n    try:\n        read_exact(target)\n        return 'REUSE_PINNED_TEST_HELPER'\n    except FileNotFoundError:\n        pass\n    fd = os.open(target, os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW, 0o600)\n    with os.fdopen(fd, 'wb') as f:\n        f.write(source_bytes)\n    read_exact(target)\n    return 'PASS_STAGED_PINNED_TEST_HELPER'\n\ndef source_hash():\n return subprocess.check_output([node,\"--input-type=module\",\"-e\",\"import {sourceHash} from './scripts/build/freshness.mjs'; console.log(sourceHash(process.cwd(),'webapp'))\"],cwd=src,env=env,text=True,timeout=20).strip()\nprobe=source_hash()\nexpected_source_hash=os.environ[\"M05_EXPECTED_SOURCE_HASH\"]\nif probe!=expected_source_hash:raise RuntimeError(\"BLOCK_SOURCE_HASH_NOT_STAGE_ACCEPTED\")\nprint(\"SOURCE_HASH_BEFORE\",probe,flush=True)\nsource_fd=os.open(root/\"sourceHash.txt\",os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)\nwith os.fdopen(source_fd,\"rb\") as source_file:\n source_stat=os.fstat(source_file.fileno())\n assert stat.S_ISREG(source_stat.st_mode) and source_stat.st_nlink==1 and (source_stat.st_uid,source_stat.st_gid)==(994,987) and stat.S_IMODE(source_stat.st_mode)==0o600\n assert source_file.read(66)==(expected_source_hash+\"\\n\").encode()\n assert source_file.read(1)==b\"\"\nif phase==\"test\":\n assert (root/\"ARTIFACT_PASS\").read_text().strip()==\"PASS_M05_NATIVE_RENDERER_ARTIFACT\"\n ws=src/\".build/webapp-workspace\"\n print(mirror_test_helper(src,ws,pins[\"scripts/vitest-worker-slots.mjs\"]),flush=True)\n for rel,digest in pins.items():\n  if rel.startswith(\"apps/desktop/\") or rel==\"scripts/vitest-worker-slots.mjs\":\n   if blob(ws/rel)!=digest:raise RuntimeError(\"BLOCK_MIRROR_PIN \"+rel)\n desktop=ws/\"apps/desktop\"\n test_rel=\"src/app/shell/m05-consultation-view.test.tsx\"\n report=root/\"consultation-vitest.json\"\n if report.exists() or report.is_symlink():raise RuntimeError(\"BLOCK_STALE_DOM_REPORT\")\n t=time.monotonic()\n r=subprocess.run([node,str(desktop/\"node_modules/vitest/vitest.mjs\"),\"run\",\"--project\",\"ui\",\"--maxWorkers=1\",\"--reporter=json\",\"--outputFile=\"+str(report),test_rel],cwd=desktop,env=env,stdin=subprocess.DEVNULL)\n print(\"NATIVE_TEST_EXIT\",r.returncode,\"SECONDS\",round(time.monotonic()-t,3),flush=True)\n if r.returncode==0:\n  fd=os.open(report,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)\n  with os.fdopen(fd,\"rb\") as f:\n   if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):raise RuntimeError(\"BLOCK_DOM_REPORT_NOT_REGULAR\")\n   raw=f.read(1048577)\n  if len(raw)>1048576 or not dom_report_ok(json.loads(raw),desktop/test_rel):raise RuntimeError(\"BLOCK_DOM_REPORT_CASES\")\n  assert source_hash()==probe\n  print(\"DOM_REPORT_SHA256\",hashlib.sha256(raw).hexdigest(),flush=True)\n  (root/\"TEST_PASS\").write_text(\"PASS_M05_NATIVE_CONSULTATION_DOM_TEST\\n\")\n  print(\"PASS_M05_NATIVE_CONSULTATION_DOM_TEST 11/11\",flush=True)\n sys.exit(r.returncode)\nt=time.monotonic()\nr=subprocess.run([node,str(script),\"--deps-only\" if phase==\"deps\" else \"--no-install\"],cwd=src,env=env,stdin=subprocess.DEVNULL)\nprint(phase.upper()+\"_EXIT\",r.returncode,\"SECONDS\",round(time.monotonic()-t,3),flush=True)\nif r.returncode:sys.exit(r.returncode)\nassert source_hash()==probe\nif phase==\"deps\":\n (root/\"DEPS_PASS\").write_text(\"PASS_M05_NATIVE_DEPS_ONLY\\n\")\n print(\"PASS_M05_NATIVE_DEPS_ONLY\",flush=True)\nelse:\n import json,hashlib\n out=src/\"apps/desktop/dist-webapp\"; receipt=out/\"hermes-build.json\"\n assert (out/\"index.html\").is_file() and receipt.is_file() and not (out/\".hermes-stale\").exists()\n r=json.loads(receipt.read_bytes())\n print(\"RENDERER_RECEIPT\",json.dumps(r,sort_keys=True),flush=True)\n print(\"RECEIPT_SHA256\",hashlib.sha256(receipt.read_bytes()).hexdigest(),flush=True)\n assert r[\"inputs\"][\"sourceHash\"]==probe\n subprocess.run([node,\"--input-type=module\",\"-e\",\"import {outputIntact} from './scripts/build/freshness.mjs'; if (!outputIntact('./apps/desktop/dist-webapp','webapp')) process.exit(1); console.log('PASS_NATIVE_OUTPUT_INTACT')\"],cwd=src,env=env,check=True,timeout=30)\n (root/\"BUILD_PASS\").write_text(\"PASS_M05_NATIVE_RENDERER_BUILD\\n\")\n print(\"PASS_M05_NATIVE_RENDERER_BUILD\",flush=True)\n")
logpath=scratch/(unit.removesuffix(".service")+".log")
fd=os.open(str(logpath),os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o640)
os.fchown(fd,994,987)
log=os.fdopen(fd,"w",buffering=1)
props={"User":"994","Group":"987","RootDirectory":str(root),"WorkingDirectory":"/scratch/src","MountAPIVFS":"yes","BindReadOnlyPaths":"/usr/bin:/usr/bin /usr/lib:/usr/lib /usr/share:/usr/share /etc/ssl/certs:/etc/ssl/certs","BindPaths":str(scratch)+":/scratch","ReadOnlyPaths":"/","ReadWritePaths":"/scratch","PrivateIPC":"yes","PrivateDevices":"yes","PrivateMounts":"yes","ProtectProc":"invisible","ProcSubset":"pid","ProtectSystem":"strict","ProtectControlGroups":"yes","ProtectKernelTunables":"yes","ProtectKernelModules":"yes","NoNewPrivileges":"yes","CapabilityBoundingSet":"","AmbientCapabilities":"","RestrictNamespaces":"yes","RestrictSUIDSGID":"yes","LockPersonality":"yes","RestrictAddressFamilies":"AF_UNIX AF_INET AF_INET6","IPAccounting":"yes","MemoryMax":"3G" if phase=="deps" else "4G","MemorySwapMax":"0","CPUQuota":"100%","TasksMax":"96","Nice":"15","LimitNOFILE":"1024","LimitCORE":"0","LimitFSIZE":"256M","RuntimeMaxSec":"90s" if phase=="test" else "240s","TimeoutStartSec":"15s","TimeoutStopSec":"5s","KillMode":"control-group","UMask":"0077"}
if phase=="deps":
 props.update({"IPAddressDeny":"any","IPAddressAllow":" ".join(x+"/32" for x in ips)})
else:props["PrivateNetwork"]="yes"
env={"HOME":"/scratch/home","TMPDIR":"/scratch/tmp","XDG_RUNTIME_DIR":"/scratch/tmp","PATH":"/scratch/node/bin:/scratch/pnpm:/usr/bin:/bin","LD_LIBRARY_PATH":"/scratch/compat/usr/lib/aarch64-linux-gnu","LANG":"C","CI":"1","XDG_CONFIG_HOME":"/scratch/home/config","XDG_CACHE_HOME":"/scratch/home/cache","XDG_DATA_HOME":"/scratch/home/data","XDG_STATE_HOME":"/scratch/home/state","GIT_CONFIG_NOSYSTEM":"1","GIT_TERMINAL_PROMPT":"0","pnpm_config_registry":"https://registry.npmjs.org/","pnpm_config_store_dir":"/scratch/pnpm-store","pnpm_config_cache_dir":"/scratch/pnpm-cache","pnpm_config_state_dir":"/scratch/pnpm-state","pnpm_config_ignore_scripts":"true","pnpm_config_fetch_retries":"0","pnpm_config_network_concurrency":"4","pnpm_config_child_concurrency":"1","pnpm_config_verify_store_integrity":"true","NODE_OPTIONS":"--max-old-space-size=2048" if phase=="deps" else "--max-old-space-size=3072","UV_THREADPOOL_SIZE":"2","ELECTRON_SKIP_BINARY_DOWNLOAD":"1","SSL_CERT_FILE":"/etc/ssl/certs/ca-certificates.crt","NODE_EXTRA_CA_CERTS":"/etc/ssl/certs/ca-certificates.crt","M05_PHASE":phase,"M05_EXPECTED_SOURCE_HASH":stage_source_hash}
args=["/usr/bin/systemd-run","--unit="+unit,"--wait","--pipe","--collect","--service-type=exec"]+["--property="+k+"="+v for k,v in props.items()]+["/usr/bin/env","-i"]+[k+"="+v for k,v in env.items()]+["/usr/bin/python3","-I","-B","/fixture/runner.py"]
print("M05_UNIT",unit,"LOG",logpath,flush=True);log.write("UNIT "+unit+"\n")
proc=None;rc=70;stop_reason="";peak=0;netpeak=0;minmem=10**12
invocation="";boot="";start_us=-1;final_net=None
def stop(sig=None,frame=None):raise InterruptedError("wrapper interrupted")
signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop)
try:
 admit_phase()
 if phase=="deps":
  boot=pathlib.Path("/proc/sys/kernel/random/boot_id").read_text().strip().replace("-","")
  if not accounting_id(boot):raise RuntimeError("BLOCK_INVALID_BOOT_ID")
  start_us=time.monotonic_ns()//1000
 proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT)
 start=time.monotonic()
 while proc.poll() is None:
  time.sleep(1)
  if proc.poll() is not None:break
  sample=take_sample(scratch,no_other_units(unit))
  minmem=min(minmem,sample.mem_available_kib)
  reasons=current_reasons(sample)
  if reasons:stop_reason="BLOCK_RESOURCE_SAMPLE "+",".join(reasons);break
  vals=check(["/usr/bin/systemctl","show",unit,"-p","IPIngressBytes","-p","MemoryCurrent","-p","ActiveState","-p","ControlGroup","-p","InvocationID"])
  d=dict(x.split("=",1) for x in vals.splitlines() if "=" in x)
  if d.get("ActiveState") in ("active","activating"):
   if phase=="deps":
    seen=d.get("InvocationID","")
    if not accounting_id(seen) or (invocation and invocation!=seen):stop_reason="BLOCK_DEPS_INVOCATION_UNVERIFIED";break
    invocation=seen
   n=d.get("IPIngressBytes","")
   if phase=="deps" and (not n.isdecimal() or int(n)>=2**63):stop_reason="BLOCK_IP_ACCOUNTING_UNAVAILABLE";break
   if n.isdecimal():netpeak=max(netpeak,int(n))
   m=d.get("MemoryCurrent","")
   if m.isdecimal():peak=max(peak,int(m))
   if phase=="deps" and netpeak>350000000:stop_reason="BLOCK_DOWNLOAD_CAP";break
  if time.monotonic()-start>(105 if phase=="test" else 255):stop_reason="BLOCK_WALL_CAP";break
 if stop_reason:
  log.write(stop_reason+"\n");subprocess.run(["/usr/bin/systemctl","stop",unit],timeout=12,check=False)
 rc=proc.wait(timeout=15)
 print("M05_TERMINAL",phase,rc,stop_reason,"network_peak",netpeak,"memory_peak",peak,"min_host_KiB",minmem,flush=True)
 log.write("TERMINAL "+repr((rc,stop_reason,netpeak,peak,minmem))+"\n")
except Exception as e:
 stop_reason="BLOCK_M05_WRAPPER"
 print("BLOCK_M05_WRAPPER",type(e).__name__,str(e),flush=True);log.write("WRAPPER_ERROR "+repr(e)+"\n")
finally:
 def read_unit_state():
  r=subprocess.run(["/usr/bin/systemctl","show",unit,"-p","LoadState","-p","ActiveState","-p","SubState"],capture_output=True,text=True,timeout=10)
  d=dict(x.split("=",1) for x in r.stdout.splitlines() if "=" in x)
  return r,d
 r,state=read_unit_state()
 if state.get("ActiveState") in ("active","activating","deactivating"):
  subprocess.run(["/usr/bin/systemctl","stop",unit],timeout=12,check=False)
  r,state=read_unit_state()
 print("UNIT_AFTER",r.stdout.strip(),flush=True);log.write("UNIT_AFTER "+r.stdout)
 unit_quiescent=(r.returncode==0 and state.get("ActiveState")=="inactive" and state.get("SubState")=="dead" and quiet_uid())
 cleaned=False
 if unit_quiescent:
  shutil.rmtree(base);cleaned=not base.exists() and not base.is_symlink()
  if cleaned:log.write("PASS_OWN_TRANSIENT_CLEANUP\n");print("PASS_OWN_TRANSIENT_CLEANUP",flush=True)
 if phase=="deps" and rc==0 and not stop_reason and unit_quiescent:
  try:
   final_net=read_final_ingress(unit,invocation,boot,start_us,netpeak)
   print("FINAL_DEPS_INGRESS",final_net,"INVOCATION",invocation,"BOOT",boot,flush=True)
   log.write("FINAL_DEPS_INGRESS "+repr((final_net,invocation,boot,start_us,netpeak))+"\n")
  except (ValueError,OSError,subprocess.SubprocessError) as e:
   stop_reason="BLOCK_DEPS_FINAL_INGRESS_UNVERIFIED"
   log.write(stop_reason+" "+type(e).__name__+" "+str(e)+"\n")
   print(stop_reason,type(e).__name__,str(e),flush=True)
 post=take_sample(scratch,quiet_uid() and no_other_units())
 reasons=terminal_reasons(post,returncode=rc,stop_reason=stop_reason,phase_marker_verified=marker_verified(scratch,phase),unit_quiescent=unit_quiescent,transient_cleanup_verified=cleaned)
 print("RESOURCE_TERMINAL",post,"REASONS",reasons,flush=True);log.write("RESOURCE_TERMINAL "+repr((post,reasons))+"\n")
 if reasons:rc=71
 log.close()
if rc==0 and not stop_reason:
 if not publish_acceptance(scratch,phase,rc,reasons,stage_source_hash):sys.exit(71)
 print("PASS_M05_PHASE_ACCEPTED",phase,flush=True)
sys.exit(rc if not stop_reason else 71)
