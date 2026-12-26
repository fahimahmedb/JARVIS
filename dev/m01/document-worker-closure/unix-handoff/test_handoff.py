"""Pinned M01/M03 fixture -> exact M05 guard -> actual unnamed Unix socket."""

from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from single_send import SingleSend,CannotEmit,MAX_FRAME

REV="7354bf88426ca349b01f10253039593ff5230131"
M01="69c563b24d2f38fb39428df4cdb7d8fe842b4a8f"
M05="6260ed49d8c45142cf24afdc35cd5a9580bc3287"
P1={"probe_document_worker.py":"fda682b29194d3d92615ad0c236d04d1df4eeb5e",
    "fixture_worker.py":"cdf0ff0ee57c4a0d47a63664874a6830a89ab336",
    "pins-after.json":"aa668c9b459259034e3a37542df24fbb060f7cb8"}
P5={"dev/m05/lease-readback/native_release.py":"cc66fa5029b8973f88211dc3fa2dd65f94645be1",
    "dev/m05/lease-readback/render_lease_document_check.py":"0df0ba972d327a0a3b94cc31602529face4da2aa",
    "dev/m05/mobile_readback_response.py":"fc3a808858284451b6722cd4bb9427c0da970799"}


def need(condition,message="FIXTURE_ASSERTION"):
    if not condition:
        raise AssertionError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exact(root,path,oid):
    p=root/path
    need(p.is_file() and p==p.resolve(),"UNPINNED_SOURCE_PATH")
    data=p.read_bytes()
    need(hashlib.sha1(b"blob "+str(len(data)).encode()+b"\x00"+data).hexdigest()==oid,"BLOB_MISMATCH")
    return data


def load(concrete,path):
    spec=importlib.util.spec_from_file_location(concrete,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[concrete]=module
    spec.loader.exec_module(module)
    return module


def observe(fd,lose_ack):
    # This process has only its inherited endpoint. No DB, IO route or credential is needed.
    need(os.getpgrp()==os.getpid() and not any(os.isatty(i) for i in (0,1,2)))
    with socket.socket(fileno=fd) as peer:
        peer.settimeout(4)
        wire,_,flags,_=peer.recvmsg(MAX_FRAME)
        need(wire and not flags & socket.MSG_TRUNC,"TRUNCATED_RECORD")
        head,body=wire.split(b"\r\n\r\n",1)
        status,*raw=head.split(b"\r\n")
        headers={k.lower():v.strip() for k,v in
                 (line.split(b":",1) for line in raw)}
        need(status==b"HTTP/1.1 200 OK" and len(raw)==len(headers)
             and int(headers[b"content-length"])==len(body)
             and b"no-store" in headers[b"cache-control"],"FRAME_SYNTAX")
        second=peer.recv(MAX_FRAME)
        need(second==b"","MORE_THAN_ONE_RECORD")
    if lose_ack:
        # Simulate closing after parse but before handing back an acknowledgment.
        raise SystemExit(9)
    print(json.dumps({"frame_sha256":sha(wire),"body_sha256":sha(body),
                      "complete_records":1,"clean_eof":True}))


def prepare_store(h,f,image,work,source01):
    state=work/"dev-state"
    state.mkdir(mode=0o700)
    request,_=h.prepare(f,state/"synthetic",h.SIZES)
    f._command([f.GIT,"-c","protocol.file.allow=always","clone","--bare","--no-local",
                str(state/"synthetic"),str(state/"git-bare")])
    shutil.rmtree(state/"synthetic")
    (state/"fixtures").mkdir(mode=0o700)
    db=state/"native.db"
    with f.Store(db,state/"fixtures",create=True):
        pass
    s=db.stat()
    (state/"state.json").write_text(f.canonical(dict(db_identity=[s.st_dev,s.st_ino],request=request,
                                                    bare=True,scope_sizes=True,max_file_bytes=661023)))
    with tempfile.TemporaryDirectory(prefix="keys-",dir=work) as secret:
        owner=f.setup_key(Path(secret),state/"owner.public.pem","owner")
        recv=f.setup_key(Path(secret),state/"recipient.public.pem","recipient")
        (state/"owner.approval").write_bytes(f.signed(owner,f.claims("admit",request)))
        read=f.signed(recv,f.claims("read",request))
    conf=dict(schema="JARVIS-M01-DOC-WORKER-DEV/1",uid=os.geteuid(),
              database_device_inode=[s.st_dev,s.st_ino],
              owner_key_sha256=f.make_verifier(state/"owner.public.pem").public_key_sha256,
              recipient_key_sha256=f.make_verifier(state/"recipient.public.pem").public_key_sha256,
              audience=f.AUDIENCE,request=request,max_file_bytes=661023)
    raw=(json.dumps(conf,sort_keys=True)+"\n").encode()
    (state/"worker.json").write_bytes(raw)
    pin=sha(raw)
    output,accepted=h.invoke([source01/"probe_document_worker.py","--child","submit",image,state],work)
    need(accepted["process_group_clean"] and json.loads(output)["refused"] is None
         and json.loads((state/"submitted.json").read_text())["status"]=="PENDING")
    (state/"owner.approval").unlink()
    output,worker=h.invoke([image/"fixture_worker.py","wake","--dev-state",state,"--configuration-sha256",pin],work)
    observed=json.loads(output)
    need(worker["process_group_clean"] and observed["verified"]==1 and observed["phase"]=="EXITED")
    return state,read,pin,{accepted["pid"],worker["pid"]}


def consumer(peer,work,mode):
    return subprocess.Popen([sys.executable,"-IBS",str(Path(__file__).resolve()),"--read-child",
        str(peer.fileno()),mode],pass_fds=(peer.fileno(),),start_new_session=True,stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=work,env={"PATH":"/usr/bin:/bin","HOME":str(work)})


def check_child(p,expected):
    try:
        try:
            output,err=p.communicate(timeout=6)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()
            raise
        need(p.returncode==expected,err.decode(errors="replace")[-200:])
        try:
            os.killpg(p.pid,0)
        except ProcessLookupError:
            pass
        else:
            raise AssertionError("CHILD_NOT_CLEAN")
        return output
    finally:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGKILL)
            p.communicate()


def no_retry(route,recipient,prepared,send,m5):
    try:
        route.handoff(recipient,prepared,send.emit)
    except m5.AlreadyHandedOff:
        need(send.kernel_sends==1)
    else:
        raise AssertionError("REPEATED_HANDOFF_WAS_EMITTED")


def cases(h,f,fw,m5,state,pin,signed_read,work,used):
    db=state/"native.db"
    before=db.read_bytes()
    cfg=fw.read_config(state/"worker.json",pin)
    ctrl=fw.controller(state,cfg)
    task,recipient=ctrl.task_id,cfg["request"]["recipient"]
    with f.Store(db,state/"fixtures") as view,f.Store(db,state/"fixtures") as fence:
        data=ctrl.read_result(view,signed_read)
        need(all(data["result"][k]==v for k,v in dict(documents=7,queries=19,matched_terms=7,
                    distinct_matched_lines=7,total_occurrences=14).items()),"PINNED_RECEIPT_COUNTS")
        owner=cfg["request"]
        secret=(task,data["receipt_sha256"],recipient,owner["repository"],owner["owner"],owner["commit"])
        current=m5.Grant(recipient,task,data["receipt_sha256"],1,signed_read)
        lock=threading.Lock()
        active=[current]

        @contextmanager
        def authority():
            with lock:
                yield active[0]

        route=m5.NativeRelease(ctrl,view,fence,locked_authority=authority,
                              max_receipt_age=90,max_prepared_age=10)
        expected=m5.RENDER(data,expected_task_id=task,expected_receipt=data["receipt_sha256"],
                           authorized=True,decision_first=True)
        proof={}
        for case in ("nominal","revoked_after_prepare","ack_lost"):
            transmit,receive=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
            with transmit,receive:
                p=consumer(receive,work,"LOST" if case=="ack_lost" else "ACK")
                try:
                    need(p.pid not in used)
                    used.add(p.pid)
                    receive.close()
                    active[0]=current
                    prepared=route.prepare(recipient)
                    if case=="revoked_after_prepare":
                        with lock:
                            active[0]=None
                    send=SingleSend(transmit,m5.HEADERS)

                    def guarded(status,headers,body):
                        need(lock.locked() and fence.db.in_transaction)
                        need(all(v.encode() not in body for v in secret),"PRIVATE_FIELDS_EXPOSED")
                        return send.emit(status,headers,body)

                    start=time.monotonic()
                    result=route.handoff(recipient,prepared,guarded)
                    elapsed=time.monotonic()-start
                    need(result["bytes_queued"]>0 and elapsed<0.7 and not lock.locked())
                    transmit.shutdown(socket.SHUT_WR)
                    output=check_child(p,9 if case=="ack_lost" else 0)
                    no_retry(route,recipient,prepared,send,m5)
                    if case=="ack_lost":
                        need(not output)
                        seen={"ack":"UNKNOWN","attempts":send.kernel_sends}
                    else:
                        observed=json.loads(output)
                        want=m5.UNAVAILABLE if case=="revoked_after_prepare" else expected
                        need(observed["body_sha256"]==sha(want))
                        seen={**observed,"preserved_recipient_view":case=="nominal",
                              "source_redacted":case=="revoked_after_prepare","attempts":send.kernel_sends}
                    proof[case]={**seen,"handoff_ms":round(elapsed*1000,3),"receiver_reaped":True}
                finally:
                    if p.poll() is None:
                        os.killpg(p.pid,signal.SIGKILL)
                        p.communicate()
        # A saturated queue is a real kernel refusal. No consumer drains it during the guard.
        transmit,receive=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with transmit,receive:
            transmit.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,16384)
            filled=0
            for _ in range(64):
                try:
                    # Use filler no larger than the minimum positive application's frame.
                    packet=b"x"*64
                    need(transmit.send(packet,socket.MSG_DONTWAIT)==len(packet))
                    filled+=1
                except BlockingIOError:
                    break
            else:
                raise AssertionError("DID_NOT_APPLY_KERNEL_BACKPRESSURE")
            need(filled>0)
            active[0]=current
            prepared=route.prepare(recipient)
            blocked=SingleSend(transmit,m5.HEADERS)
            start=time.monotonic()
            try:
                route.handoff(recipient,prepared,blocked.emit)
            except BlockingIOError:
                elapsed=time.monotonic()-start
            else:
                raise AssertionError("BACKPRESSURE_DID_NOT_REFUSE")
            need(elapsed<0.7 and not fence.db.in_transaction and not lock.locked())
            no_retry(route,recipient,prepared,blocked,m5)
            transmit.shutdown(socket.SHUT_WR)
            receive.settimeout(3)
            need(all(receive.recv(MAX_FRAME)==packet for _ in range(filled))
                 and receive.recv(MAX_FRAME)==b"","RESULT_LEAKED_TO_FULL_SOCKET")
            with f.Store(db,state/"fixtures") as writer,writer.tx():
                need(writer.db.in_transaction,"SQLITE_RESERVATION_NOT_RELEASED")
            proof["backpressure"]={"eagain":True,"handoff_ms":round(elapsed*1000,3),"attempts":blocked.kernel_sends,
                "queued_fixture_fillers":filled,"authorized_result_packets":0,"writer_again_available":True}

        status=view.status()
        need(len(status["tasks"])==len(status["receipts"])==1 and status["tasks"][0]["attempts"]==1)
        need(ctrl.read_result(view,signed_read)["receipt_sha256"]==data["receipt_sha256"])
    need(before==db.read_bytes(),"READBACK_WROTE_NATIVE_QUEUE")
    return proof,data["receipt_sha256"]


def run(argv):
    need(sys.flags.isolated and os.geteuid()>0)
    os.umask(0o077)
    ref03,ref01,overlay=map(lambda s:Path(s).resolve(strict=True),argv)
    for base,mapping in ((ref01,P1),(overlay,P5)):
        for path,oid in mapping.items():
            exact(base,path,oid)
    h=load("m01_pinned_probe",ref01/"probe_document_worker.py")
    pins=json.loads(exact(ref01,"pins-after.json",P1["pins-after.json"]))
    need(pins["candidate"]==REV)
    with tempfile.TemporaryDirectory(prefix="m01-nonblocking-handoff-") as directory:
        work=Path(directory)
        image=work/"image"
        h.stage(ref03,pins,image)
        entry=image/"fixture_worker.py"
        entry.write_bytes(exact(ref01,"fixture_worker.py",P1["fixture_worker.py"]))
        sys.path.insert(0,str(image))
        f=h.document_tool_open(image/h.TEST)
        fw=load("m01_pinned_worker",entry)
        m5=load("m05_pinned_release",overlay/"dev/m05/lease-readback/native_release.py")
        state,read,pin,used=prepare_store(h,f,image,work,ref01)
        cases_out,receipt=cases(h,f,fw,m5,state,pin,read,work,used)
    need(not work.exists())
    print(json.dumps({"schema":"JARVIS-M01-UNNAMED-UNIX-DELIVERY-DEV/1",
        "pinned_sources":{"M01":M01,"M03":REV,"M05":M05},"wire":"AF_UNIX/SOCK_SEQPACKET inherited fd",
        "clock":"wall milliseconds, cloud x86","scope":"synthetic fixed L06 only",
        "outer_session_authority":"synthetic server grant with a mutex",
        "inner_receipt_authority":"native Ed25519 and same Store verified",
        "receipt_sha256":receipt,"recipients":cases_out,"one_native_attempt":True,
        "distinct_clean_process_groups":len(used),"private_scratch_removed":True,
        "listener_or_tcp":False,"oracle_or_model":False,"real_gateway_or_device":False},
        sort_keys=True,indent=2))


if __name__=="__main__":
    if sys.argv[1:2]==["--read-child"]:
        observe(int(sys.argv[2]),sys.argv[3]=="LOST")
    else:
        run(sys.argv[1:])
