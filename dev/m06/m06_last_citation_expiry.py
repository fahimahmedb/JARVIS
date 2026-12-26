"""Independent M06 DEV acceptance: a read grant expiring after the last citation.

Run from the root of the pinned M03/M04/M05 synthetic source closure. No transport
or device. Only the test process's wall clock is advanced; all auth is genuine
fixture Ed25519 and the M03/M04 proof is recovered from the real fixture Store.
"""
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/"dev/m05/lease-readback"))
from test_authorized_advice_view import Example, demo, S, COUNTS
from native_release import NativeRelease, AlreadyHandedOff, HEADERS, UNAVAILABLE
from jarvis.authorized_advice_readback import BOUND, advice_for_current


def require(condition):
    if not condition:
        raise AssertionError("independent window test failed")


def main():
    with tempfile.TemporaryDirectory(prefix="m06-late-citation-expiry-") as p:
        scope=Path(p).resolve()
        target=scope/"admitted"
        example=Example(target,demo(target,"nominal","after"),"nominal")
        original=example.snapshot()
        baseline=example.serve()
        require(COUNTS.findall(baseline)==[b"7",b"19",b"3",b"3",b"3"])
        require(b'href="#avis-justification-1"' in baseline and b'href="#avis-justification-2"' not in baseline)
        expires=json.loads(example.original.signed_read)["claims"]["expires_at"]
        wall=[time.time()]
        calls=[0]
        events=[]
        frames=[]
        with ExitStack() as paths:
            reader=paths.enter_context(example.store_class(example.db,example.stock))
            fence=paths.enter_context(example.store_class(example.db,example.stock))
            def observe(ctrl, view, transaction, **auth):
                calls[0]+=1
                current_pass=calls[0]
                r=advice_for_current(ctrl,view,transaction,checkpoint_dir=target,**auth)
                require(r.status==BOUND)
                def exact_citation(source,line):
                    claim=r.resolve(source,line)
                    events.append((current_pass,source,line,claim["constat"]))
                    if current_pass==2:
                        # First and last nominal citation is already legitimate.
                        # Move exactly to the signed expiry only IN this test
                        # before M05's final guarded handoff.
                        wall[0]=float(expires)
                    return claim
                return replace(r,resolve=exact_citation)
            with patch.object(time,"time",side_effect=lambda:wall[0]):
                egress=NativeRelease(example.controller,reader,fence,locked_authority=example.lock,
                    advice_for_current=observe,max_receipt_age=110,max_prepared_age=4,wall_time=lambda:wall[0])
                prepared=egress.prepare(S)
                require(wall[0]<expires and len(events)==1)
                def emit(status, fields, body):
                    require(status==200 and fields==HEADERS)
                    frames.append(body)
                egress.handoff(S,prepared,emit)
                try:
                    egress.handoff(S,prepared,emit)
                except AlreadyHandedOff:
                    pass
                else:
                    raise AssertionError("the spent preparation was handed off twice")
        require(events==[(1,"E03",2,"PASS"),(2,"E03",2,"PASS")])
        require(calls==[2] and wall[0]==expires and frames==[UNAVAILABLE])
        require(COUNTS.findall(frames[0])==[] and b"#avis-justification-" not in frames[0])
        require(example.snapshot()==original)
        print(json.dumps({"scope":"SYNTHETIC_LATE_CRYPTOGRAPHIC_READ_EXPIRY_AFTER_LAST_CITATION",
                          "genuine_admission_and_readback":True,"controlled_time_advance":True,
                          "before_prepared_body_advice":True,"last_verified_citation_precedes_expiry":True,
                          "emitted_frames":1,"neutral":True,"neutral_sha256":hashlib.sha256(frames[0]).hexdigest(),
                          "disclosed_advice_or_counts":False,"second_handoff":False,"unchanged_sqlite":True,
                          "real_route_or_device":False,"model_or_oracle":False},sort_keys=True))


if __name__=="__main__":
    main()
