"""M01: prove the exact advice consumer can run from a reproducible extraction.

Package in scratch, without any maintainer script, installed unit, old launcher,
real document, network route, model or operational host. Never install this .deb.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

REV="7819bd07336f466817a6bd34ab636c659fa64958"
HERE=Path(__file__).resolve().parent
APP=Path("usr/lib/jarvis-doc-advice-dev")
NAME="jarvis-doc-advice-dev-closure_0.0.2-1_all.deb"
OVERLAY={"tests/test_m03_authorized_documents.py",
         "dev/m04/signed_advice_restart_fixture.py","dev/m04/bound_tool_advice_fixture.py",
         "dev/m04/l06_representative_fixture.py",
         "dev/m05/lease-readback/test_authorized_advice_view.py"}
APP_ASSERT={"jarvis.core":"jarvis/core.py","jarvis.authorized_advice_readback":"jarvis/authorized_advice_readback.py",
            "jarvis.authorized_documents":"jarvis/authorized_documents.py",
            "native_release":"dev/m05/lease-readback/native_release.py"}


def gb(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()


def require(value,reason):
    if not value:
        raise ValueError(reason)


def get(root,path):
    p=root/path
    require(p.is_file() and p==p.resolve(),"MISSING_PINNED_FILE:"+path)
    return p.read_bytes()


def stage(root,files,image):
    for rel,want in files.items():
        path=Path(rel)
        require(not path.is_absolute() and ".." not in path.parts and path.suffix==".py","INVALID_PIN_PATH")
        raw=get(root,rel)
        require(gb(raw)==want,"DRIFTED_SOURCE:"+rel)
        dst=image/path
        dst.parent.mkdir(parents=True,exist_ok=True)
        dst.write_bytes(raw)
        dst.chmod(0o644)


def build(out,source,files):
    with tempfile.TemporaryDirectory(prefix="m01-advice-deb-") as temp:
        raw=Path(temp)/"root"
        meta=raw/"DEBIAN"
        meta.mkdir(parents=True)
        (meta/"control").write_text("""Package: jarvis-doc-advice-dev-closure
Version: 0.0.2-1
Architecture: all
Maintainer: JARVIS DEV <dev@example.invalid>
Section: devel
Priority: optional
Depends: python3 (>= 3.12), git, openssl
Description: Non-activating fixture-only advice runtime for package rehearsal
 Contains only Python closure data, no native activation or lifecycle hook.
""")
        (meta/"control").chmod(0o644)
        stage(source,files,raw/APP)
        for directory in (raw,*(p for p in raw.rglob("*") if p.is_dir())):
            directory.chmod(0o755)
        subprocess.run(["/usr/bin/dpkg-deb","--root-owner-group","-Zxz","--build",raw,out],
            check=True,stdout=subprocess.DEVNULL,timeout=10,
            env={"PATH":"/usr/bin:/bin","LC_ALL":"C","SOURCE_DATE_EPOCH":"1797505200"})


def child():
    from importlib.util import module_from_spec,spec_from_file_location
    import unittest
    app=Path(sys.argv[2]).resolve(strict=True)
    spec=spec_from_file_location("m05_bound_consumer_spec",app/"dev/m05/lease-readback/test_authorized_advice_view.py")
    m=module_from_spec(spec)
    sys.modules[spec.name]=m
    spec.loader.exec_module(m)
    result=unittest.TextTestRunner(verbosity=2).run(
        unittest.TestSuite([m.Verify("test_exact_detached_companion_changes_recommendation_at_same_counts")]))
    require(result.wasSuccessful() and result.testsRun==1 and not result.skipped,"CONSUMER_SMOKE_NOT_PASS")
    modules={}
    for name,file in APP_ASSERT.items():
        module=Path(sys.modules[name].__file__).resolve(strict=True)
        require(module==app/file,"CONSUMER_IMPORT_NOT_FROM_EXTRACT")
        modules[file]=gb(module.read_bytes())
    print(json.dumps({"tests":result.testsRun,"passed":1,"loaded":modules}))


def main():
    require(os.geteuid()>0 and sys.flags.isolated,"DEV_ENV_REQUIRED")
    os.umask(0o077)
    source,pins,previous,old_file=map(lambda s:Path(s).resolve(strict=True),sys.argv[1:])
    spec=json.loads(pins.read_text())
    require(spec["consumer_receipt"]==REV,"UNSUPPORTED_VERSION")
    files=spec["runtime_files"]
    require(OVERLAY<=files.keys(),"NO_CONSUMER_WITNESS_CLOSURE")
    application={p:h for p,h in files.items() if p not in OVERLAY}
    overlay={p:h for p,h in files.items() if p in OVERLAY}
    previous_map=json.loads(previous.read_text())["files"]
    require(previous_map["jarvis/core.py"]==spec["previous_core"]
          and files["jarvis/core.py"]==spec["source_core"],"CORE_COMPARISON_PIN_MISSING")
    missing="jarvis/authorized_advice_readback.py"
    require(missing not in previous_map and missing in application,"EXPECTED_OLD_MISSING_LINK")
    with tempfile.TemporaryDirectory(prefix="m01-consumer-release-proof-") as temp:
        root=Path(temp)
        drift=root/"drift"
        stage(source,application,drift)
        old=get(old_file.parent,old_file.name)
        require(gb(old)==spec["previous_core"],"NOT_THE_OLD_ARCHIVE_CORE")
        (drift/"jarvis/core.py").write_bytes(old)
        try:
            build(root/"bad.deb",drift,application)
        except ValueError as failure:
            require(str(failure)=="DRIFTED_SOURCE:jarvis/core.py","WRONG_NEGATIVE")
        else:
            raise AssertionError("MIXED_CORE_WOULD_BE_PACKAGED")
        require(not (root/"bad.deb").exists(),"NEGATIVE_ARCHIVE_EXISTS")
        primary=root/("first-"+NAME);repeat=root/("second-"+NAME)
        build(primary,source,application);build(repeat,source,application)
        bits=primary.read_bytes()
        require(bits==repeat.read_bytes(),"NONREPRODUCIBLE_ARCHIVE")
        extracted=root/"pkg"
        metadata=root/"control"
        subprocess.run(["/usr/bin/dpkg-deb","-x",primary,extracted],check=True,timeout=10)
        subprocess.run(["/usr/bin/dpkg-deb","-e",primary,metadata],check=True,timeout=10)
        require({p.name for p in metadata.iterdir()}=={"control"},"UNEXPECTED_LIFECYCLE")
        app=extracted/APP
        got_files={str(p.relative_to(app)) for p in app.rglob("*") if p.is_file()}
        require(got_files==set(application),"WRONG_ARCHIVE_MEMBERS")
        require(all(gb(get(app,path))==h for path,h in application.items()),"EXTRACT_DRIFT")
        # Fixtures and test are independent overlays, not members of the archive.
        stage(source,overlay,app)
        run=subprocess.run([sys.executable,"-IBS",str(Path(__file__).resolve()),"--child",str(app)],
            check=False,capture_output=True,timeout=30,cwd=app,
            env={"HOME":str(root),"PATH":"/usr/bin:/bin","LANG":"C.UTF-8",
                 "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null"})
        if run.returncode:
            raise RuntimeError(run.stderr.decode(errors="replace")[-5000:])
        actual=json.loads(run.stdout)
        require(all(application[p]==h for p,h in actual["loaded"].items()),"EXECUTED_BYTES_MISMATCH")
        receipt=dict(scope="EXTRACTED_DEV_ADVICE_RUNTIME",version=NAME,size=len(bits),
            binary_sha256=hashlib.sha256(bits).hexdigest(),reproducible=True,old_exact_core=spec["previous_core"],
            old_archive_readback_module_missing=True,mixed_old_core_refused_before_build=True,
            candidate_receipt=REV,fixture_subprocess_working_directory="extracted image",application_files=len(application),external_fixture_files=len(overlay),
            exact_consumer=actual,python=sys.version.split()[0],service_installed=False,real_gateway=False,
            oracle_contacted=False,model_started=False,worker_wake_advice_claimed=False)
    require(not root.exists(),"SCRATCH_REMAINS")
    print(json.dumps(dict(receipt,temporary_archive_and_state_removed=True),sort_keys=True,indent=2))


if __name__=="__main__":
    child() if sys.argv[1:2]==["--child"] else main()
