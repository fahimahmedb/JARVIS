"""M06 independent real local backpressure with the exact advised frame.

This neither starts a listener nor creates an execution capability. It checks
whether an actual kernel refusal releases the already-authorized queue lock,
and whether a fresh sink could accidentally receive the same spent preparation.
"""
from contextlib import contextmanager, ExitStack
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"dev/m05/lease-readback"))
from jarvis.authorized_advice_readback import advice_for_current
from native_release import NativeRelease, AlreadyHandedOff, HEADERS
from test_advice_socketpair import exact
from test_authorized_advice_view import Example, demo, S

FILLER=b"JARVIS-M06-SYNTHETIC-TEST-FILLER"


def need(condition):
    if not condition:
        raise AssertionError("independent local socket check failed")


def drain(fd, count):
    # Only the distinct child's inherited unnamed endpoint. No service state.
    with socket.socket(fileno=fd) as peer:
        peer.settimeout(4)
        for _ in range(count):
            body,_,flags,_=peer.recvmsg(16384)
            need(body==FILLER and not flags & socket.MSG_TRUNC)
        need(peer.recv(16384)==b"")
    print(json.dumps({"filler_records":count,"application_frames":0,"clean_eof":True},sort_keys=True))


def main():
    m01=exact(ROOT/"dev/m01/document-worker-closure/unix-handoff")
    with tempfile.TemporaryDirectory(prefix="m06-advised-backpressure-") as p:
        work=Path(p).resolve()
        target=work/"fixture"
        case=Example(target,demo(target,"contradiction","after"),"contradiction")
        positive=case.serve()
        need(b'#avis-justification-2' in positive and "Un résultat négatif".encode() in positive)
        initial=case.snapshot()
        seen=[]
        emitted_once=[]
        auth_depth=[0]

        @contextmanager
        def authority():
            with case.lock() as permit:
                auth_depth[0]+=1
                try:
                    yield permit
                finally:
                    auth_depth[0]-=1

        def advice(ctrl,reader,fence,**kw):
            return advice_for_current(ctrl,reader,fence,checkpoint_dir=target,**kw)

        with ExitStack() as stack:
            read=stack.enter_context(case.store_class(case.db,case.stock))
            fence=stack.enter_context(case.store_class(case.db,case.stock))
            sink,recv=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
            stack.enter_context(sink)
            stack.enter_context(recv)
            sink.setsockopt(socket.SOL_SOCKET,socket.SO_SNDBUF,16384)
            for _ in range(128):
                try:
                    need(sink.send(FILLER,socket.MSG_DONTWAIT)==len(FILLER))
                except BlockingIOError:
                    break
                seen.append(1)
            else:
                raise AssertionError("buffer was not full")
            need(len(seen)>0)
            release=NativeRelease(case.controller,read,fence,locked_authority=authority,
                advice_for_current=advice,max_receipt_age=110,max_prepared_age=4)
            ready=release.prepare(S)
            wire=m01["SingleSend"](sink,HEADERS)

            def actual_output(status,fields,body):
                need(status==200 and fields==HEADERS and body==positive)
                need(auth_depth[0]==1 and fence.db.in_transaction)
                emitted_once.append(hashlib.sha256(body).hexdigest())
                return wire.emit(status,fields,body)

            try:
                release.handoff(S,ready,actual_output)
            except BlockingIOError:
                pass
            else:
                raise AssertionError("the send should encounter true EAGAIN")
            need(wire.kernel_sends==len(emitted_once)==1 and not fence.db.in_transaction and auth_depth[0]==0)
            with case.store_class(case.db,case.stock) as second, second.tx():
                need(second.db.in_transaction)
            sink.shutdown(socket.SHUT_WR)
            child=subprocess.Popen([sys.executable,"-B",__file__,"drain",str(recv.fileno()),str(len(seen))],
                       pass_fds=(recv.fileno(),),stdin=subprocess.DEVNULL,stderr=subprocess.PIPE,stdout=subprocess.PIPE,
                       start_new_session=True)
            recv.close()
            try:
                message=m01["check_child"](child,0)
                view=json.loads(message)
                need(view=={"filler_records":len(seen),"application_frames":0,"clean_eof":True})
            finally:
                if child.poll() is None:
                    child.kill()
                    child.communicate()
            def forbidden(*_):
                # If preparation guards regress do not perform a second write.
                raise AssertionError("spent attempt reached another sink")
            try:
                release.handoff(S,ready,forbidden)
            except AlreadyHandedOff:
                pass
            else:
                raise AssertionError("spent attempt unexpectedly returned")
            need(wire.kernel_sends==1)
        need(case.snapshot()==initial)
        print(json.dumps({"scope":"ISOLATED_DEV_ADVISED_FRAME_LOCAL_BACKPRESSURE_ONLY",
                          "actual_eagain":True, "valid_advice_before_send":True,
                          "advised_body_sha256":emitted_once[0],
                          "kernel_send_attempts":1,"after_buffer_drained_attempt_refused_before_sink":True,
                          "same_native_queue":True,"queue_writer_available_again":True, "independent_receiver":view,
                          "model_or_oracle":False,"listener_or_real_gateway":False,"device_proof":False},
                        sort_keys=True))


if __name__=="__main__":
    if len(sys.argv)==4 and sys.argv[1]=="drain":
        drain(int(sys.argv[2]),int(sys.argv[3]))
    else:
        need(len(sys.argv)==1)
        main()
