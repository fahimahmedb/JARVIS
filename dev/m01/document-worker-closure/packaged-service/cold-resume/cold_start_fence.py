"""Pure pre-open fence for a synthetic, same-boot last-logout pilot.

No file, session, system unit or network manipulation here. It complements
the existing document admission/STOP checks and the post-attempt cold proof;
it does not authorize or establish the underlying live sources.
"""
import hashlib
import re

from cold_resume_attestation import canonical
from cold_resume_evidence import fields, need, pin, us

DOMAIN=b"jarvis-m01-cold-start-fence/v1:"
# A signed snapshot is only a tightly bounded precondition, not live coverage.
MAX_SNAPSHOT_AGE_US=5_000_000


def signed_bytes(role,claim):
    need(role in ("intent","outside_observer"),"UNKNOWN_COLD_START_ROLE")
    return DOMAIN+role.encode("ascii")+b"\n"+canonical(claim)


def signed_claim(role,envelope,verify):
    fields(envelope,"claim signature")
    s=envelope["signature"]
    need(type(s) is str and re.fullmatch(r"[a-f0-9]{128}",s) is not None,"INVALID_COLD_START_SIGNATURE")
    claim=envelope["claim"]
    need(verify(signed_bytes(role,claim),bytes.fromhex(s)) is True,"COLD_START_SIGNATURE_REJECTED")
    return claim


def uid(x):
    need(type(x) is int and 0<x<2**32,"INVALID_COLD_START_UID")
    return x


def check(plan_envelope,observer_envelope,runtime,*,trusted_plan, trusted_observer):
    """Callers pin separate keys and supply independently admitted runtime facts.

    Returns only a matched fixture precondition. Do not equate it with a
    deployment right, a real task permission, or a full no-relogin witness.
    """
    need(pin(getattr(trusted_plan,"public_key_sha256",None))!=
         pin(getattr(trusted_observer,"public_key_sha256",None)),"COLD_START_ROLES_MUST_DIFFER")
    p=fields(signed_claim("intent",plan_envelope,trusted_plan),
             "mode trial_sha boot_sha request_sha grant_sha store_sha unit_sha worker_sha target_uid observer_uid staged_wall_us expires_wall_us")
    o=fields(signed_claim("outside_observer",observer_envelope,trusted_observer),
             "plan_bytes_sha boot_sha observer_uid logind_covered target_sessions_open last_logout_us "
             "stop_delay_us manager_state manager_inactive_us sampled_mono_us sampled_wall_us")
    rt=fields(runtime,"mode trial_sha boot_sha request_sha grant_sha store_sha unit_sha worker_sha target_uid "
                      "trigger_origin trigger_mono_us before_open_mono_us before_open_wall_us "
                      "current_target_sessions current_logind_covered current_manager_state current_manager_inactive_us")
    need(p["mode"]==rt["mode"]=="LAST_LOGOUT_SAME_BOOT","WRONG_COLD_START_MODE")
    for k in ("trial_sha","boot_sha","request_sha","grant_sha","store_sha","unit_sha","worker_sha"):
        need(pin(p[k])==pin(rt[k]),"WRONG_FROZEN_FIXTURE_IDENTITY")
    need(pin(o["plan_bytes_sha"])==hashlib.sha256(canonical(p)).hexdigest()
         and pin(o["boot_sha"])==p["boot_sha"],"OBSERVER_NOT_BOUND_TO_FROZEN_PLAN")
    need(uid(rt["target_uid"])==uid(p["target_uid"]) and uid(o["observer_uid"])==uid(p["observer_uid"])!=p["target_uid"],
         "OBSERVER_OR_TARGET_UID_WRONG")
    need(o["logind_covered"] is True and us(o["target_sessions_open"])==0
         and rt["current_logind_covered"] is True and us(rt["current_target_sessions"])==0,"TARGET_HAS_SESSION_OR_COVERAGE_GAP")
    need(o["manager_state"]==rt["current_manager_state"]=="inactive", "TARGET_MANAGER_NOT_INACTIVE")
    last,delay,inactive,seen=map(us,(o["last_logout_us"],o["stop_delay_us"],o["manager_inactive_us"],o["sampled_mono_us"]))
    trigger,now=map(us,(rt["trigger_mono_us"],rt["before_open_mono_us"]))
    need(last+delay<=inactive<=seen<trigger<=now and now-seen<=MAX_SNAPSHOT_AGE_US
         and us(rt["current_manager_inactive_us"])==inactive,"INACTIVITY_NOT_FRESH_OR_TRIGGER_TOO_EARLY")
    need(rt["trigger_origin"]=="SYSTEM_MANAGER_COLD_FIXTURE_TIMER","WARM_OR_MANUAL_TRIGGER_REJECTED")
    staged,expiry,wall,wall_now=map(us,(p["staged_wall_us"],p["expires_wall_us"],o["sampled_wall_us"],rt["before_open_wall_us"]))
    need(staged<=wall<=wall_now<expiry and wall_now-wall<=MAX_SNAPSHOT_AGE_US,"COLD_START_AUTHORITY_TIME_INVALID")
    return {"fixture_precondition_matched":True,"observed_sample_age_us":now-seen,
            "startup_authorized_by_this_check":False,"document_opened_by_this_check":False,
            "requires_live_admission_and_stop_check":True,"requires_post_attempt_independent_proof":True}
