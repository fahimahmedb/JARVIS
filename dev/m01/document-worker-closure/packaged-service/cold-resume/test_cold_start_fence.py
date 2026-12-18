"""True Ed25519 over synthetic cold-start inputs; no system unit or socket."""
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import cold_start_fence as g

dep=importlib.util.spec_from_file_location("draft_ed",Path(sys.argv[1]).resolve())
ed=importlib.util.module_from_spec(dep)
dep.loader.exec_module(ed)
p=dict(mode="LAST_LOGOUT_SAME_BOOT",trial_sha="1"*64,boot_sha="2"*64,request_sha="3"*64,
       grant_sha="4"*64,store_sha="5"*64,unit_sha="6"*64,worker_sha="7"*64,target_uid=1001,observer_uid=1002,
       staged_wall_us=800_000_000,expires_wall_us=900_000_000)
o=dict(plan_bytes_sha=hashlib.sha256(g.canonical(p)).hexdigest(),boot_sha=p["boot_sha"],observer_uid=1002,
       logind_covered=True,target_sessions_open=0,last_logout_us=10_000_000,stop_delay_us=10_000_000,
       manager_state="inactive",manager_inactive_us=20_000_001,sampled_mono_us=20_100_000,sampled_wall_us=850_000_000)
rt={k:v for k,v in p.items() if k not in ("staged_wall_us","expires_wall_us","observer_uid")}
rt.update(trigger_origin="SYSTEM_MANAGER_COLD_FIXTURE_TIMER",trigger_mono_us=20_300_000,
          before_open_mono_us=20_350_000,before_open_wall_us=850_250_000,current_target_sessions=0,
          current_logind_covered=True,current_manager_state="inactive",current_manager_inactive_us=o["manager_inactive_us"])
count=0


def cmd(*c):
    return subprocess.run(["/usr/bin/openssl",*map(str,c)],check=True,timeout=4,
                          stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                          env={"PATH":"/usr/bin:/bin","LC_ALL":"C","OPENSSL_CONF":"/dev/null"})


with tempfile.TemporaryDirectory(prefix="m01-cold-start-fixture-") as directory:
    work=Path(directory)
    for k in ("intent","outside_observer"):
        cmd("genpkey","-algorithm","Ed25519","-out",work/(k+".private"))
        cmd("pkey","-in",work/(k+".private"),"-pubout","-out",work/(k+".public"))
    trust=dict(trusted_plan=ed.make_verifier(work/"intent.public"),
               trusted_observer=ed.make_verifier(work/"outside_observer.public"))

    def signed(k,body,signer=None):
        data=work/"message"
        data.write_bytes(g.signed_bytes(k,body))
        cmd("pkeyutl","-sign","-rawin","-inkey",work/((signer or k)+".private"),
            "-in",data,"-out",work/"sig")
        return {"claim":deepcopy(body),"signature":work.joinpath("sig").read_bytes().hex()}

    pilot=signed("intent",p)
    outside=signed("outside_observer",o)
    verdict=g.check(pilot,outside,rt,**trust)
    assert verdict["fixture_precondition_matched"] and verdict["observed_sample_age_us"]==250000
    assert not verdict["startup_authorized_by_this_check"] and not verdict["document_opened_by_this_check"]
    count+=1

    def reject(expected,a=pilot,b=outside,r=rt,t=trust):
        global count
        try:
            g.check(a,b,r,**t)
        except ValueError as exc:
            assert str(exc)==expected,(expected,str(exc))
            count+=1
        else:
            raise AssertionError(expected)

    altered=deepcopy(outside)
    altered["claim"]["target_sessions_open"]=1
    reject("COLD_START_SIGNATURE_REJECTED",b=altered)
    reject("COLD_START_SIGNATURE_REJECTED",b=signed("outside_observer",o,signer="intent"))
    reject("COLD_START_ROLES_MUST_DIFFER",t=dict(trust,trusted_observer=trust["trusted_plan"]))
    reject("OBSERVER_NOT_BOUND_TO_FROZEN_PLAN",b=signed("outside_observer",dict(o,plan_bytes_sha="a"*64)))
    reject("OBSERVER_NOT_BOUND_TO_FROZEN_PLAN",b=signed("outside_observer",dict(o,boot_sha="b"*64)))
    reject("WRONG_FROZEN_FIXTURE_IDENTITY",r=dict(rt,store_sha="c"*64))
    reject("OBSERVER_OR_TARGET_UID_WRONG",b=signed("outside_observer",dict(o,observer_uid=1001)))
    reject("TARGET_HAS_SESSION_OR_COVERAGE_GAP",r=dict(rt,current_target_sessions=1))
    reject("TARGET_HAS_SESSION_OR_COVERAGE_GAP",r=dict(rt,current_logind_covered=False))
    reject("OBSERVER_OR_TARGET_UID_WRONG",b=signed("outside_observer",dict(o,observer_uid=1012)))
    reject("TARGET_MANAGER_NOT_INACTIVE",r=dict(rt,current_manager_state="active"))
    reject("TARGET_HAS_SESSION_OR_COVERAGE_GAP",b=signed("outside_observer",dict(o,logind_covered=False)))
    reject("INACTIVITY_NOT_FRESH_OR_TRIGGER_TOO_EARLY",r=dict(rt,current_manager_inactive_us=o["manager_inactive_us"]+1))
    reject("INACTIVITY_NOT_FRESH_OR_TRIGGER_TOO_EARLY",r=dict(rt,trigger_mono_us=o["sampled_mono_us"]))
    reject("INACTIVITY_NOT_FRESH_OR_TRIGGER_TOO_EARLY",r=dict(rt,before_open_mono_us=o["sampled_mono_us"]+5_000_001))
    reject("WARM_OR_MANUAL_TRIGGER_REJECTED",r=dict(rt,trigger_origin="SYNTHETIC_PRODUCER_SIGHUP"))
    reject("COLD_START_AUTHORITY_TIME_INVALID",r=dict(rt,before_open_wall_us=p["expires_wall_us"]))

print(json.dumps({"assertions":count,"real_ed25519":True,"fixture_keys_removed":not work.exists(),
                  "oracle_contacted":False,"startup_performed":False,"documents_opened":False},sort_keys=True))
