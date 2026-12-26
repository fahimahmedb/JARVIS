"""M06 component attribution on already revealed TERNE (never a new holdout)."""
import hashlib
import json
from pathlib import Path
from unittest.mock import patch

from dev.m02 import m02_document_judgment as policy
from dev.m02.m02_terne_holdout_dev import run


def stable(obj):
    if type(obj) is dict:
        return {k: stable(v) for k, v in obj.items() if k not in ("controller_seconds", "policy_seconds")}
    if type(obj) is list:
        return [stable(x) for x in obj]
    return obj


def digest(b):
    return hashlib.sha256(b).hexdigest()


def got_hash(p, want):
    b = Path(p).read_bytes()
    assert digest(b) == want
    return b


raw = got_hash("dev/m06/holdout/terne-unseen-inputs.synthetic.json",
               "ac0d87cdce563a516effd96214825a3d1bc6241ac725bea95630d39ac6ff2a7a")
astra = got_hash("astra.py", policy.ASTRA_SHA)
published = json.loads(Path("evidence/dot/m02-atlas-20261217/terne-v2-controller.json").read_bytes())
original = policy._attested_policy


def observation(source, offers, *, budget, reserve, target_needs_usage):
    assert source == astra
    return {"offers":[{"role":o.role,"id":o.id,"units":o.units} for o in offers],
            "remaining_budget":budget,"reserve":reserve,"requires_usage":target_needs_usage}


exact_calls, control_calls = [], []


def observe(source, offers, *, budget, reserve, target_needs_usage):
    exact_calls.append(observation(source, offers, budget=budget, reserve=reserve,
                                   target_needs_usage=target_needs_usage))
    return original(source, offers, budget=budget, reserve=reserve, target_needs_usage=target_needs_usage)


def forced_choice(source, offers, *, budget, reserve, target_needs_usage):
    """No Astra search. Refuse to treat a genuine choice as an ablation control."""
    control_calls.append(observation(source, offers, budget=budget, reserve=reserve,
                                     target_needs_usage=target_needs_usage))
    assert target_needs_usage is True and len(offers) == 1
    assert offers[0].role == "USAGE" and offers[0].units <= budget-reserve
    # Pins were checked before the arms. All controller checks remain identical.
    return 0


with patch.object(policy, "_attested_policy", observe):
    real = run(raw, astra)
assert stable(real) == stable(published)
with patch.object(policy, "_attested_policy", forced_choice):
    forced = run(raw, astra)
assert exact_calls == control_calls and len(exact_calls) == 1
assert stable(real) == stable(forced)
totals = {mode:sum(v[mode]["spent"] for v in real["cases"].values()) for mode in ("fixed","astra_guarded")}
assert totals == {"fixed":5,"astra_guarded":3}
print(json.dumps({"scope":"TERNE_REGRESSION_ATTRIBUTION_NOT_TRANSFER",
                  "source_sha256":digest(astra),"mode_original_vs_control_deterministic_equal":True,
                  "strategy_calls":exact_calls,"reference_optional_reads":5,"guarded_optional_reads":3,
                  "same_guards_without_strategy_optional_reads":3,"model_calls":0,"quality_gain_over_reference":False},
                 sort_keys=True))
