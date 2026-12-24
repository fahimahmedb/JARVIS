#!/usr/bin/env python3
"""M01 portable candidate package verifier/staging planner.
No install, service start, remote access, secret creation, production mutation or network.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, stat, zipfile, shutil
from pathlib import Path, PurePosixPath
ROOT=Path(__file__).resolve().parent
LIMIT=64*1024*1024
MAIN_COMMIT="f133dc777404acd6ca827fddc4e7d1a28b7bf9ef"
SOURCES=("vultr_transport.py","vultr_protocol.py","bounded_worker.py","vultr_wire_worker.py","test_vultr_transport.py","platform_package.py","test_platform_package.py","voice_infra_contract.py","test_voice_infra_contract.py","SFD-PLATEFORME-PUBLIQUE.md","OSS-SCREENING.md","release_stage.py","test_release_stage.py","JOURNAL.md","TESTS.txt")
class Block(RuntimeError):pass
def need(ok,why):
    if not ok:raise Block(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def canon(d):return json.dumps(d,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def parse(raw):
    def pairs(xs):
        a={}
        for k,v in xs:need(k not in a,"DUP_JSON");a[k]=v
        return a
    return json.loads(raw,object_pairs_hook=pairs,parse_constant=lambda _:(_ for _ in ()).throw(Block("NONFINITE")))
def safe(n):
    p=PurePosixPath(n)
    return type(n) is str and bool(n) and not p.is_absolute() and ".." not in p.parts and "." not in p.parts and "\\" not in n and ":" not in n and p.as_posix()==n and not n.endswith("/")
def manifest(files):
    return {"schema":"jarvis.m01.candidate.v1","status":"ISOLATED_DEV_NOT_DEPLOYED","history":{"public_base":MAIN_COMMIT},"source":"M01 public development candidate; native authority separate; no runtime activation","files":{n:{"bytes":len(b),"sha256":digest(b),"mode":384} for n,b in sorted(files.items())}}
def build(out:Path,root=ROOT,sources=SOURCES):
    files={}
    for n in sources:
        need(safe(n) and n not in files,"PACK_NAME")
        p=root/n;need(p.is_file() and not p.is_symlink() and p.stat().st_size<=LIMIT,"PACK_SOURCE")
        files[n]=p.read_bytes()
    need(sum(len(x) for x in files.values())<=LIMIT,"PACK_TOTAL")
    raw=canon(manifest(files));files["release-manifest.json"]=raw
    with zipfile.ZipFile(out,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for n,b in sorted(files.items()):
            i=zipfile.ZipInfo(n,date_time=(1980,1,1,0,0,0));i.create_system=3;i.external_attr=(stat.S_IFREG|0o600)<<16;i.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(i,b,compresslevel=9)
    out.chmod(0o600)
    return {"package_sha256":digest(out.read_bytes()),"manifest_sha256":digest(raw),"files":len(files)}
def verify(path:Path,expected_sha:str,expected_manifest_sha:str):
    need(re.fullmatch(r"[a-f0-9]{64}",expected_sha or "") and re.fullmatch(r"[a-f0-9]{64}",expected_manifest_sha or ""),"INDEPENDENT_PINS_REQUIRED")
    need(path.is_file() and not path.is_symlink() and path.stat().st_size<=LIMIT,"ARCHIVE_PATH")
    need(digest(path.read_bytes())==expected_sha,"ARCHIVE_HASH")
    with zipfile.ZipFile(path) as z:
        info=z.infolist();names=[i.filename for i in info]
        need(len(names)==len(set(names)) and all(safe(n) for n in names),"ARCHIVE_PATH_OR_DUP")
        need(0<len(names)<=80 and sum(i.file_size for i in info)<=LIMIT,"ARCHIVE_BOUNDS")
        for i in info:
            mode=i.external_attr>>16
            need(stat.S_ISREG(mode) and stat.S_IMODE(mode)==0o600 and i.file_size<=LIMIT,"ARCHIVE_MODE")
        raw=z.read("release-manifest.json");need(digest(raw)==expected_manifest_sha,"MANIFEST_SHA")
        m=parse(raw);need(m.get("schema")=="jarvis.m01.candidate.v1" and m.get("status")=="ISOLATED_DEV_NOT_DEPLOYED" and m.get("history")==manifest({})["history"],"MANIFEST_IDENTITY")
        files=m.get("files");need(type(files) is dict and set(files)==set(names)-{"release-manifest.json"},"MANIFEST_FILESET")
        for n,entry in files.items():
            b=z.read(n);need(type(entry) is dict and set(entry)=={"bytes","sha256","mode"} and type(entry["bytes"]) is int and entry["bytes"]==len(b) and entry["mode"]==384 and entry["sha256"]==digest(b),"MEMBER_HASH")
        return {"status":"VERIFIED_CANDIDATE_NOT_INSTALLED","files":len(names),"manifest_sha256":expected_manifest_sha,"package_sha256":expected_sha,"uncompressed_bytes":sum(i.file_size for i in info)}
def stage(path:Path,expected_sha:str,expected_manifest_sha:str,dest:Path,isolated_root:Path):
    """Only materialize candidate into a new private child of explicitly chosen scratch.
    Caller must authorize the scratch independently; no install/symlink/service operation.
    """
    v=verify(path,expected_sha,expected_manifest_sha);parent=isolated_root.resolve(strict=True)
    need(parent.is_dir() and not isolated_root.is_symlink() and parent.stat().st_uid==os.getuid() and parent.stat().st_mode&0o077==0,"STAGE_ROOT_NOT_PRIVATE")
    need(dest.parent.resolve(strict=True)==parent and re.fullmatch("[A-Za-z0-9._-]{1,100}",dest.name) and dest.name not in (".",".."),"STAGE_DESTINATION")
    dest.mkdir(mode=0o700,exist_ok=False)
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            need("/" not in n,"STAGE_NESTED_NOT_ALLOWED")
            fd=os.open(dest/n,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as w:w.write(z.read(n));w.flush();os.fsync(w.fileno())
    return {**v,"status":"STAGED_PRIVATE_NOT_INSTALLED","directory":str(dest.name)}
def plan(observation,verified):
    """Read-only decision from source-labelled observations, not proof hardware itself."""
    need(type(observation) is dict,"OBSERVATION")
    need(observation.get("source_scope") in ("fixture","operator_readonly_observation"),"OBSERVATION_SCOPE")
    need(type(verified) is dict and verified.get("status") in ("VERIFIED_CANDIDATE_NOT_INSTALLED","STAGED_PRIVATE_NOT_INSTALLED"),"PACKAGE_NOT_VERIFIED")
    holds=[]
    if observation.get("arch") not in ("aarch64","arm64","x86_64","amd64"):holds.append("ARCH_UNKNOWN_OR_UNSUPPORTED")
    py=observation.get("python_version")
    if type(py) is not list or len(py)<2 or any(type(x) is not int for x in py) or tuple(py[:2])<(3,12):holds.append("PYTHON_COMPAT_UNPROVEN")
    free=observation.get("free_bytes");rb=observation.get("rollback_reserve_bytes");total=verified.get("uncompressed_bytes")
    if any(type(x) is not int or x<0 for x in (free,rb,total)) or free < 2*total+rb:holds.append("DISK_OR_ROLLBACK_RESERVE")
    mem=observation.get("mem_available_bytes")
    if type(mem) is not int or mem<2*1024**3:holds.append("OS_RESERVE_UNPROVEN")
    if observation.get("stop_active") is not False:holds.append("STOP_OR_UNKNOWN")
    if observation.get("scratch_private") is not True:holds.append("STAGING_PERMISSION")
    # Staging is independent of historical service if there is sufficient reserve and separate files.
    # Activation always blocked: exact native consumer, OS/TLS egress, live admission, billing and ARM
    # require distinct owner operation and proof. This planner never starts a unit.
    activation=["NO_DEPLOYMENT_AUTHORIZATION_IN_THIS_TOOL","NATIVE_CONSUMER_RELEASE_PIN_REQUIRED","LIVE_PRIVACY_EGRESS_OS_PROOF_REQUIRED","ACCOUNT_ZERO_COST_AND_QUOTA_REQUIRED","ARM_QUALIFICATION_AND_ROLLBACK_REQUIRED","ENDURANCE_24H_7J_30J_OPEN"]
    if observation.get("active_model") not in ("NONE",):activation.append("EXISTING_MODEL_DO_NOT_REPLACE_AUTOMATICALLY")
    return {"scope":observation["source_scope"],"staging_status":"BLOCK" if holds else "STAGE_ONLY_CANDIDATE","staging_holds":holds,"activation_status":"BLOCK","activation_holds":activation,"actions":["verify package in private fresh directory","preserve existing live source/state/keys/units","qualify native consumer fixture and ARM only in separately admitted lot","stop/drain/backup and verify rollback before distinct activation","post-activation observation and receipt review without hidden inference"],"existing_model_status":observation.get("active_model","UNKNOWN"),"no_effects":True}
def status(o):
    """Distinguish observed capacity from actual inference/availability. No polling here."""
    need(type(o) is dict,"OBSERVATION")
    if o.get("stop_active") is True:return {"status":"STOPPED","availability":"UNKNOWN"}
    if o.get("effect_unknown") is True:return {"status":"UNKNOWN_QUARANTINE","availability":"UNKNOWN"}
    if o.get("provider_exact_free") is False or o.get("quota_available") is False or o.get("rights_valid") is False:return {"status":"BLOCKED","availability":"UNKNOWN"}
    if not all(o.get(k) is True for k in ("service_live","receipt_fresh","rights_valid","provider_exact_free","quota_available","billing_current")):return {"status":"DEGRADED_OR_UNKNOWN","availability":"UNKNOWN"}
    return {"status":"READY_FOR_ADMISSION_ONLY","availability":"OBSERVED_AT_TEST_NOT_SLA"}
def main():
    a=argparse.ArgumentParser(description=__doc__);g=a.add_mutually_exclusive_group(required=True);g.add_argument("--build");g.add_argument("--verify");g.add_argument("--plan");g.add_argument("--status")
    a.add_argument("--package-sha");a.add_argument("--manifest-sha");a.add_argument("--verified-package")
    f=a.parse_args()
    if f.build:r=build(Path(f.build))
    elif f.verify:r=verify(Path(f.verify),f.package_sha,f.manifest_sha)
    elif f.plan:
        need(f.verified_package,"VERIFIED_PACKAGE_REQUIRED");v=verify(Path(f.verified_package),f.package_sha,f.manifest_sha);r=plan(parse(Path(f.plan).read_bytes()),v)
    else:r=status(parse(Path(f.status).read_bytes()))
    print(canon(r).decode())
if __name__=="__main__":main()
