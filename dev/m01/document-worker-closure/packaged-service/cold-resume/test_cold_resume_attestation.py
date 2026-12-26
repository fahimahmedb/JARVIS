"""Exercise the existing M01 Ed25519 verifier with one-process DEV key fixtures."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

import cold_resume_attestation as a
from cold_resume_evidence import Reject

dep = importlib.util.spec_from_file_location("verified_ed", Path(sys.argv[1]).resolve())
ed = importlib.util.module_from_spec(dep)
dep.loader.exec_module(ed)
fixtures = runpy.run_path(str(Path(__file__).with_name("test_cold_resume_evidence.py")))
plan, worker, obs = (fixtures[name] for name in ("plan", "r", "o"))
count = 0


def openssl(*cmd):
    subprocess.run(["/usr/bin/openssl", *map(str, cmd)], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=5,
                   env={"PATH":"/usr/bin:/bin", "LC_ALL":"C", "OPENSSL_CONF":"/dev/null"})


def signed(kind, body, key, work):
    work.joinpath("input").write_bytes(a.message(kind, body))
    openssl("pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", work/"input", "-out", work/"signature")
    return {"claims": deepcopy(body), "signature": work.joinpath("signature").read_bytes().hex()}


with tempfile.TemporaryDirectory(prefix="m01-cold-signed-test-") as workdir:
    work = Path(workdir)
    priv = {k:work/(k+".private") for k in a.KINDS}
    pub = {k:work/(k+".public") for k in a.KINDS}
    for k in a.KINDS:
        openssl("genpkey", "-algorithm", "Ed25519", "-out", priv[k])
        openssl("pkey", "-in", priv[k], "-pubout", "-out", pub[k])
    trust = {"trusted_"+k:ed.make_verifier(pub[k]) for k in a.KINDS}

    def triple(p, w, o, **changes):
        auth = o["work_wall_us"]
        succeeded = w["outcome"] == "SIGNED_RESULT"
        times = dict(trigger_wall_us=auth-1, authority_check_wall_us=auth,
                     commit_wall_us=auth+1 if succeeded else None,
                     readback_wall_us=auth+2 if succeeded else None,
                     readback_mono_us=w["finish_us"]+300 if succeeded else None)
        times.update(changes)
        return (signed("plan", {"record":p}, priv["plan"], work),
                signed("worker", {"record":w}, priv["worker"], work),
                signed("observer", {"record":o,"chronology":times,
                                    "plan_sha256":a.digest(p),"worker_sha256":a.digest(w)},
                       priv["observer"], work))

    nominal = triple(plan, worker, obs)
    def accept(x, expected):
        global count
        rv = a.check_signed(*x, **trust)
        assert rv["result"] == expected
        assert rv["signatures_verified"] and not rv["authorizes_startup"] and not rv["host_event_verified_by_this_check"]
        count += 1

    def reject(expected, x=nominal, t=trust):
        global count
        try:
            a.check_signed(*x, **t)
        except Reject as err:
            assert str(err)==expected, (expected, str(err))
            count += 1
        else:
            raise AssertionError(expected)

    accept(nominal, "RESUME_WITNESS_STRUCTURALLY_MATCHES")
    boot=dict(obs,boot_before_sha="a"*64,covered_begin_us=0,
              last_logout_us=None,manager_inactive_us=None,effective_stop_delay_us=None)
    accept(triple(dict(plan,mode="HOST_REBOOT"),worker,boot), "RESUME_WITNESS_STRUCTURALLY_MATCHES")
    refusal=dict(worker,outcome="REFUSED_BEFORE_FILE",attempts=0,generation=0,receipts=0,files_read=0,receipt_sha=None)
    accept(triple(plan,refusal,dict(obs,work_wall_us=plan["planned_expiry_wall_us"])),
           "REFUSAL_WITNESS_STRUCTURALLY_MATCHES")
    changed=deepcopy(nominal);changed[2]["claims"]["record"]["first_login_us"]=None
    reject("INVALID_ROLE_SIGNATURE", changed)
    reject("SIGNING_ROLES_NOT_INDEPENDENT", t=dict(trust,trusted_observer=trust["trusted_worker"]))
    swapped=signed("observer",nominal[2]["claims"],priv["worker"],work)
    reject("INVALID_ROLE_SIGNATURE",(*nominal[:2],swapped))
    substituted=signed("worker",{"record":dict(worker,finish_us=worker["finish_us"]+1)},priv["worker"],work)
    assert a.check(plan,substituted["claims"]["record"],obs)["work_pass"]
    reject("OBSERVER_WORKER_BYTES_DO_NOT_MATCH",(nominal[0],substituted,nominal[2]))
    other_plan=signed("plan",{"record":dict(plan,expected_receipt_sha="9"*64)},priv["plan"],work)
    reject("OBSERVER_PLAN_BYTES_DO_NOT_MATCH",(other_plan,*nominal[1:]))
    reject("OBSERVER_MAY_HAVE_STARTED_OR_MISSED_THE_SERVICE",
           triple(plan,worker,dict(obs,independent=False)))
    reject("RELOGIN_MAY_HAVE_STARTED_OR_FINISHED_THE_WORK",
           triple(plan,worker,dict(obs,first_login_us=worker["finish_us"])))
    reject("INVALID_SIGNATURE_ENCODING",(*nominal[:2],dict(nominal[2],signature="f"*127)))
    changed=deepcopy(nominal);changed[2]["claims"]["trust_key"]="not-admitted-by-evidence"
    reject("UNEXPECTED_RECORD_FIELDS",changed)

    end=plan["planned_expiry_wall_us"]
    reject("COLD_READBACK_AT_OR_AFTER_EXPIRY",triple(plan,worker,obs,readback_wall_us=end))
    reject("COLD_COMMIT_AT_OR_AFTER_EXPIRY",triple(plan,worker,obs,commit_wall_us=end,readback_wall_us=end+1))
    reject("SIGNED_COMMIT_AND_READBACK_OUT_OF_ORDER",triple(plan,worker,obs,readback_wall_us=obs["work_wall_us"]))
    reject("READBACK_OUTSIDE_OBSERVER_COVERAGE",triple(plan,worker,obs,readback_mono_us=obs["covered_end_us"]+1))
    reject("SIGNED_AUTHORITY_CHECK_TIME_NOT_BOUND",triple(plan,worker,obs,authority_check_wall_us=obs["work_wall_us"]+2))
    reject("REFUSAL_CANNOT_CLAIM_COMMIT_OR_READBACK",
           triple(plan,refusal,dict(obs,work_wall_us=end),readback_wall_us=end))

print(json.dumps({"signed_fixture_assertions":count,"oracle_or_boot_executed":False,
                  "temporary_fixture_keys_removed":not work.exists(),"opens_route":False},sort_keys=True))
