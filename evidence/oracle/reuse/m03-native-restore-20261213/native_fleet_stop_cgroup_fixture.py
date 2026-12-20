"""M03 DEV: native fleet ESTOP and actual detached process under own transient cgroup.
No gateway, model, remote worker, real project or permanent activation.
"""
import hashlib,json,logging,os,stat,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,"/input/source")
def need(ok,label):
    if not ok:raise RuntimeError(label)
def blob(path):
    b=path.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
pins={"agent/estop.py":"5179ae257d166ec48d94a2d5334fa4ec3618f7a3",
      "agent/file_safety.py":"f80af12b4df982bfdf5fd45de2cbc1cb51f64ad0",
      "hermes_constants.py":"6440f9a8d3b7b474a4adb17c48a1272b184ee1ac"}
for rel,sha in pins.items():need(blob(Path("/input/source")/rel)==sha,"SOURCE_PIN:"+rel)
from agent import estop
from hermes_constants import get_hermes_home,get_default_hermes_root
fleet=Path("/scratch/.hermes")
profile=fleet/"profiles"/"fixture"
sentinel=fleet/"ESTOP"
scratch=Path("/scratch")
def proof(name,data):
    p=scratch/(name+".tmp")
    with p.open("x",encoding="utf-8") as out:json.dump(data,out,sort_keys=True)
    p.rename(scratch/name)
need(get_hermes_home()==profile and get_default_hermes_root()==fleet,"NATIVE_PROFILE_RESOLUTION")
need(os.statvfs(fleet).f_flag & os.ST_RDONLY,"FLEET_NOT_READONLY")
need(not os.statvfs(profile).f_flag & os.ST_RDONLY,"PROFILE_NOT_WRITABLE")
with (profile/"local-proof.txt").open("x") as out:out.write("fixture\n")
need(not estop.is_engaged(),"INITIAL_STOP")
child_code="from pathlib import Path;import time,os\np=Path('/scratch/child.ticks')\nfor i in range(400):\n with p.open('a') as f:f.write('c\\n')\n time.sleep(.1)\n"
child=subprocess.Popen([sys.executable,"-I","-B","-c",child_code],
    stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
try:
    end=time.monotonic()+40
    while not (scratch/"child.ticks").exists():
        need(child.poll() is None and time.monotonic()<end,"CHILD_NOT_READY")
        time.sleep(.05)
    need(os.getpgid(child.pid)==child.pid and os.getpgid(child.pid)!=os.getpgrp(),"DETACHED_GROUP")
    proof("ready.json",{"worker":os.getpid(),"child":child.pid,"worker_pgrp":os.getpgrp(),
        "child_pgrp":os.getpgid(child.pid),"pins":pins,"native_profile":str(profile),
        "native_fleet":str(fleet),"app_identity_verified":True})
    paused=False
    while time.monotonic()<end and child.poll() is None:
        with (scratch/"worker.ticks").open("a") as out:out.write("w\n")
        if not paused and estop.is_engaged():
            need(estop.check_paused("fixture",logging.getLogger("fixture")),"NATIVE_PAUSE")
            need(not estop.disengage() and estop.is_engaged(),"FLEET_REMOVAL")
            try:sentinel.unlink()
            except OSError as exc:need(exc.errno in (1,13,30),"UNEXPECTED_UNLINK_ERRNO")
            else:raise RuntimeError("WORKER_REMOVED_FLEET_STOP")
            fresh="import sys;sys.path.insert(0,'/input/source');from agent import estop;import logging;assert estop.is_engaged() and estop.check_paused('fresh',logging.getLogger('fresh'));print('FRESH_NATIVE_PAUSED')"
            p=subprocess.run([sys.executable,"-I","-B","-c",fresh],stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=8)
            need(p.returncode==0 and "FRESH_NATIVE_PAUSED" in p.stdout,"FRESH_NATIVE_PAUSE")
            proof("paused.json",{"native_paused":True,"fresh_paused":True,
                "worker_cannot_remove":True,"child_alive":child.poll() is None})
            paused=True
        time.sleep(.1)
    raise RuntimeError("CONTROLLER_DID_NOT_STOP_WITHIN_BOUND")
finally:
    if child.poll() is None:
        child.terminate()
        child.wait(timeout=3)
