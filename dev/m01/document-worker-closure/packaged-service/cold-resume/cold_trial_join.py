"""Join existing pre-open and terminal proofs for one same-boot DEV trial.

No host functions or authority. Require independently pinned trust and trial
selection. A matched signed transcript still cannot establish a live event.
"""
import cold_resume_attestation as terminal
import cold_start_fence as opening
from cold_resume_evidence import fields, need, pin, us

DOMAIN = b"jarvis-m01-cold-trial-join/v1\n"
SUBJECT = "trial_sha request_sha grant_sha store_sha unit_sha worker_sha".split()
# A step larger than this invalidates the DEV same-clock timeline. This is
# a fail-closed consistency allowance, never added to the grant lifetime.
CLOCK_DRIFT_US = 500_000


def signed_bytes(claim):
    return DOMAIN + terminal.canonical(claim)


def bindings(initial, sample, runtime, plan, worker, observer):
    """Fixed detached digest list; digest of each envelope includes signature."""
    return dict(zip(
        ("initial_sha", "sample_sha", "runtime_sha",
         "plan_sha", "worker_sha", "observer_sha"),
        map(terminal.digest, (initial, sample, runtime, plan, worker, observer)),
        strict=True,
    ))


def check(initial, sample, runtime, plan, worker, observer, sealed_bridge, *,
          expected_trial_sha, trusted_plan, trusted_worker, trusted_observer):
    """Validate both prior contracts and then their signed exact composition."""
    opening.check(initial, sample, runtime,
                  trusted_plan=trusted_plan, trusted_observer=trusted_observer)
    rv = terminal.check_signed(
        plan, worker, observer, trusted_plan=trusted_plan,
        trusted_worker=trusted_worker, trusted_observer=trusted_observer,
    )
    bridge = fields(_bridge(sealed_bridge, trusted_observer),
                    "initial_sha sample_sha runtime_sha plan_sha worker_sha observer_sha "
                    "authority_mono_us commit_mono_us")
    for key, actual in bindings(initial, sample, runtime, plan, worker, observer).items():
        need(pin(bridge[key]) == actual, "JOIN_DOES_NOT_BIND_THE_EXACT_ENVELOPES")

    i, sm = initial["claim"], sample["claim"]
    pl, wo, ob = (e["claims"]["record"] for e in (plan, worker, observer))
    tl = observer["claims"]["chronology"]
    need(rv["mode"] == "LAST_LOGOUT", "JOIN_SAME_BOOT_ONLY")
    need(pin(expected_trial_sha) == i["trial_sha"], "UNEXPECTED_TRIAL_SCOPE")
    need(all(i[key] == pl[key] for key in SUBJECT), "JOIN_DIFFERENT_FIXTURE_SUBJECT")
    need(i["boot_sha"] == ob["boot_before_sha"] == ob["boot_after_sha"] == wo["boot_sha"],
         "JOIN_DIFFERENT_BOOT")
    need(i["staged_wall_us"] == ob["stage_wall_us"]
         and i["expires_wall_us"] == pl["planned_expiry_wall_us"], "JOIN_DIFFERENT_AUTHORITY_WINDOW")
    need(sm["last_logout_us"] == ob["last_logout_us"]
         and sm["stop_delay_us"] == ob["effective_stop_delay_us"]
         and sm["manager_inactive_us"] == ob["manager_inactive_us"]
         and runtime["trigger_mono_us"] == ob["trigger_us"], "JOIN_DIFFERENT_BOUNDARY_OR_TRIGGER")

    before_mono, before_wall = map(us, (runtime["before_open_mono_us"], runtime["before_open_wall_us"]))
    auth_mono = us(bridge["authority_mono_us"])
    trigger, started, finished = ob["trigger_us"], wo["start_us"], wo["finish_us"]
    need(trigger <= started <= before_mono <= auth_mono <= finished,
         "JOIN_PREOPEN_OR_AUTHORITY_NOT_IN_WORKER")
    # Require monotonic order on both clocks from the pre-open sample onward.
    # Comparing differences also rejects steps that preserve apparent order.
    clock = [(sm["sampled_mono_us"], sm["sampled_wall_us"]),
             (trigger, tl["trigger_wall_us"]), (before_mono, before_wall),
             (auth_mono, tl["authority_check_wall_us"])]
    if rv["work_pass"]:
        commit = us(bridge["commit_mono_us"])
        read = tl["readback_mono_us"]
        need(auth_mono <= commit <= finished <= read, "JOIN_COMMIT_NOT_DURING_WORKER")
        clock.extend([(commit, tl["commit_wall_us"]), (read, tl["readback_wall_us"])])
    else:
        need(bridge["commit_mono_us"] is None, "JOIN_REFUSAL_CANNOT_HAVE_COMMIT")
    m0, w0 = clock[0]
    for (m, w), (prev_m, prev_w) in zip(clock[1:], clock):
        need(prev_m <= m and prev_w <= w, "JOIN_CLOCK_ORDER_CHANGED")
        need(abs((w-w0) - (m-m0)) <= CLOCK_DRIFT_US, "JOIN_CLOCKS_DIVERGE")
    return {"result": "SAME_BOOT_SIGNED_FIXTURE_CHAIN_MATCHED",
            "work_pass": rv["work_pass"], "expected_trial_scope_checked": True,
            "actual_boundary_verified": False, "actual_host_origin_verified": False,
            "authorizes_startup": False, "authorizes_delivery": False, "replay_requested": False}


def _bridge(envelope, verifier):
    # Reuse the repository’s admitted verifier; use a separate messaging domain.
    from re import fullmatch
    fields(envelope, "claim signature")
    s = envelope["signature"]
    need(type(s) is str and fullmatch(r"[a-f0-9]{128}", s) is not None, "INVALID_JOIN_SIGNATURE_ENCODING")
    body = envelope["claim"]
    need(verifier(signed_bytes(body), bytes.fromhex(s)) is True, "INVALID_JOIN_OBSERVER_SIGNATURE")
    return body
