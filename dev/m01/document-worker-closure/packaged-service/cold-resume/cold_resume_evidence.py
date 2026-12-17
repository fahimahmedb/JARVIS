"""Pure test-fixture witness comparator; no journal, systemd, network or host I/O.

Use only *after* verifying provenance from an independent observer. Never
treat a locally fabricated JSON document as evidence of an Oracle reboot.
"""
import json
from pathlib import Path
import re
import sys

SCHEMA="JARVIS-M01-COLD-RESUME-STRUCTURAL/1"


class Reject(ValueError):
    pass


def need(v,reason):
    if not v:
        raise Reject(reason)


def fields(obj,expected):
    need(type(obj) is dict and obj.keys()==set(expected.split()),"UNEXPECTED_RECORD_FIELDS")
    return obj


def pin(x):
    need(type(x) is str and re.fullmatch(r"[a-f0-9]{64}",x) and x!="0"*64,"INVALID_EVIDENCE_DIGEST")
    return x


def us(x):
    need(type(x) is int and 0<=x<2**63,"INVALID_TIMESTAMP_OR_COUNT")
    return x


def check(plan,report,observer):
    """Match three separately obtained, already authenticated inputs.

    This compares a pre-committed scope and a worker report against a distinct
    observer timeline. It does not authenticate the recorder or its sources.
    """
    fields(plan,"trial_sha request_sha grant_sha store_sha worker_sha unit_sha expected_receipt_sha planned_expiry_wall_us mode")
    fields(report,"trial_sha request_sha grant_sha store_sha worker_sha unit_sha staged "
                  "outcome boot_sha invocation_sha start_us finish_us "
                  "attempts generation receipts receipt_sha reader_separate signature_verified "
                  "source_removed_before_read stop_at_read files_read")
    fields(observer,"trial_sha store_sha independent qualification "
                    "covered_begin_us covered_end_us first_login_us "
                    "last_logout_us manager_inactive_us effective_stop_delay_us "
                    "boot_before_sha boot_after_sha trigger_us trigger_origin "
                    "invocation_sha old_worker_invocation_sha original_admission_persisted planned_expiry_wall_us "
                    "work_wall_us stage_wall_us")
    for k in ("trial_sha","request_sha","grant_sha","store_sha","worker_sha","unit_sha"):
        need(pin(plan[k])==pin(report[k]),"WRONG_PRECOMMITTED_IDENTITY")
    need(pin(observer["trial_sha"])==plan["trial_sha"],"OBSERVER_FOR_ANOTHER_TRIAL")
    need(pin(observer["store_sha"])==plan["store_sha"],"OBSERVER_FOR_ANOTHER_STORE")
    need(observer["independent"] is True and observer["qualification"]=="CONTIGUOUS_FROM_OUTSIDE_TARGET_SESSIONS",
         "OBSERVER_MAY_HAVE_STARTED_OR_MISSED_THE_SERVICE")
    need(observer["original_admission_persisted"] is True and report["staged"]=="PENDING_NO_PREBOUNDARY_ATTEMPT",
         "ORIGINAL_ADMISSION_NOT_QUEUED_BEFORE_BOUNDARY")
    mode=plan["mode"]
    before,after=map(pin,(observer["boot_before_sha"],observer["boot_after_sha"]))
    need(pin(report["boot_sha"])==after,"RESULT_FROM_WRONG_BOOT")
    if mode=="LAST_LOGOUT":
        need(before==after,"LOGOUT_PROOF_NOT_SAME_BOOT")
        last=us(observer["last_logout_us"])
        gone=us(observer["manager_inactive_us"])
        delay=us(observer["effective_stop_delay_us"])
        need(gone>=last+delay,"ONLY_TERMINAL_CLOSE_OR_LOGOUT_GRACE_OBSERVED")
        need(us(observer["covered_begin_us"])<=last,"OBSERVATION_STARTED_AFTER_LOGOUT")
        boundary=gone
    elif mode=="HOST_REBOOT":
        need(before!=after,"BOOT_DID_NOT_CHANGE")
        need(all(observer[k] is None for k in ("last_logout_us","manager_inactive_us","effective_stop_delay_us")),
             "WRONG_BOOT_BOUNDARY_FIELDS")
        need(us(observer["covered_begin_us"])==0,"NO_OBSERVATION_FROM_NEW_BOOT")
        boundary=0   # Old monotonic time is never compared to the new boot.
    else:
        raise Reject("NOT_A_COLD_BOUNDARY_TEST")
    start,finish,trigger=map(us,(report["start_us"],report["finish_us"],observer["trigger_us"]))
    need(observer["trigger_origin"]=="AUTOMATIC_PRE_ADMITTED_START"
         and boundary<trigger<=start<finish<=us(observer["covered_end_us"]),
         "AUTOMATIC_POST_BOUNDARY_WORK_NOT_WITNESSED")
    need(pin(report["invocation_sha"])==pin(observer["invocation_sha"]),"WRONG_UNIT_INVOCATION")
    previous=observer["old_worker_invocation_sha"]
    need(previous is None or pin(previous)!=report["invocation_sha"],"OLD_WORKER_INVOCATION_REUSED")
    first_login=observer["first_login_us"]
    need(first_login is None or us(first_login)>finish,"RELOGIN_MAY_HAVE_STARTED_OR_FINISHED_THE_WORK")
    stage_wall,work_wall,expires=map(us,(observer["stage_wall_us"],observer["work_wall_us"],observer["planned_expiry_wall_us"]))
    need(expires==us(plan["planned_expiry_wall_us"]),"GRANT_DEADLINE_CHANGED")
    need(stage_wall<expires and stage_wall<=work_wall,"WALL_TIME_OR_ORIGINAL_GRANT_INVALID")
    attempts,generation,receipts,reads=map(us,(report["attempts"],report["generation"],report["receipts"],report["files_read"]))
    outcome=report["outcome"]
    if work_wall>=expires or report["stop_at_read"] is True:
        need(outcome=="REFUSED_BEFORE_FILE" and attempts==generation==receipts==reads==0 and report["receipt_sha"] is None,
             "AUTHORITY_REFUSAL_HAD_SIDE_EFFECT")
        return {"result":"REFUSAL_WITNESS_STRUCTURALLY_MATCHES","mode":mode,"work_pass":False,"authenticates_inputs":False}
    need(report["stop_at_read"] is False and outcome=="SIGNED_RESULT" and attempts==generation==receipts==1 and reads>0,
         "SINGLE_COMPLETED_ATTEMPT_NOT_WITNESSED")
    need(pin(report["receipt_sha"])==pin(plan["expected_receipt_sha"]),"WRONG_RESULT_RECEIPT")
    need(all(report[x] is True for x in ("reader_separate","signature_verified","source_removed_before_read")),
         "RECEIPT_NOT_INDEPENDENTLY_READ_BACK")
    return {"result":"RESUME_WITNESS_STRUCTURALLY_MATCHES","mode":mode,"work_pass":True,"authenticates_inputs":False}


def bounded_json(path):
    def no_dupes(pairs):
        out={}
        for k,v in pairs:
            need(k not in out,"DUPLICATE_OBJECT_KEY")
            out[k]=v
        return out
    with Path(path).open("rb") as f:
        raw=f.read(8193)
    need(0<len(raw)<=8192,"EVIDENCE_RECORD_TOO_LARGE")
    return json.loads(raw,object_pairs_hook=no_dupes)


if __name__=="__main__":
    try:
        need(len(sys.argv)==4,"NEEDS_SEPARATE_PLAN_WORKER_AND_OBSERVER")
        result=check(*(bounded_json(path) for path in sys.argv[1:]))
        print(json.dumps({"schema":SCHEMA,**result},sort_keys=True))
    except (ValueError,OSError) as exc:
        print(json.dumps({"schema":SCHEMA,"result":"REJECT",
            "reason":str(exc) if isinstance(exc,Reject) else "UNREADABLE_EVIDENCE"},sort_keys=True))
        raise SystemExit(2)
