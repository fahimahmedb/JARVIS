"""Authenticated fixture envelope for the existing M01 cold structural witness.

Verification is isolated from any host startup. It authenticates custody and
exact bytes, not the underlying login/boot events or a future operator grant.
"""
import hashlib
import json
import re

from cold_resume_evidence import Reject, check, fields, need, pin, us

DOMAIN = b"jarvis-m01-cold-resume-attestation/v1:"
KINDS = ("plan", "worker", "observer")
LIMIT = 8192


def canonical(obj):
    try:
        raw = json.dumps(obj, sort_keys=True, ensure_ascii=True,
                         separators=(",", ":"), allow_nan=False).encode("ascii")
    except (TypeError, ValueError, RecursionError):
        raise Reject("INVALID_ENVELOPE_ENCODING") from None
    need(0 < len(raw) <= LIMIT, "SIGNED_RECORD_TOO_LARGE")
    return raw


def digest(record):
    return hashlib.sha256(canonical(record)).hexdigest()


def message(kind, claims):
    need(kind in KINDS, "UNKNOWN_SIGNING_ROLE")
    return DOMAIN + kind.encode("ascii") + b"\n" + canonical(claims)


def authenticate(kind, envelope, verify):
    fields(envelope, "claims signature")
    body = fields(envelope["claims"],
                  "record chronology plan_sha256 worker_sha256" if kind == "observer" else "record")
    signature = envelope["signature"]
    need(type(signature) is str and re.fullmatch(r"[a-f0-9]{128}", signature) is not None,
         "INVALID_SIGNATURE_ENCODING")
    need(verify(message(kind, body), bytes.fromhex(signature)) is True, "INVALID_ROLE_SIGNATURE")
    return body


def check_chronology(plan, worker, observation, timeline, work_pass):
    """Match the signed observer chronology, not wall time inferred from file mtimes."""
    fields(timeline, "trigger_wall_us authority_check_wall_us commit_wall_us readback_wall_us readback_mono_us")
    staged = us(observation["stage_wall_us"])
    trigger = us(timeline["trigger_wall_us"])
    auth = us(timeline["authority_check_wall_us"])
    deadline = us(plan["planned_expiry_wall_us"])
    need(staged <= trigger <= auth == us(observation["work_wall_us"]),
         "SIGNED_AUTHORITY_CHECK_TIME_NOT_BOUND")
    if not work_pass:
        need(all(timeline[k] is None for k in ("commit_wall_us", "readback_wall_us", "readback_mono_us")),
             "REFUSAL_CANNOT_CLAIM_COMMIT_OR_READBACK")
        return
    commit = us(timeline["commit_wall_us"])
    readback = us(timeline["readback_wall_us"])
    need(auth <= commit <= readback, "SIGNED_COMMIT_AND_READBACK_OUT_OF_ORDER")
    need(commit < deadline, "COLD_COMMIT_AT_OR_AFTER_EXPIRY")
    need(readback < deadline, "COLD_READBACK_AT_OR_AFTER_EXPIRY")
    mono = us(timeline["readback_mono_us"])
    need(us(worker["finish_us"]) <= mono <= us(observation["covered_end_us"]),
         "READBACK_OUTSIDE_OBSERVER_COVERAGE")


def check_signed(plan, worker, observer, *, trusted_plan, trusted_worker, trusted_observer):
    """Callers configure three existing independent, pinned verifier callbacks.

    A key file, role or trust pin is never taken from an evidence envelope.
    The observer binds the exact plan and worker records instead of repeating
    only a task ID. No authorization is produced for any execution.
    """
    trusted = (trusted_plan, trusted_worker, trusted_observer)
    key_pins = [pin(getattr(verifier, "public_key_sha256", None)) for verifier in trusted]
    need(len(set(key_pins)) == len(KINDS), "SIGNING_ROLES_NOT_INDEPENDENT")
    actors = [authenticate(name, env, verify)
              for name, env, verify in zip(KINDS, (plan, worker, observer), trusted)]
    p, w, o = actors
    need(pin(o["plan_sha256"]) == digest(p["record"]), "OBSERVER_PLAN_BYTES_DO_NOT_MATCH")
    need(pin(o["worker_sha256"]) == digest(w["record"]), "OBSERVER_WORKER_BYTES_DO_NOT_MATCH")
    proof = check(p["record"], w["record"], o["record"])
    check_chronology(p["record"], w["record"], o["record"], o["chronology"], proof["work_pass"])
    return {"result": proof["result"], "mode": proof["mode"], "work_pass": proof["work_pass"],
            "signatures_verified": True, "exact_plan_and_worker_bound_to_observer": True,
            "signed_chronology_checked": True, "host_event_verified_by_this_check": False,
            "authorizes_startup": False}
