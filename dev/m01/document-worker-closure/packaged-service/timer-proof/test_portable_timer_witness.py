"""Pure receipts and the existing entry trigger; no systemd unit is started."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import portable_timer_witness as p
from timer_unit_entry import TIMER, trigger

root = Path(__file__).resolve().parent
raw_inv = "185d373d5a92a4db292cc8f6df040007"
scope_nonce = "732851e884abab3e84382c176dd88a32"
base = 291895741750
pin = "5" * 64
ids = dict(worker_pin="e" * 40, capsule_sha="6" * 64, receipt_sha="7" * 64)
meta = dict(TRIGGER_UNIT=TIMER, INVOCATION_ID=raw_inv, TRIGGER_TIMER_MONOTONIC_USEC=str(base+9_000_000))
closed = base+1_000_001
marker = dict(producer_exit="SIGHUP",closed_us=closed,config_sha256=pin,timer=TIMER)
entry = trigger(meta, marker, pin, base+9_020_000)
arm = dict(armed_seen_us=base+1_000_000, timer_due_us=base+8_990_000)
terminal = dict(observer_ready_us=base, timer_last_trigger_us=base+9_000_000,
                observed_us=base+9_200_000, observer_read_only=True, service_result="success",
                service_main_status="0", invocation_sha256=hashlib.sha256(raw_inv.encode()).hexdigest())

def make(a=arm, t=terminal, e=entry, c=closed, read=base+9_400_000, nonce=scope_nonce):
    return p.collect(a,t,e,c,read,nonce=nonce,**ids)

w = make()
intent = p.intent(scope_nonce,**ids)
expected = dict(expected_receipt=ids["receipt_sha"],expected_worker=ids["worker_pin"],
                expected_capsule=ids["capsule_sha"],expected_scope=intent["scope_id"])
def check(x=w, **overrides):
    return p.check(x, **(expected|overrides))

count = 0
def okay():
    global count
    z=check()
    assert z["arm_to_hangup_us"]==1 and z["hangup_to_trigger_us"]==7_999_999
    assert z["due_to_trigger_us"]==10_000 and z["trigger_to_worker_us"]==20_000
    assert z["terminal_to_readback_us"]==200_000 and not z["cold_boundary_proven"] and not z["authenticates_origin"]
    raw=json.dumps(w)+json.dumps(intent)
    for x in (scope_nonce,raw_inv,str(base),str(closed),terminal["invocation_sha256"],pin):
        assert x not in raw
    assert w["body"]["scope_id"]==intent["scope_id"]
    count+=1

def no(reason, fn):
    global count
    try:
        fn()
    except ValueError as exc:
        assert str(exc)==reason,(reason,str(exc))
        count+=1
    else:
        raise AssertionError(reason)

def resign(copy):
    copy["body_sha256"]=hashlib.sha256(p.canonical(copy["body"])).hexdigest()
    return copy

okay()
assert check()["expected_scope_checked"] is True
assert check(expected_scope=None)["expected_scope_checked"] is False
count+=1
no("CAUSAL_INVOCATION_MISMATCH",lambda:make(e=dict(entry,invocation_sha256="b"*64)))
no("CAUSAL_INVOCATION_MISMATCH",lambda:make(t=dict(terminal,invocation_sha256="a"*64)))
no("CAUSAL_TRIGGER_MISMATCH",lambda:make(e=dict(entry,timer_trigger_us=entry["timer_trigger_us"]+1)))
no("CAUSAL_EVENT_ORDER_NOT_PROVEN",lambda:make(c=arm["timer_due_us"]))
no("CAUSAL_EVENT_ORDER_NOT_PROVEN",lambda:make(a=dict(arm,timer_due_us=entry["timer_trigger_us"]+1)))
no("CAUSAL_EVENT_ORDER_NOT_PROVEN",lambda:make(read=terminal["observed_us"]-1))
no("CAUSAL_EVENT_ORDER_NOT_PROVEN",lambda:make(read=base+121_000_000))
no("CAUSAL_TERMINAL_NOT_SUCCESSFUL",lambda:make(t=dict(terminal,service_main_status="2")))
no("CAUSAL_TERMINAL_NOT_SUCCESSFUL",lambda:make(t=dict(terminal,observer_read_only=False)))
no("INVALID_MONOTONIC_VALUE",lambda:make(a=dict(arm,timer_due_us=True)))
no("WRONG_CAUSAL_TRIAL_SCOPE",lambda:check(make(nonce="a"*32)))
no("WRONG_CAUSAL_RECEIPT_OR_BUILD",lambda:check(expected_receipt="1"*64))
no("WRONG_CAUSAL_RECEIPT_OR_BUILD",lambda:check(expected_worker="1"*40))
no("WRONG_CAUSAL_RECEIPT_OR_BUILD",lambda:check(expected_capsule="1"*64))
v=deepcopy(w);v["body"]["scope_id"]="2"*64
no("CAUSAL_DIGEST_MISMATCH",lambda:check(v))
v=deepcopy(w);v["body"]["boundary"]="LAST_LOGOUT"
no("NOT_WARM_TIMER_SCOPE",lambda:check(resign(v)))
v=deepcopy(w);v["body"]["worker_exit"]=False
no("CAUSAL_TERMINAL_NOT_SUCCESSFUL",lambda:check(resign(v)))
v=deepcopy(w);v["body"]["offsets_us"]["timer_due_us"]="wrong"
no("INVALID_MONOTONIC_VALUE",lambda:check(resign(v)))
with tempfile.TemporaryDirectory(prefix="m01-portable-timer-proof-") as work:
    f=Path(work)/"receipt.json"
    f.write_text(json.dumps(w))
    argv=[sys.executable,"-IBS",str(root/"portable_timer_witness.py"),str(f),
          expected["expected_receipt"],expected["expected_worker"],expected["expected_capsule"],expected["expected_scope"]]
    accepted=subprocess.run(argv,capture_output=True,check=True,timeout=3)
    assert json.loads(accepted.stdout)==check()
    count+=1
    f.write_text('{"body":{},"body":{},"body_sha256":"dup"}')
    denied=subprocess.run(argv,capture_output=True,check=False,timeout=3)
    assert denied.returncode==2 and json.loads(denied.stdout)["result"]=="REJECT_CAUSAL_WITNESS"
    count+=1

print(json.dumps(dict(assertions=count,oracle_contacted=False,real_timers_started=0,
                      case="synthetic receipt + actual entry trigger function; no real SIGHUP or systemd"),sort_keys=True))
