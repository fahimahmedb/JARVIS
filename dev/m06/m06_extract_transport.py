"""Independent M06 DEV bridge: exact extracted package -> actual named fixture check.

No installation, service, network listener, real device, external model or host.
The application is imported only from the extracted archive. Test harness/receiver
are out-of-package, and their exact byte identities are checked before use.
"""
from pathlib import Path
import contextlib
import hashlib
import io
import json
import os
import runpy
import subprocess
import sys
import tempfile

BASE=Path(__file__).resolve().parent
BUILDER=BASE/"dev/m01/document-worker-closure/packaging-advice"
TRANSPORT=BASE/"dev/m01/document-worker-closure/unix-handoff"
SOCKET_TEST="dev/m05/lease-readback/test_advice_socketpair.py"
SOCKET_TEST_PIN="bd3baa38dd09c178ec8f38cbeec835cc33dcd9f1"
LIFECYCLE_PIN="8878473ee513170c9d4ea18081a2ab8c7029aa5c"
MANIFEST_PIN="a79ae6c50cdb63e605e2cfd34ae600da6fc864d2"
OS_SHA="0b2d79090727c324309f863178f1329e38fdfbe91b3180aa17bc00a953730c3f"


def need(ok):
    if not ok:
        raise AssertionError("independent extraction/transport check failed")


def blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()


def child(app, transport, application):
    # Drive exactly the published M05 runnable in a separate interpreter.
    test=app/SOCKET_TEST
    need(app == Path.cwd() and blob(test.read_bytes())==SOCKET_TEST_PIN)
    sys.argv=[str(test),str(transport)]
    out=io.StringIO()
    with contextlib.redirect_stdout(out):
        runpy.run_path(str(test),run_name="__main__")
    observed=json.loads(out.getvalue())
    pins=json.loads(application.read_bytes())
    proof={}
    for name,p in {
        "jarvis.core":"jarvis/core.py",
        "jarvis.authorized_documents":"jarvis/authorized_documents.py",
        "jarvis.authorized_advice_readback":"jarvis/authorized_advice_readback.py",
        "dev.m04.bound_advice_checkpoint":"dev/m04/bound_advice_checkpoint.py",
        "native_release":"dev/m05/lease-readback/native_release.py"
    }.items():
        actual=Path(sys.modules[name].__file__).resolve(strict=True)
        need(actual==app/p and blob(actual.read_bytes())==pins[p])
        proof[p]=pins[p]
    print(json.dumps({"executed_archive_modules":proof,"transport":observed},sort_keys=True))


def main():
    need(os.geteuid()>0 and sys.flags.isolated)
    os.umask(0o077)
    composition=BUILDER/"test_advice_extraction.py"
    manifest=BUILDER/"consumer-pins.json"
    need(blob(composition.read_bytes())==LIFECYCLE_PIN and blob(manifest.read_bytes())==MANIFEST_PIN)
    from_m01=runpy.run_path(str(composition))
    pins=json.loads(manifest.read_bytes())["runtime_files"]
    fixture_set=from_m01["OVERLAY"]
    app_files={n:h for n,h in pins.items() if n not in fixture_set}
    non_package={n:h for n,h in pins.items() if n in fixture_set}
    non_package[SOCKET_TEST]=SOCKET_TEST_PIN
    with tempfile.TemporaryDirectory(prefix="m06-extract-to-socket-") as tmp:
        work=Path(tmp).resolve()
        archive=work/"candidate.deb"
        from_m01["build"](archive,BASE,app_files)
        archive_bytes=archive.read_bytes()
        need(len(archive_bytes)==73520 and hashlib.sha256(archive_bytes).hexdigest()==OS_SHA)
        extracted=work/"extract"
        control=work/"control"
        for mode,dest in (("-x",extracted),("-e",control)):
            subprocess.run(["/usr/bin/dpkg-deb",mode,archive,dest],check=True,timeout=10)
        need({p.name for p in control.iterdir()}=={"control"})
        app=extracted/from_m01["APP"]
        need({str(p.relative_to(app)) for p in app.rglob("*") if p.is_file()}==set(app_files))
        need(all(blob((app/n).read_bytes())==h for n,h in app_files.items()))
        from_m01["stage"](BASE,non_package,app)
        expected=work/"app-source-pins.json"
        expected.write_text(json.dumps(app_files))
        e=dict(HOME=str(work),PATH="/usr/bin:/bin",LANG="C.UTF-8",GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL="/dev/null")
        output=subprocess.run([sys.executable,"-IBS",str(Path(__file__).resolve()),"child",str(app),str(TRANSPORT),str(expected)],
             stdin=subprocess.DEVNULL,cwd=app,env=e,capture_output=True,timeout=35)
        if output.returncode:
            raise AssertionError(output.stderr.decode(errors="replace")[-2000:])
        stable=json.loads(output.stdout)
        cases=stable["transport"]["cases"]
        need(cases["ADVICE"]["exact_body"] and cases["REVOKED"]["exact_body"]
             and cases["LOST"]["confirmation"]=="UNKNOWN" and not cases["LOST"]["resent"])
        need(stable["transport"]["queue_unchanged"] is True)
    need(not work.exists())
    print(json.dumps(dict(stable,scope="ISOLATED_DEV_EXACT_EXTRACT_TO_PROCESS_RECEIVER",
                          archive_sha256=OS_SHA, archive_members=len(app_files),extra_test_files=len(non_package),
                          service_installed=False,real_gateway=False,iphone=False,model_or_oracle=False,
                          temporary_copy_removed=True),sort_keys=True))


if __name__=="__main__":
    if len(sys.argv)==5 and sys.argv[1]=="child":
        child(*(Path(p).resolve(strict=True) for p in sys.argv[2:]))
    else:
        need(len(sys.argv)==1)
        main()
