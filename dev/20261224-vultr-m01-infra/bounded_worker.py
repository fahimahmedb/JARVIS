"""Bounded subprocess worker runner for private stdio. No network here.
Timeout/STOP terminates the local process, not proof remote provider canceled.
"""
import os, subprocess, sys, time, hashlib
from pathlib import Path
import vultr_protocol as P
def run_child(worker:Path,worker_sha256:str,request:dict,*,fds:tuple[int,...],deadline:float,cancelled,clock=time.monotonic):
    p=Path(worker).resolve(strict=True)
    P.need(p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==worker_sha256,"WORKER_INTEGRITY")
    P.need(not cancelled() and clock()<deadline,"CANCEL_OR_DEADLINE")
    payload=P.canon(request).encode();P.need(len(payload)<=1024*1024,"WORKER_REQUEST_BOUND")
    # -I avoids inherited Python path/site user files; worker inserts only pinned sibling modules.
    # No credential env var, argv or proxy inheritance. Secret FD alone passed on POSIX.
    child=subprocess.Popen([sys.executable,"-I","-B",str(p)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,pass_fds=fds,cwd=str(p.parent),env={"PATH":"/usr/bin:/bin","LANG":"C.UTF-8"},start_new_session=True)
    try:
        first=True
        while True:
            P.need(not cancelled() and clock()<deadline,"WORKER_WALL_OR_STOP")
            try:
                out,err=child.communicate(input=payload if first else None,timeout=max(0.01,min(.10,deadline-clock())))
                break
            except subprocess.TimeoutExpired:first=False
        P.need(not cancelled() and clock()<deadline,"WORKER_WALL_OR_STOP")
        P.need(len(out)<=16*1024*1024 and len(err)<=1024*1024,"WORKER_OUTPUT_BOUND")
        P.need(child.returncode==0,"WORKER_FAILED")
        result=P.parse(out)
        P.need(result.get("ok") is True or (result.get("ok") is False and type(result.get("code")) is str),"WORKER_RESPONSE")
        if result.get("ok") is False:
            code=result["code"];P.need(bool(__import__("re").fullmatch("[A-Z0-9_]{1,120}",code)),"WORKER_ERROR_FORMAT")
            raise P.Stop(code)
        P.need(type(result.get("value")) is dict,"WORKER_RESPONSE")
        return result["value"]
    finally:
        if child.poll() is None:
            child.kill()
            try:child.communicate(timeout=1.)
            except subprocess.TimeoutExpired:pass
