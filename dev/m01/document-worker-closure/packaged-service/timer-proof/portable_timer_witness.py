"""Portable, expurgated causal proof for one warm Linux user-manager timer.

Independent readers can check relative event order and matching subject.
A content digest here is not a trusted signature nor an observation on ARM.
"""
import hashlib
import json
from pathlib import Path
import re
import sys

SCHEMA = "JARVIS-M01-NATIVE-TIMER-CAUSAL/1"
BASIS = "MONOTONIC_US_SINCE_OBSERVER_READY_SAME_BOOT"
DOMAIN = b"jarvis.m01.timer.causal/v1:"
OFFSETS = (
    "observer_ready_us", "timer_armed_us", "producer_reaped_us", "timer_due_us",
    "manager_trigger_us", "worker_reported_trigger_us", "worker_entered_us",
    "observer_saw_terminal_us", "controller_saw_readback_us",
)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def match_fields(value, keys):
    need(type(value) is dict and value.keys() == set(keys), "UNEXPECTED_CAUSAL_FIELDS")


def exact_hex(value, size):
    return type(value) is str and re.fullmatch(r"[a-f0-9]{%d}" % size, value) is not None and value != "0" * size


def micros(value):
    need(type(value) is int and 0 <= value < 2**63, "INVALID_MONOTONIC_VALUE")
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def scoped(label, nonce, value=b""):
    return hashlib.sha256(DOMAIN + label + b"\x00" + bytes.fromhex(nonce) + value).hexdigest()


def intent(nonce, *, worker_pin, capsule_sha, receipt_sha):
    """Opaque trial pin for an independent reader to freeze before arming."""
    need(exact_hex(nonce, 32), "INVALID_CAUSAL_SCOPE_SECRET")
    need(exact_hex(worker_pin, 40) and exact_hex(capsule_sha, 64) and exact_hex(receipt_sha, 64),
         "INVALID_CAUSAL_EXPECTED_PINS")
    return {"schema": "JARVIS-M01-NATIVE-TIMER-INTENT/1", "scope_id": scoped(b"scope", nonce),
            "worker_pin": worker_pin, "capsule_sha256": capsule_sha,
            "expected_receipt_sha256": receipt_sha, "boundary": "SYNTHETIC_PRODUCER_SIGHUP"}


def check(witness, *, expected_receipt, expected_worker, expected_capsule, expected_scope=None):
    """Check calculations/identity, not authenticity of inputs or cold boot."""
    match_fields(witness, ("body", "body_sha256"))
    b = witness["body"]
    match_fields(b, ("schema", "clock", "boundary", "scope_id", "worker_pin", "capsule_sha256",
                     "same_native_receipt_sha256", "manager_invocation_scope", "worker_invocation_scope",
                     "worker_exit", "observer_read_only", "offsets_us"))
    need(witness["body_sha256"] == hashlib.sha256(canonical(b)).hexdigest(), "CAUSAL_DIGEST_MISMATCH")
    need(b["schema"] == SCHEMA and b["clock"] == BASIS and b["boundary"] == "SYNTHETIC_PRODUCER_SIGHUP",
         "NOT_WARM_TIMER_SCOPE")
    need(exact_hex(b["scope_id"], 64) and (expected_scope is None or b["scope_id"] == expected_scope),
         "WRONG_CAUSAL_TRIAL_SCOPE")
    need(all(exact_hex(b[k], n) and b[k] == wanted for k, n, wanted in (
         ("worker_pin", 40, expected_worker), ("capsule_sha256", 64, expected_capsule),
         ("same_native_receipt_sha256", 64, expected_receipt))), "WRONG_CAUSAL_RECEIPT_OR_BUILD")
    need(exact_hex(b["manager_invocation_scope"], 64)
         and b["manager_invocation_scope"] == b["worker_invocation_scope"], "CAUSAL_INVOCATION_MISMATCH")
    need(type(b["worker_exit"]) is int and b["worker_exit"] == 0 and b["observer_read_only"] is True,
         "CAUSAL_TERMINAL_NOT_SUCCESSFUL")
    o = b["offsets_us"]
    match_fields(o, OFFSETS)
    ready, armed, closed, due, at, reported, enter, terminal, readback = [micros(o[k]) for k in OFFSETS]
    need(ready == 0 < armed < closed < due <= at <= enter <= terminal <= readback <= 120_000_000,
         "CAUSAL_EVENT_ORDER_NOT_PROVEN")
    need(reported == at, "CAUSAL_TRIGGER_MISMATCH")
    return {"same_invocation_fields": True, "expected_scope_checked": expected_scope is not None,
            "arm_to_hangup_us": closed - armed,
            "hangup_to_trigger_us": at - closed, "due_to_trigger_us": at - due,
            "trigger_to_worker_us": enter - at, "terminal_to_readback_us": readback - terminal,
            "authenticates_origin": False, "cold_boundary_proven": False}


def collect(arm, terminal, entry, closed_us, readback_us, *, nonce,
            worker_pin, capsule_sha, receipt_sha):
    """Discard absolute clocks, raw invocation identity and the ownership nonce."""
    need(exact_hex(nonce, 32), "INVALID_CAUSAL_SCOPE_SECRET")
    need(entry["event"] == "NATIVE_TIMER_TRIGGER"
         and terminal["service_result"] == "success" and terminal["service_main_status"] == "0",
         "CAUSAL_TERMINAL_NOT_SUCCESSFUL")
    obs, unit = terminal["invocation_sha256"], entry["invocation_sha256"]
    need(exact_hex(obs, 64) and exact_hex(unit, 64), "INVALID_CAUSAL_INVOCATION")
    events = [terminal["observer_ready_us"], arm["armed_seen_us"], closed_us, arm["timer_due_us"],
              terminal["timer_last_trigger_us"], entry["timer_trigger_us"], entry["worker_entered_us"],
              terminal["observed_us"], readback_us]
    stamp = [micros(v) for v in events]
    b = dict(schema=SCHEMA, clock=BASIS, boundary="SYNTHETIC_PRODUCER_SIGHUP", scope_id=scoped(b"scope", nonce),
             worker_pin=worker_pin, capsule_sha256=capsule_sha, same_native_receipt_sha256=receipt_sha,
             manager_invocation_scope=scoped(b"invocation", nonce, bytes.fromhex(obs)),
             worker_invocation_scope=scoped(b"invocation", nonce, bytes.fromhex(unit)),
             worker_exit=0, observer_read_only=terminal["observer_read_only"],
             offsets_us=dict(zip(OFFSETS, (v - stamp[0] for v in stamp))))
    witness = {"body":b, "body_sha256":hashlib.sha256(canonical(b)).hexdigest()}
    check(witness, expected_receipt=receipt_sha, expected_worker=worker_pin, expected_capsule=capsule_sha)
    return witness


def external_json(path):
    def no_dupes(pairs):
        d={}
        for k,v in pairs:
            need(k not in d, "DUPLICATE_CAUSAL_FIELD")
            d[k]=v
        return d
    with Path(path).open("rb") as f:
        raw = f.read(8193)
    need(0 < len(raw) <= 8192, "CAUSAL_INPUT_BOUND_EXCEEDED")
    return json.loads(raw, object_pairs_hook=no_dupes)


if __name__ == "__main__":
    try:
        need(len(sys.argv) in (5, 6), "NEED_WITNESS_RECEIPT_WORKER_AND_CAPSULE")
        _, witness, receipt, worker, capsule, *tail = sys.argv
        print(json.dumps(check(external_json(witness), expected_receipt=receipt, expected_worker=worker,
                               expected_capsule=capsule, expected_scope=tail[0] if tail else None), sort_keys=True))
    except (ValueError, OSError, TypeError, RecursionError):
        print(json.dumps({"result":"REJECT_CAUSAL_WITNESS","authenticates_origin":False,"cold_boundary_proven":False}))
        raise SystemExit(2)
