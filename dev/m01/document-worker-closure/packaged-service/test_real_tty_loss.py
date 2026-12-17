"""Actual TTY loss with an independent, finite DEV scheduler rehearsal.

Proves Linux process/session isolation and unattended dispatch on fixtures.
Does not claim systemd boot, persistent infrastructure, route or Oracle.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import pty
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time

SELF=Path(__file__).resolve()
HERE=SELF.parent


def load_rehearsal(path):
    spec=importlib.util.spec_from_file_location("m01_service_rehearsal",path)
    m=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=m
    spec.loader.exec_module(m)
    return m


def require(ok,reason):
    if not ok:
        raise AssertionError(reason)


def scheduler(harness,app,state,control):
    require(os.getpid()==os.getpgrp() and not any(os.isatty(i) for i in (0,1,2)),"SCHEDULER_NOT_DETACHED")
    h=load_rehearsal(harness)
    armed=time.monotonic_ns()
    (control/"armed").write_text(str(armed))
    cutoff=time.monotonic()+9
    pin_file=control/"trusted-fixture-pin"
    while not pin_file.is_file():
        require(time.monotonic()<cutoff,"ADMISSION_NOT_OBSERVED")
        time.sleep(.025)
    pin=pin_file.read_text()
    require(len(pin)==64 and all(c in "0123456789abcdef" for c in pin),"TRUSTED_FIXTURE_PIN_INVALID")
    observed=time.monotonic_ns()
    # Represents an independently armed periodic tick, not an interactive launch.
    time.sleep(.8)
    dispatched=time.monotonic_ns()
    used=set()
    worker=h.separate([app/"service_fixture.py",state,pin],app,used)
    print(json.dumps({"armed_ns":armed,"observed_ns":observed,"dispatch_ns":dispatched,
                      "wake":worker,"worker_groups_cleaned":len(used)},sort_keys=True))


def admission(h,app,root,reader,control):
    pid,master=pty.fork()
    if pid==0:
        try:
            require(os.isatty(0) and os.isatty(1),"NOT_A_CONTROLLING_TERMINAL")
            require(os.tcgetpgrp(0)==os.getpgrp(),"WRONG_TERMINAL_PROCESS_GROUP")
            signal.signal(signal.SIGHUP,signal.SIG_DFL)
            with contextlib.redirect_stdout(io.StringIO()) as staged:
                h.configure(app,root,reader,False)
            submitted=json.loads(staged.getvalue())
            pin=control/"trusted-fixture-pin"
            pending=pin.with_suffix(".pending")
            with os.fdopen(os.open(pending,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600),"w") as f:
                # The producer provides the pin via a separate trusted DEV channel.
                f.write(submitted["config_sha256"])
                f.flush()
                os.fsync(f.fileno())
            # Exact ready file becomes visible atomically after the test signer exits its write.
            os.replace(pending,pin)
            print(json.dumps(dict(submitted,tty_producer=True,admitted_ns=time.monotonic_ns())),flush=True)
            signal.pause()
        except BaseException as error:
            print("producer failed: "+repr(error),flush=True)
            os._exit(10)
        os._exit(11)

    reaped=False
    try:
        until=time.monotonic()+8
        data=b""
        while b"\n" not in data:
            remain=until-time.monotonic()
            require(remain>0,"ADMISSION_READ_TIMEOUT")
            readable,_,_=select.select([master],[],[],remain)
            require(bool(readable),"ADMISSION_READ_TIMEOUT")
            part=os.read(master,4096)
            require(bool(part),"PTY_CLOSED_BEFORE_SIGNED_ADMISSION")
            data+=part
        line=json.loads(data.splitlines()[0])
        require(line["no_recipient_wire_at_work"] and line["tty_producer"],"BAD_ADMISSION_WITNESS")
        os.close(master)
        master=None
        closed_ns=time.monotonic_ns()
        end=time.monotonic()+3
        while True:
            who,status=os.waitpid(pid,os.WNOHANG)
            if who:
                reaped=True
                break
            require(time.monotonic()<end,"TERMINAL_DISCONNECT_DID_NOT_END_PRODUCER")
            time.sleep(.01)
        require(os.waitstatus_to_exitcode(status)==-signal.SIGHUP,"FORCE_OR_OTHER_EXIT_IS_NOT_A_TTY_HANGUP")
        return line,closed_ns,pid
    finally:
        if master is not None:
            os.close(master)
        if not reaped:
            try:
                os.kill(pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.waitpid(pid,0)


def test(argv):
    os.umask(0o077)
    require(sys.flags.isolated and os.geteuid()>0,"ROOTLESS_DEV_ONLY")
    source,manifest,entry,harness=map(lambda x:Path(x).resolve(strict=True),argv)
    h=load_rehearsal(harness)
    lock=json.loads(manifest.read_text())
    need=lock["files"]
    runtime={k:v for k,v in need.items() if k not in h.OVERLAY}
    supplemental={k:v for k,v in need.items() if k in h.OVERLAY}
    with tempfile.TemporaryDirectory(prefix="m01-real-tty-disconnect-") as directory:
        work=Path(directory)
        pkg=work/h.NAME
        h.pkg(source,runtime,entry.read_bytes(),pkg)
        unpacked=work/"extract"
        subprocess.run(["/usr/bin/dpkg-deb","-x",pkg,unpacked],check=True)
        app=unpacked/h.DIR
        require(all(h.gb((app/p).read_bytes())==oid for p,oid in runtime.items()),"LOADED_PACKAGE_DRIFT")
        h.stage(source,supplemental,app)
        root=work/"data"
        reader=work/"recipient"
        control=work/"trusted-fixture-control"
        for path in (root,reader,control):
            path.mkdir(mode=0o700)
        proc=subprocess.Popen([sys.executable,"-IBS",SELF,"--timer",harness,app,root,control],
           start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
           cwd=app,env={"HOME":str(work),"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"})
        try:
            expire=time.monotonic()+4
            while not (control/"armed").exists():
                require(proc.poll() is None and time.monotonic()<expire,"TIMER_START_FAILED")
                time.sleep(.01)
            admission_result,closed,producer=admission(h,app,root,reader,control)
            try:
                out,err=proc.communicate(timeout=14)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.communicate()
                raise
            require(proc.returncode==0,err.decode(errors="replace")[-2000:] or "TIMER_FAILED")
            outcome=json.loads(out)
            require(outcome["armed_ns"]<admission_result["admitted_ns"]<closed<outcome["dispatch_ns"],
                "TIMER_DID_NOT_START_BEFORE_PRODUCER_OR_WAKE_AFTER_REAL_HUP")
            require(outcome["wake"]["verified"]==1 and outcome["wake"]["companions"]==["PRIVATE_COMPANION_CHECKPOINTED"]
                   and outcome["wake"]["recipient_authority_present"] is False,"UNATTENDED_WAKE_NOT_VERIFIED")
            require(outcome["worker_groups_cleaned"]==1,"WORKER_GROUP_REMAINS")
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGKILL)
                proc.communicate()
        # At this point no product-producing process and no source are available.
        shutil.rmtree(root/"mirror.git")
        used={producer,proc.pid}
        result=h.separate([harness,"--deliver",app,root,reader,admission_result["config_sha256"]],app,used)
        require(result["local_release_frames"]==1 and result["fixture_results"]==[7,19,3]
                and result["decisive_ref"]=="E04:1 TEST/FAIL","RECIPIENT_DID_NOT_RESUME")
        archive_sha=hashlib.sha256(pkg.read_bytes()).hexdigest()
    require(not work.exists(),"SCRATCH_REMAINS")
    print(json.dumps({
        "schema":"JARVIS-M01-REAL-PTY-LOSS-DEV/1","archive_sha256":archive_sha,
        "wake_commit":lock["wake_commit"],"producer_tty":True,"producer_exit":"SIGHUP (-1)",
        "scheduler_armed_before_admission":True,"worker_dispatched_after_pty_closed":True,
        "manual_worker_start_after_disconnect":False,
        "milliseconds_between_disconnect_and_dispatch":round((outcome["dispatch_ns"]-closed)/1.e6,3),
        "worker_result":outcome["wake"],"recipient_result":result,"all_scratch_removed":True,
        "real_service_manager":False,"persistent_reboot_test":False,"oracle_or_model":False,"route_created":False
    },sort_keys=True,indent=2))


if __name__=="__main__":
    if sys.argv[1:2]==["--timer"]:
        scheduler(*(Path(x).resolve(strict=True) for x in sys.argv[2:]))
    else:
        test(sys.argv[1:])
