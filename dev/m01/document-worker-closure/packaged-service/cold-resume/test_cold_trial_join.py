"""One DEV Ed25519 chain, with independently signed counterexamples."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import cold_resume_attestation as end
import cold_start_fence as start
import cold_trial_join as join
from cold_resume_evidence import Reject

dep = importlib.util.spec_from_file_location("verified_ed", Path(sys.argv[1]).resolve())
ed = importlib.util.module_from_spec(dep)
dep.loader.exec_module(ed)
f = lambda c: c * 64
trial = f("1")
boot = f("2")
begin = 800_000_000
initial = dict(mode="LAST_LOGOUT_SAME_BOOT", trial_sha=trial, boot_sha=boot,
               request_sha=f("3"), grant_sha=f("4"), store_sha=f("5"), unit_sha=f("6"),
               worker_sha=f("7"), target_uid=1001, observer_uid=1002, staged_wall_us=begin,
               expires_wall_us=begin+35_000_000)
outside = dict(boot_sha=boot, observer_uid=1002, logind_covered=True, target_sessions_open=0,
               last_logout_us=10_000_000, stop_delay_us=10_000_000, manager_state="inactive",
               manager_inactive_us=20_000_001, sampled_mono_us=20_100_000,
               sampled_wall_us=begin+20_100_000)
rt = {k:v for k,v in initial.items() if k not in ("staged_wall_us", "expires_wall_us", "observer_uid")}
rt.update(trigger_origin="SYSTEM_MANAGER_COLD_FIXTURE_TIMER", trigger_mono_us=20_300_000,
          before_open_mono_us=20_350_000, before_open_wall_us=begin+20_350_000,
          current_target_sessions=0, current_logind_covered=True, current_manager_state="inactive",
          current_manager_inactive_us=outside["manager_inactive_us"])
plan = {key:initial[key] for key in join.SUBJECT} | dict(mode="LAST_LOGOUT", expected_receipt_sha=f("b"),
                                                        planned_expiry_wall_us=initial["expires_wall_us"])
wr = {key:plan[key] for key in join.SUBJECT} | dict(
    staged="PENDING_NO_PREBOUNDARY_ATTEMPT", outcome="SIGNED_RESULT", boot_sha=boot,
    invocation_sha=f("8"), start_us=20_310_000, finish_us=20_520_000, attempts=1, generation=1,
    receipts=1, receipt_sha=f("b"), reader_separate=True, signature_verified=True,
    source_removed_before_read=True, stop_at_read=False, files_read=7)
ob = dict(trial_sha=trial, store_sha=f("5"), independent=True,
          qualification="CONTIGUOUS_FROM_OUTSIDE_TARGET_SESSIONS", covered_begin_us=100_000,
          covered_end_us=20_800_000, first_login_us=20_780_000, last_logout_us=10_000_000,
          manager_inactive_us=20_000_001, effective_stop_delay_us=10_000_000,
          boot_before_sha=boot, boot_after_sha=boot, trigger_us=20_300_000,
          trigger_origin="AUTOMATIC_PRE_ADMITTED_START", invocation_sha=f("8"),
          old_worker_invocation_sha=f("9"), original_admission_persisted=True,
          planned_expiry_wall_us=initial["expires_wall_us"], stage_wall_us=begin,
          work_wall_us=begin+20_360_000)
chrono = dict(trigger_wall_us=begin+20_300_000, authority_check_wall_us=ob["work_wall_us"],
              commit_wall_us=begin+20_490_000, readback_wall_us=begin+20_600_000,
              readback_mono_us=20_600_000)
outcomes = {}
old_accepted = []


def openssl(*cmd):
    subprocess.run(["/usr/bin/openssl", *map(str, cmd)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5,
                   env={"PATH":"/usr/bin:/bin", "LC_ALL":"C", "OPENSSL_CONF":"/dev/null"})


with tempfile.TemporaryDirectory(prefix="m01-synthetic-close-") as workdir:
    work = Path(workdir)
    priv = {k:work/(k+".private") for k in end.KINDS}
    pub = {k:work/(k+".public") for k in end.KINDS}
    for k in end.KINDS:
        openssl("genpkey", "-algorithm", "Ed25519", "-out", priv[k])
        openssl("pkey", "-in", priv[k], "-pubout", "-out", pub[k])
    trust = {"trusted_"+role:ed.make_verifier(pub[role]) for role in end.KINDS}

    def seal(role, message, body, field):
        work.joinpath("input").write_bytes(message)
        openssl("pkeyutl", "-sign", "-rawin", "-inkey", priv[role],
                "-in", work/"input", "-out", work/"signature")
        return {field:deepcopy(body), "signature":work.joinpath("signature").read_bytes().hex()}

    def records(i=initial, sm=outside, rt=rt, p=plan, w=wr, o=ob, tl=chrono,
                auth=20_360_000, commit=20_490_000):
        sm = dict(sm, plan_bytes_sha=end.digest(i))
        a = seal("plan", start.signed_bytes("intent", i), i, "claim")
        b = seal("observer", start.signed_bytes("outside_observer", sm), sm, "claim")
        pc, wc, oc = {"record":p}, {"record":w}, {
            "record":o, "chronology":tl, "plan_sha256":end.digest(p), "worker_sha256":end.digest(w)}
        e, h, k = tuple(seal(role, end.message(role, body), body, "claims")
                        for role, body in zip(end.KINDS, (pc, wc, oc), strict=True))
        collection = (a, b, deepcopy(rt), e, h, k)
        c = dict(join.bindings(*collection), authority_mono_us=auth, commit_mono_us=commit)
        return (*collection, seal("observer", join.signed_bytes(c), c, "claim"))

    def run(name, arr, expected=None, *, t=trial, separately=False, work_pass=True):
        if separately:
            # Show old acceptance independently with genuine signatures.
            assert start.check(*arr[:3], trusted_plan=trust["trusted_plan"],
                               trusted_observer=trust["trusted_observer"])["fixture_precondition_matched"]
            assert end.check_signed(*arr[3:6], **trust)["signatures_verified"]
            old_accepted.append(name)
        try:
            result = join.check(*arr, expected_trial_sha=t, **trust)
        except Reject as err:
            assert str(err)==expected, (name, expected, str(err))
            outcomes[name] = expected
        else:
            assert expected is None and result["work_pass"] is work_pass
            assert result["expected_trial_scope_checked"]
            assert not any(result[k] for k in ("actual_boundary_verified", "authorizes_startup",
                                              "authorizes_delivery", "replay_requested", "actual_host_origin_verified"))
            outcomes[name] = result["result"]

    nominal = records()
    run("nominal", nominal, separately=True)
    run("wrong_externally_selected_trial", nominal, "UNEXPECTED_TRIAL_SCOPE", t=f("a"))
    run("crossed_store",
        records(p=dict(plan, store_sha=f("a")), w=dict(wr, store_sha=f("a")),
                o=dict(ob, store_sha=f("a"))), "JOIN_DIFFERENT_FIXTURE_SUBJECT", separately=True)
    run("same_trial_but_different_boot",
        records(w=dict(wr, boot_sha=f("a")), o=dict(ob, boot_before_sha=f("a"), boot_after_sha=f("a"))),
        "JOIN_DIFFERENT_BOOT", separately=True)
    run("same_grant_digest_but_different_deadline",
        records(p=dict(plan, planned_expiry_wall_us=initial["expires_wall_us"]+1),
                o=dict(ob, planned_expiry_wall_us=initial["expires_wall_us"]+1)),
        "JOIN_DIFFERENT_AUTHORITY_WINDOW", separately=True)
    run("boundary_same_trial_but_trigger_substituted",
        records(o=dict(ob, trigger_us=ob["trigger_us"]+1)),
        "JOIN_DIFFERENT_BOUNDARY_OR_TRIGGER", separately=True)
    run("preopen_after_worker_finished",
        records(rt=dict(rt, before_open_mono_us=wr["finish_us"]+1)), "JOIN_PREOPEN_OR_AUTHORITY_NOT_IN_WORKER",
        separately=True)
    run("commit_after_worker_finished",
        records(commit=wr["finish_us"]+1), "JOIN_COMMIT_NOT_DURING_WORKER", separately=True)
    run("commit_before_authority_check",
        records(commit=20_359_999), "JOIN_COMMIT_NOT_DURING_WORKER", separately=True)
    run("positive_clock_step_with_apparent_order",
        records(tl=dict(chrono, commit_wall_us=begin+21_490_000, readback_wall_us=begin+21_600_000)),
        "JOIN_CLOCKS_DIVERGE", separately=True)
    run("trigger_wall_after_preopen",
        records(rt=dict(rt, before_open_wall_us=begin+20_299_999)), "JOIN_CLOCK_ORDER_CHANGED", separately=True)
    run("equal_to_drift_limit",
        records(tl=dict(chrono, readback_wall_us=begin+21_100_000)))
    later_reauth_login = records(o=dict(ob, first_login_us=20_550_000))
    run("readback_can_follow_relogin_but_commit_precedes_worker_exit", later_reauth_login)
    changed_runtime = (*nominal[:2], dict(nominal[2], before_open_wall_us=begin+20_350_001), *nominal[3:])
    run("change_not_covered_by_observer", changed_runtime, "JOIN_DOES_NOT_BIND_THE_EXACT_ENVELOPES", separately=True)
    fresh = records(w=dict(wr, finish_us=wr["finish_us"]+1))
    relevant = (*nominal[:3], *fresh[3:6], nominal[6])
    run("replace_valid_terminal_triplet_without_new_bridge", relevant,
        "JOIN_DOES_NOT_BIND_THE_EXACT_ENVELOPES", separately=True)
    forged = seal("worker", join.signed_bytes(nominal[6]["claim"]), nominal[6]["claim"], "claim")
    run("worker_cannot_seal_bridge", (*nominal[:6], forged), "INVALID_JOIN_OBSERVER_SIGNATURE")
    stopped = dict(wr, outcome="REFUSED_BEFORE_FILE", stop_at_read=True, attempts=0,
                   generation=0, receipts=0, files_read=0, receipt_sha=None)
    stop_times = dict(chrono, commit_wall_us=None, readback_wall_us=None, readback_mono_us=None)
    run("stop_zero_effects", records(w=stopped, tl=stop_times, commit=None), work_pass=False)
    run("stop_cannot_record_a_commit", records(w=stopped, tl=stop_times),
        "JOIN_REFUSAL_CANNOT_HAVE_COMMIT", separately=True)
    rb = records(p=dict(plan, mode="HOST_REBOOT"),
                 o=dict(ob, boot_before_sha=f("a"), covered_begin_us=0,
                        last_logout_us=None, manager_inactive_us=None, effective_stop_delay_us=None))
    run("reboot_is_separate", rb, "JOIN_SAME_BOOT_ONLY", separately=True)

print(json.dumps({"assertions":len(outcomes), "checks":outcomes, "separate_checks_also_passed":old_accepted,
                  "tested_real_fixture_ed25519":True, "fixture_keys_removed":not work.exists(),
                  "actual_host_event_verified":False, "oracle_accessed":False, "boot_performed":False},
                 indent=2, sort_keys=True))
