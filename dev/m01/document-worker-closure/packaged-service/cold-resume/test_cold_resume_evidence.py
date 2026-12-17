"""Only synthetic boundary records; no Oracle connection or runtime changes."""
import importlib.util
import json
from pathlib import Path

p=Path(__file__).resolve().with_name("cold_resume_evidence.py")
s=importlib.util.spec_from_file_location("cold",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

f=lambda c:c*64
plan=dict(trial_sha=f("1"),request_sha=f("2"),grant_sha=f("3"),store_sha=f("c"),worker_sha=f("4"),
          unit_sha=f("5"),expected_receipt_sha=f("6"),planned_expiry_wall_us=1000000000,mode="LAST_LOGOUT")
r={k:plan[k] for k in ("trial_sha","request_sha","grant_sha","store_sha","worker_sha","unit_sha")}
r.update(staged="PENDING_NO_PREBOUNDARY_ATTEMPT",outcome="SIGNED_RESULT",boot_sha=f("7"),
         invocation_sha=f("8"),start_us=11110000,finish_us=11120000,attempts=1,generation=1,receipts=1,
         receipt_sha=f("6"),reader_separate=True,signature_verified=True,source_removed_before_read=True,
         stop_at_read=False,files_read=7)
o=dict(trial_sha=f("1"),store_sha=f("c"),independent=True,qualification="CONTIGUOUS_FROM_OUTSIDE_TARGET_SESSIONS",
       covered_begin_us=1000,covered_end_us=11121000,first_login_us=11120100,last_logout_us=1000000,
       manager_inactive_us=11000000,effective_stop_delay_us=10000000,boot_before_sha=f("7"),
       boot_after_sha=f("7"),trigger_us=11100000,trigger_origin="AUTOMATIC_PRE_ADMITTED_START",
       invocation_sha=f("8"),old_worker_invocation_sha=f("d"),original_admission_persisted=True,planned_expiry_wall_us=1000000000,
       work_wall_us=900000000,stage_wall_us=800000000)

labels={}
def accepts(name,p,r,o,work=True):
    got=m.check(p,r,o)
    assert got["work_pass"] is work and got["authenticates_inputs"] is False
    labels[name]=got["result"]
def refuses(name,reason,p=plan,r=r,o=o):
    try:
        m.check(p,r,o)
    except m.Reject as exc:
        assert str(exc)==reason,(name,str(exc),reason)
        labels[name]=str(exc)
    else:
        raise AssertionError(name)

accepts("observer_outside_account_after_full_logout",plan,r,o)
reboot=dict(plan,mode="HOST_REBOOT")
observed_boot=dict(o,boot_before_sha=f("a"),covered_begin_us=0,
                 last_logout_us=None,manager_inactive_us=None,effective_stop_delay_us=None)
accepts("new_boot_then_automatic_work",reboot,r,observed_boot)
refuses("same_boot_reboot_label","BOOT_DID_NOT_CHANGE",p=reboot,o=dict(observed_boot,boot_before_sha=f("7")))
refuses("observer_started_too_late_after_boot","NO_OBSERVATION_FROM_NEW_BOOT",p=reboot,o=dict(observed_boot,covered_begin_us=1))
refuses("only_terminal_killed","ONLY_TERMINAL_CLOSE_OR_LOGOUT_GRACE_OBSERVED",o=dict(o,manager_inactive_us=1010000))
refuses("observer_starts_after_logout","OBSERVATION_STARTED_AFTER_LOGOUT",o=dict(o,covered_begin_us=o["last_logout_us"]+1))
refuses("same_uid_wrapper_used_as_observer","OBSERVER_MAY_HAVE_STARTED_OR_MISSED_THE_SERVICE",o=dict(o,independent=False))
refuses("journal_silence_not_continuous_coverage","OBSERVER_MAY_HAVE_STARTED_OR_MISSED_THE_SERVICE",o=dict(o,qualification="JOURNAL_ONLY"))
refuses("later_login_start","RELOGIN_MAY_HAVE_STARTED_OR_FINISHED_THE_WORK",o=dict(o,first_login_us=r["start_us"]))
refuses("login_while_worker_still_running","RELOGIN_MAY_HAVE_STARTED_OR_FINISHED_THE_WORK",o=dict(o,first_login_us=r["finish_us"]))
refuses("missing_or_manual_trigger","AUTOMATIC_POST_BOUNDARY_WORK_NOT_WITNESSED",o=dict(o,trigger_origin="MANUAL"))
refuses("observation_ended_before_commit","AUTOMATIC_POST_BOUNDARY_WORK_NOT_WITNESSED",o=dict(o,covered_end_us=r["finish_us"]-1))
refuses("old_worker_invocation","OLD_WORKER_INVOCATION_REUSED",o=dict(o,old_worker_invocation_sha=r["invocation_sha"]))
refuses("another_store_worker","WRONG_PRECOMMITTED_IDENTITY",r=dict(r,store_sha=f("b")))
refuses("another_store_observer","OBSERVER_FOR_ANOTHER_STORE",o=dict(o,store_sha=f("b")))
refuses("deadline_unilaterally_extended","GRANT_DEADLINE_CHANGED",o=dict(o,planned_expiry_wall_us=o["planned_expiry_wall_us"]+1))
refuses("renewed_generation","SINGLE_COMPLETED_ATTEMPT_NOT_WITNESSED",r=dict(r,generation=2))
refuses("another_attempts_receipt","WRONG_RESULT_RECEIPT",r=dict(r,receipt_sha=f("b")))
refuses("two_attempts","SINGLE_COMPLETED_ATTEMPT_NOT_WITNESSED",r=dict(r,attempts=2))
refuses("another_grant","WRONG_PRECOMMITTED_IDENTITY",r=dict(r,grant_sha=f("b")))
refuses("another_observer","OBSERVER_FOR_ANOTHER_TRIAL",o=dict(o,trial_sha=f("b")))
refuses("another_invocation","WRONG_UNIT_INVOCATION",r=dict(r,invocation_sha=f("b")))
refuses("reader_still_has_source","RECEIPT_NOT_INDEPENDENTLY_READ_BACK",r=dict(r,source_removed_before_read=False))
refuses("original_admission_not_persisted","ORIGINAL_ADMISSION_NOT_QUEUED_BEFORE_BOUNDARY",o=dict(o,original_admission_persisted=False))
refusal=dict(r,outcome="REFUSED_BEFORE_FILE",attempts=0,generation=0,receipts=0,files_read=0,receipt_sha=None)
timed_out=dict(o,work_wall_us=o["planned_expiry_wall_us"])
accepts("expiry_equal_refuse_without_read",plan,refusal,timed_out,work=False)
accepts("stop_after_boundary_refuse_without_read",plan,dict(refusal,stop_at_read=True),o,work=False)
refuses("expired_result_not_a_pass","AUTHORITY_REFUSAL_HAD_SIDE_EFFECT",o=timed_out)
refuses("expired_dossier_not_even_touched","AUTHORITY_REFUSAL_HAD_SIDE_EFFECT",r=dict(refusal,files_read=1),o=timed_out)
refuses("wallclock_rewind","WALL_TIME_OR_ORIGINAL_GRANT_INVALID",o=dict(o,work_wall_us=o["stage_wall_us"]-1))
refuses("string_in_numeric_field","INVALID_TIMESTAMP_OR_COUNT",o=dict(o,first_login_us="none"))
print(json.dumps(dict(assertions=len(labels),checks=labels,oracle_or_restart=False,authenticates_host=False),indent=2,sort_keys=True))
