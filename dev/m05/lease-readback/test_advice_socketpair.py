"""Replay the ACTUAL advised M05 frame over the exact M01 local transport.

Only an anonymous AF_UNIX pair and an inherited descriptor. No bind, listener,
real gateway, device, model, route or cross-project operation.
"""
from pathlib import Path
import hashlib
import json
import runpy
import socket
import sys
import tempfile

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[2]
sys.path[:0]=[str(REPO),str(HERE)]
from jarvis.authorized_advice_readback import advice_for_current
from native_release import NativeRelease, AlreadyHandedOff, HEADERS, UNAVAILABLE

PINS={"single_send.py":"3a2cc1a9ee010184de186a50a2a65caf1dcb9cda",
      "test_handoff.py":"19693e9e2f665aff537fc284e8571efea5fd8780"}
def exact(root):
    for path,sha in PINS.items():
        raw=(root/path).read_bytes()
        seen=hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()
        if seen!=sha:
            raise ValueError("M01 transport byte identity mismatch")
    return runpy.run_path(str(root/"test_handoff.py"))

def one(target, work, m01, mode, expected):
    def advice(ctrl,reader,fence,**kw):
        return advice_for_current(ctrl,reader,fence,checkpoint_dir=target.checkpoint,**kw)
    with target.store_class(target.db,target.stock) as view, target.store_class(target.db,target.stock) as fence:
        release=NativeRelease(target.controller,view,fence,locked_authority=target.lock,advice_for_current=advice,
                              max_receipt_age=110,max_prepared_age=4)
        stage=release.prepare(target.original.recipient)
        if mode=="REVOKED":
            with target.gate_mutex:
                target.permit=None
        sink,receiver=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with sink,receiver:
            child=m01["consumer"](receiver,work,"LOST" if mode=="LOST" else "ACK")
            receiver.close()
            wire=m01["SingleSend"](sink,HEADERS)
            try:
                reply=release.handoff(target.original.recipient,stage,wire.emit)
                if wire.kernel_sends!=1 or reply["bytes_queued"]<=len(expected):
                    raise AssertionError("not a single checked application frame")
                sink.shutdown(socket.SHUT_WR)
                reply=m01["check_child"](child,9 if mode=="LOST" else 0)
                if mode=="LOST":
                    try:
                        release.handoff(target.original.recipient,stage,wire.emit)
                    except AlreadyHandedOff:
                        assert wire.kernel_sends==1
                    else:
                        raise AssertionError("uncertain frame was resent")
                    return {"records_attempted":1,"confirmation":"UNKNOWN","resent":False}
                record=json.loads(reply)
                assert record["body_sha256"]==hashlib.sha256(expected).hexdigest()
                assert record["complete_records"]==1 and record["clean_eof"] is True
                return dict(records_attempted=1,exact_body=True,bytes_completely_parsed=True,
                            confirmation="LOCAL_CHILD_ONLY",private_fields=False)
            finally:
                with target.gate_mutex:
                    target.permit=target.original
                if child.poll() is None:
                    child.kill()
                    child.communicate()

def main():
    m01=exact(Path(sys.argv[1]).resolve(strict=True))
    m05=runpy.run_path(str(HERE/"test_authorized_advice_view.py"))
    with tempfile.TemporaryDirectory(prefix="m05-advice-socketpair-") as temp:
        base=Path(temp)
        p=base/"fixture"
        target=m05["Example"](p,m05["demo"](p,"contradiction","after"),"contradiction")
        wanted=target.serve()
        assert b"#avis-justification-2" in wanted and "Un résultat négatif".encode() in wanted
        assert target.original.task_id.encode() not in wanted and target.original.receipt_sha256.encode() not in wanted
        before=target.snapshot()
        cases={k:one(target,base,m01,k,v) for k,v in (("ADVICE",wanted),("REVOKED",UNAVAILABLE),("LOST",wanted))}
        assert target.snapshot()==before
    print(json.dumps({"scope":"DEV actual anonymous AF_UNIX to separate receiver, not current private/iPhone route",
         "M01":"7622726dd4aa34a5d7251046cb5c95171d433a28","cases":cases,"no_listener":True,
         "queue_unchanged":True,"freshly_opened_iPhone_route":False},sort_keys=True))

if __name__=="__main__":
    main()
