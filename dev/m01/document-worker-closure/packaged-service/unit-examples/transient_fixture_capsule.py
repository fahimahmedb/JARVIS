"""Build and restore the data-free staging capsule for an admitted host trial.

This file alone does not start a systemd unit or write any host configuration.
Extracts only sealed, named regular files into a fresh private destination.
"""
from io import BytesIO
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
BUNDLE_SHA="e2b367b0a9489e1a87341f42a51f3ee749041d8580d938f57ac58604f51ad037"
ARCHIVE="jarvis-document-wake-fixture_0.0.5-1_all.deb"
PIN="4fc85ec6bdaa56ccd9e6b9eabc1775c88bdc7090"
RUNTIME=Path("usr/lib/jarvis-doc-advice-wake-dev")
OUTER={"sealed-bundle.tar","service-pins-lazy.json",
       "test_packaged_service.py","test_real_tty_loss.py","transient_fixture_unit.py",
       "user_service_preflight.py"}
TOP="capsule/"
REQUIRED_UNIT="examples/jarvis-advice-user-fixture.service"
TIMER="examples/jarvis-advice-user-fixture.timer"
GATE="overlay/fixture_runtime_gate.py"
INNER={f"archive/{ARCHIVE}",REQUIRED_UNIT,TIMER,GATE,"SHA256SUMS","SCOPE.json"}
OVERLAY={"tests/test_m03_authorized_documents.py","tests/test_m03_authorized_advice_wake.py",
         "dev/m04/signed_advice_restart_fixture.py","dev/m04/bound_tool_advice_fixture.py",
         "dev/m04/l06_representative_fixture.py","dev/m05/lease-readback/test_authorized_advice_view.py"}


def need(ok,name):
    if not ok:
        raise ValueError(name)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()


def read_bounded(p,ceiling=420_000):
    st=p.lstat()
    need(stat.S_ISREG(st.st_mode) and 0<st.st_size<=ceiling and p.resolve()==p,"STAGE_FILE_INVALID")
    with p.open("rb") as f:
        out=f.read(ceiling+1)
    need(len(out)==st.st_size,"STAGE_FILE_CHANGED")
    return out


def load(raw,names,format):
    out={}
    need(len(raw)<420_000,"CAPSULE_TOO_LARGE")
    with tarfile.open(fileobj=BytesIO(raw),mode=format) as tar:
        for record in tar:
            need(record.name in names and record.name not in out
                 and record.isfile() and 0<record.size<120_000,"UNKNOWN_CAPSULE_RECORD")
            out[record.name]=tar.extractfile(record).read(record.size+1)
            need(len(out[record.name])==record.size,"SHORT_CAPSULE_RECORD")
    need(set(out)==names,"INCOMPLETE_CAPSULE")
    return out


def emit(d,compressed=False):
    import gzip
    result=BytesIO()
    with tarfile.open(fileobj=result,mode="w:",format=tarfile.USTAR_FORMAT) as tar:
        for name,value in sorted(d.items()):
            item=tarfile.TarInfo(name)
            item.size=len(value)
            item.mode=0o600 if compressed else 0o644
            item.uid=item.gid=0
            item.mtime=1797505200
            tar.addfile(item,BytesIO(value))
    raw=result.getvalue()
    return gzip.compress(raw,compresslevel=9,mtime=0) if compressed else raw


def sealed(source,files):
    path=BASE/"test_packaged_service_lazy.py"
    spec=importlib.util.spec_from_file_location("m01_pinned_packager",path)
    harness=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=harness
    spec.loader.exec_module(harness)
    entry=read_bounded(BASE/"service_fixture_lazy.py")
    with tempfile.TemporaryDirectory(prefix="m01-transient-stage-build-") as directory:
        archive=Path(directory)/ARCHIVE
        harness.pkg(source,{k:v for k,v in files.items() if k not in OVERLAY},entry,archive)
        payload=read_bounded(archive)
    records={f"archive/{ARCHIVE}":payload,GATE:read_bounded(HERE/"fixture_runtime_gate.py"),
             REQUIRED_UNIT:read_bounded(HERE/Path(REQUIRED_UNIT).name),
             TIMER:read_bounded(HERE/Path(TIMER).name)}
    records["SHA256SUMS"]="".join(f"{sha(v)}  {k}\n" for k,v in sorted(records.items())).encode()
    records["SCOPE.json"]=(json.dumps({"schema":"JARVIS-M01-GUARDED-EXTRACT-BUNDLE/1",
            "worker":PIN,"admission":"none; synthetic inline fixture only",
            "install":False,"service_activated":False,"model_or_network":False},sort_keys=True)+"\n").encode()
    result=emit(records)
    need(sha(result)==BUNDLE_SHA,"SEALED_BUNDLE_PIN_CHANGED")
    return result


def build(dest,source):
    pins=read_bounded(BASE/"service-pins-lazy.json")
    lock=json.loads(pins)
    files=lock["files"]
    need(lock["wake_commit"]==PIN and OVERLAY<=files.keys(),"WRONG_WORKER_PIN")
    records={"service-pins-lazy.json":pins,"sealed-bundle.tar":sealed(source,files)}
    for name in OUTER-records.keys():
        records[name]=read_bounded((HERE if name=="transient_fixture_unit.py" else BASE)/name)
    for name in OVERLAY:
        value=read_bounded(source/name)
        need(blob(value)==files[name],"OVERLAY_BLOB_MISMATCH")
        records["supplement/"+name]=value
    raw=emit({TOP+k:v for k,v in records.items()},compressed=True)
    with dest.open("xb") as f:
        f.write(raw)
    return dict(capsule_sha256=sha(raw),bytes=len(raw),sealed_bundle_sha256=BUNDLE_SHA,model_or_oracle=False)


def checked_write(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("xb") as f:
        f.write(raw)


def unpack(capsule,root,expected):
    need(os.geteuid()>0 and root.resolve()==root and root.stat().st_uid==os.geteuid()
         and not root.stat().st_mode&0o077 and not list(root.iterdir()),"STAGE_ROOT_NOT_NEW_PRIVATE")
    raw=read_bounded(capsule)
    need(sha(raw)==expected,"CAPSULE_DIGEST_MISMATCH")
    records={key.removeprefix(TOP):v for key,v in load(raw,{TOP+k for k in OUTER|{"supplement/"+x for x in OVERLAY}},"r:gz").items()}
    outer=records.pop("sealed-bundle.tar")
    need(sha(outer)==BUNDLE_SHA,"INNER_DIGEST_MISMATCH")
    contents=load(outer,INNER,"r:")
    lock=json.loads(records["service-pins-lazy.json"])
    need(lock["wake_commit"]==PIN and OVERLAY<=lock["files"].keys(),"WRONG_WORKER_PIN")
    archives=root/"proof"
    deb=archives/ARCHIVE
    checked_write(deb,contents[f"archive/{ARCHIVE}"])
    check=subprocess.run(["/usr/bin/dpkg-deb","-e",deb,archives/"control"],stdin=subprocess.DEVNULL,
                         capture_output=True,check=True,timeout=10)
    need({p.name for p in (archives/"control").iterdir()}=={"control"},"PACKAGE_CONTAINS_INSTALL_STEPS")
    unpacked=root/"unpack"
    subprocess.run(["/usr/bin/dpkg-deb","-x",deb,unpacked],stdin=subprocess.DEVNULL,
                   capture_output=True,check=True,timeout=10)
    app=unpacked/RUNTIME
    existing={k:v for k,v in lock["files"].items() if k not in OVERLAY}
    actual={str(p.relative_to(app)) for p in app.rglob("*") if not p.is_dir()}
    need(actual==set(existing)|{"service_fixture.py"},"WRONG_PACKAGED_PATHS")
    need(all(blob(read_bounded(app/k))==v for k,v in existing.items()),"WRONG_LOADED_BLOBS")
    for name in OVERLAY:
        value=records.pop("supplement/"+name)
        need(blob(value)==lock["files"][name],"WRONG_SUPPORT_BLOB")
        checked_write(app/name,value)
    checked_write(app/"fixture_runtime_gate.py",contents[GATE])
    for key in OUTER-{"sealed-bundle.tar"}:
        checked_write(root/"controller"/key,records[key])
    return {"file_counts":dict(runtime=len(existing),support=len(OVERLAY)),
            "worker_pin":PIN,"bundle_verified":True,"queued_or_started":False}


def cli(argv):
    os.umask(0o077)
    need(len(argv) in (3,4),"INVALID_ARGUMENTS")
    mode,*args=argv
    if mode=="build" and len(args)==2:
        out=build(Path(args[0]).resolve(),Path(args[1]).resolve(strict=True))
    elif mode=="stage" and len(args)==3:
        out=unpack(Path(args[0]).resolve(strict=True),Path(args[1]),args[2])
    else:
        raise ValueError("INVALID_MODE")
    print(json.dumps(out,sort_keys=True))


if __name__=="__main__":
    cli(sys.argv[1:])
