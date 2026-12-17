"""Build, extract and run the pinned ordinary V0.1 package as a DEV rehearsal.

The package exists only inside a temporary directory. Never use dpkg --install;
no maintainer script or unit is executed. All worker state and input are fictitious.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

CORE_PIN = {"commit": "f0bff5073d4b431fe7032f7eaf38fbef742e07a6",
            "path": "jarvis/core.py", "gitBlob": "a5de23c27aae57e39910572714a0f62931b82cce"}
PACKAGE_FILES = {
    "deploy/ordinary/ordinary.py": "53bd4874d3e58ce4c28d0e6891eb9cdc4fc1f8ce",
    "deploy/ordinary/debian/control": "a0a390a11d95fa710c7100b6d9371fe2d92a3e68",
    "deploy/ordinary/debian/preinst": "af1b8fdeb0ce920db7e5c0ec48d2318e1cd1e937",
    "deploy/ordinary/debian/postrm": "af16687510846e995bdfd7a2ce902040e76a1ae1",
    "deploy/ordinary/debian/prerm": "100a9aadedce5e62144ef8813e2916fdc974fcf9",
    "deploy/ordinary/jarvis-ordinary.conf": "9d816bec991fa345ebfe9e92098035dd3f1ff4d8",
    "deploy/ordinary/systemd/jarvis-ordinary-init.service": "3550b10f1784d98acd2685e61f537d75c0795c27",
    "deploy/ordinary/systemd/jarvis-ordinary.timer": "184f7c466db436b4520a5f79517a28f57a6b8fe8",
    "deploy/ordinary/build_package.py": "6094e34bb9cfb0546204021954c68a3fe4c8b04c",
    "deploy/ordinary/debian/postinst": "f5bba478e245872f9f73c4c8281fc21423d3e24c",
    "deploy/ordinary/systemd/jarvis-ordinary.service": "a94e7d101d43e8c1a488be37745ac26833b98da5"
}
DPKG_DEB = "/usr/bin/dpkg-deb"

def require(ok, label):
    if not ok:
        raise ValueError(label)

def blob(data):
    return hashlib.sha1(f"blob {len(data)}".encode()+b"\0"+data).hexdigest()

def verified(assembly):
    require(os.geteuid()!=0,"non-admin sandbox required")
    require(assembly.is_dir() and assembly.resolve(strict=True)==assembly,"invalid assembly directory")
    for path,sha in {**PACKAGE_FILES,CORE_PIN["path"]:CORE_PIN["gitBlob"]}.items():
        file=assembly/path
        require(file.is_file() and file.resolve(strict=True)==file and blob(file.read_bytes())==sha,
                "tampered assembly file: "+path)
    pin=assembly/"deploy/ordinary/CORE-PIN.json"
    require(pin.resolve(strict=True)==pin and json.loads(pin.read_bytes())==CORE_PIN,"unexpected new core pin")
    src=assembly/"deploy/ordinary/build_package.py"
    spec=importlib.util.spec_from_file_location("verified_ordinary_builder",src)
    builder=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    return builder

def unpack(assembly, dest, control):
    env={"PATH":"/usr/bin:/bin","LC_ALL":"C"}
    for mode,target in (("--extract",dest),("--control",control)):
        subprocess.run([DPKG_DEB,mode,str(assembly),str(target)],check=True,env=env,timeout=10,
                       stdout=subprocess.DEVNULL)

def props(path):
    result={}
    for line in path.read_text().splitlines():
        if line.strip() and not line.startswith(("#","[")) and "=" in line:
            key,value=line.split("=",1)
            require(key not in result,"duplicate unit directive")
            result[key]=value
    return result

def run(root):
    builder=verified(root)
    with tempfile.TemporaryDirectory(prefix="m01-extracted-ordinary-only-") as name:
        d=Path(name)
        first=d/"a";second=d/"b";first.mkdir();second.mkdir()
        one=first/builder.PACKAGE;two=second/builder.PACKAGE
        sha=builder.build(one)
        require(sha==builder.build(two) and one.read_bytes()==two.read_bytes(),"not a reproducible rehearsal archive")
        extracted=d/"extracted";control=d/"maintainer-review"
        unpack(one,extracted,control)
        release=extracted/builder.DATA_NAME
        require(blob((release/"core.py").read_bytes())==CORE_PIN["gitBlob"],"extracted core differs")
        require(blob((release/"ordinary.py").read_bytes())==PACKAGE_FILES["deploy/ordinary/ordinary.py"],"extracted worker differs")
        require(json.loads((release/"CORE-PIN.json").read_bytes())==CORE_PIN,"extracted pin differs")
        for step in ("control","preinst","postinst","prerm","postrm"):
            require(blob((control/step).read_bytes())==PACKAGE_FILES[f"deploy/ordinary/debian/{step}"],
                    "extracted control member differs")
        units=extracted/"usr/lib/systemd/system"
        for path in units.iterdir():
            need=PACKAGE_FILES.get("deploy/ordinary/systemd/"+path.name)
            require(need is not None and blob(path.read_bytes())==need,"unexpected unit member")
        service=props(units/"jarvis-ordinary.service")
        timer=props(units/"jarvis-ordinary.timer")
        expected_policy={"User":"jarvis-ordinary","NoNewPrivileges":"yes","PrivateNetwork":"yes",
                         "IPAddressDeny":"any","ProtectSystem":"strict","TimeoutStartSec":"20s",
                         "MemoryMax":"128M","CPUQuota":"25%"}
        require({k:service[k] for k in expected_policy}==expected_policy,"sample service policy changed")
        state=d/"synthetic-state";state.mkdir(mode=0o700)

        def cli(*args):
            result=subprocess.run([sys.executable,"-IBS",str(release/"ordinary.py"),"--state",str(state),*args],
                                  check=True,capture_output=True,text=True,timeout=10,
                                  start_new_session=True,stdin=subprocess.DEVNULL)
            return json.loads(result.stdout)

        def submit(name,raw):
            p=state/"inputs"/name
            p.write_bytes(raw); p.chmod(0o600)
            digest=hashlib.sha256(raw).hexdigest()
            return cli("submit","sha256",name,digest,digest)["task_id"]

        first_check=cli("init")
        require(cli("wake")["task_id"]==first_check["installation_check_id"],"local bootstrap witness failed")
        clean=submit("normal.txt",b"disconnected producer, harmless archive proof")
        require(cli("wake")["task_id"]==clean and cli("receipt",clean)["status"]=="DONE_VERIFIED",
                "archive consumer failed after submit CLI finished")
        interrupted=submit("interrupted.txt",b"harmless file check deliberately left in-flight")
        code="""import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from core import Store
d=Path(sys.argv[2])
with Store(d/"queue.sqlite",d/"inputs") as store:
 print(json.dumps(store.claim("fixture-extracted-worker",seconds=30,available=("local",),
     allowed_projects=("jarvis-ordinary-local",))))
"""
        taken=json.loads(subprocess.run([sys.executable,"-IBS","-c",code,str(release),str(state)],
                          capture_output=True,text=True,timeout=10,check=True).stdout)
        require(taken["id"]==interrupted,"wrong ticket leased")
        cli("stop")
        require(cli("wake")["status"]=="STOP","new worker did not observe durable STOP")
        cli("resume")
        after=cli("receipt",interrupted)
        require((after["status"],after["reason"],after["receipt"])==("BLOCK","STOP_EFFECT_OUTCOME_UNKNOWN",None)
               and after["generation"]>taken["generation"] and cli("wake")["status"]=="IDLE",
               "archive replayed an interrupted attempt")
        independent=submit("independent.txt",b"independent harmless job")
        require(independent!=interrupted and cli("wake")["task_id"]==independent
                and cli("receipt",independent)["status"]=="DONE_VERIFIED"
                and cli("receipt",interrupted)==after,"unrelated work or quarantine changed")
        return {"scope":"extracted temporary DEV archive on synthetic files",
                "source_core":CORE_PIN,"archive_sha256":sha,"archive_builds_byte_identical":True,
                "payload_and_control_members_pinned":True,"sample_service_unit":expected_policy,
                "sample_schedule":{"on_boot":timer["OnBootSec"],"after_inactive":timer["OnUnitInactiveSec"]},
                "completed_after_submitter_process_exited":True,"global_stop_observed_by_new_worker":True,
                "ambiguous_attempt_replayed":False,"independent_task_completed":True,
                "systemd_manager_exercised":False,"maintainer_scripts_executed":False,
                "archive_published":False,"install_authorized":False,"oracle_used":False,"model_used":False}

def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--private-assembly",required=True,type=Path)
    opt=cli.parse_args(argv)
    print(json.dumps(run(opt.private_assembly.absolute()),sort_keys=True))

if __name__=="__main__":
    main()
