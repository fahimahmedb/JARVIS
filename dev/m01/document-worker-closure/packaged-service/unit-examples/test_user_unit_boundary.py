"""Prove the session adapter chosen by the inert user unit, not systemd boot."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import shutil
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
PARENT=HERE.parent
EXPECTED="1fe5bfb2565cbfcf324809ba4a162f9e3ed77a5b"


def need(ok,message="USER_UNIT_BOUNDARY_FAILED"):
    if not ok:
        raise AssertionError(message)


def harness():
    p=PARENT/"test_packaged_service.py"
    spec=importlib.util.spec_from_file_location("packaged_service",p)
    m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
    return p,m


def main():
    source,pins,entry=map(lambda s:Path(s).resolve(strict=True),sys.argv[1:])
    os.umask(0o077)
    need(os.geteuid()>0 and sys.flags.isolated)
    hfile,h=harness()
    if not hfile.is_file():
        raise AssertionError("M01 harness required")
    meta=json.loads(pins.read_text())
    need(meta["wake_commit"]==EXPECTED)
    units=[HERE/"jarvis-advice-user-fixture.service",HERE/"jarvis-advice-user-fixture.timer"]
    verified=subprocess.run(["/usr/bin/systemd-analyze","verify","--man=no",*units],
            text=True,capture_output=True,timeout=10)
    need(verified.returncode==0 and not verified.stderr.strip(),verified.stderr)
    need(all("[Install]" not in p.read_text() for p in units))
    product={k:v for k,v in meta["files"].items() if k not in h.OVERLAY}
    supplemental={k:v for k,v in meta["files"].items() if k in h.OVERLAY}
    with tempfile.TemporaryDirectory(prefix="m01-user-unit-boundary-") as directory:
        root=Path(directory)
        pkg=root/h.NAME
        h.pkg(source,product,entry.read_bytes(),pkg)
        ext=root/"extract"
        subprocess.run(["/usr/bin/dpkg-deb","-x",pkg,ext],check=True)
        app=ext/h.DIR
        h.stage(source,supplemental,app)
        state=root/"state";dst=root/"recipient"
        state.mkdir(mode=0o700);dst.mkdir(mode=0o700)
        used=set()
        cfg=h.separate([hfile,"--produce",app,state,dst,"nominal"],app,used)
        pin=cfg["config_sha256"]
        runner=[sys.executable,"-IBS",app/"service_fixture.py",state,pin]
        env={"PATH":"/usr/bin:/bin","HOME":str(root),"LC_ALL":"C.UTF-8"}
        no_session=subprocess.run(runner,cwd=app,env=env,stdin=subprocess.DEVNULL,
                                  capture_output=True,timeout=5,check=False)
        bad=json.loads(no_session.stdout)
        need(no_session.returncode==2 and bad["reason"]=="DETACHED_NONADMIN_DEV_PROCESS_REQUIRED")
        need(not (state/"native.scheduler.lock").exists())
        # Exact executable route of the template: use OS Python and util-linux.
        actual=subprocess.Popen(["/usr/bin/setsid","--fork","--wait","/usr/bin/python3","-IBS",app/"service_fixture.py",state,pin],
           cwd=app,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            stdout,err=actual.communicate(timeout=20)
        except subprocess.TimeoutExpired:
            # Only the named direct child created by this disposable setsid.
            # The real service template instead has KillMode=control-group.
            try:
                children=(Path("/proc")/str(actual.pid)/"task"/str(actual.pid)/"children").read_text().split()
            except OSError:
                children=[]
            for item in children:
                child=int(item)
                try:
                    if os.getpgid(child)==child:
                        os.killpg(child,signal.SIGKILL)
                except ProcessLookupError:
                    pass
            actual.kill()
            actual.communicate()
            raise
        got=json.loads(stdout)
        need(actual.returncode==0 and got["verified"]==1 and got["companions"]==["PRIVATE_COMPANION_CHECKPOINTED"],
             err.decode(errors="replace")[-2000:] or "WRAPPED_WAKE_NOT_VERIFIED")
        shutil.rmtree(state/"mirror.git")
        read=h.separate([hfile,"--deliver",app,state,dst,pin],app,used)
        archive=hashlib.sha256(pkg.read_bytes()).hexdigest()
    need(not root.exists())
    print(json.dumps({"schema":"JARVIS-M01-INERT-USER-UNIT-SESSION-DEV/1","archive_sha256":archive,
        "wake_commit":EXPECTED,"without_session_wrapper":bad["reason"],"wrapped_wake":got,"readback":read,
        "unit_verify_exit":verified.returncode,"unit_verify_mode":"offline syntax; no user manager",
        "unit_examples_activated":False,"real_cgroup_verified":False,"oracle_or_model":False,"scratch_removed":True},
        indent=2,sort_keys=True))


if __name__=="__main__":
    main()
