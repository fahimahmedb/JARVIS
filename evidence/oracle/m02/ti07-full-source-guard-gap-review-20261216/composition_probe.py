#!/usr/bin/env python3
"""TI07 source/candidate boundary challenge and scratch-only minimal guard rehearsal."""
import copy
import hashlib
import math
import subprocess

SOURCE_COMMIT = "0d8b9899a16308bdb3fe651042f6f2618592cb1f"
SOURCE_PATH = "evidence/oracle/m02/ti07-domain-scope-claim-evidence-gate-20261216/challenge.py"
EXPECTED_GIT_BLOB = "079714c2f8ec08310618782478ffa3f857bc25f4"
EXPECTED_SHA256 = "812758d6c0e7a9f4e1305dec11b73889cbeaeee5a6035c71519376e0a0562ae1"
CANDIDATE_V2_COMMIT = "1ac466ed98819fa6485bfa2ac348f2571d4ffef5"
CANDIDATE_V2_BLOB = "479a92f544d2ce5149132dbba5d636347e3179bd"

raw = subprocess.run(
    ["git", "show", f"{SOURCE_COMMIT}:{SOURCE_PATH}"],
    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
).stdout
git_blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
file_sha = hashlib.sha256(raw).hexdigest()
assert git_blob == EXPECTED_GIT_BLOB, (git_blob, EXPECTED_GIT_BLOB)
assert file_sha == EXPECTED_SHA256, (file_sha, EXPECTED_SHA256)
source = raw.decode("utf-8")

baseline = {}
exec(compile(source, SOURCE_PATH, "exec"), baseline)
baseline["main"]()
base_packet = baseline["packet"]()

type_errors = [
    ("unhashable_claim_level", lambda p: p["claim"].update(level=[])),
    ("unhashable_reliability_statistic", lambda p: p["reliability"].update(statistic={})),
    ("unhashable_metric_axis", lambda p: p.update(metric_axes=[{}])),
    ("unhashable_rater_id", lambda p: p["raters"][0].update(id=[])),
    ("unhashable_author_id", lambda p: p["candidate"].update(author_ids=[{}])),
]
false_passes = [
    ("nan_human_horizon", lambda p: p["claim"].update(human_horizon_hours=float("nan"))),
    ("infinite_human_horizon", lambda p: p["claim"].update(human_horizon_hours=float("inf"))),
    ("integer_one_critical_failure", lambda p: p.update(critical_failure=1)),
    ("missing_critical_failure", lambda p: p.pop("critical_failure")),
    ("whitespace_rater_id", lambda p: p["raters"][0].update(id=" ")),
    ("whitespace_author_id", lambda p: p["candidate"].update(author_ids=[" "])),
    ("whitespace_third_rater_id", lambda p: p["adjudication"].update(
        disagreement=True, third_rater={"id":" ","blind":True,"independent":True})),
]
for name, mutate in type_errors:
    p = copy.deepcopy(base_packet)
    mutate(p)
    try:
        result = baseline["check"](p)
    except TypeError:
        continue
    raise AssertionError((name, "expected TypeError", result))
for name, mutate in false_passes:
    p = copy.deepcopy(base_packet)
    mutate(p)
    result = baseline["check"](p)
    assert result == "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION", (name, result)

# Scratch-only prevalidation: no source edit and no policy/qualification claim.
patched = {}
exec(compile(source, SOURCE_PATH, "exec"), patched)
original_check = patched["check"]

def id_set(values, minimum):
    if not isinstance(values, list) or len(values) < minimum:
        return None
    if any(not isinstance(value, str) or not value.strip() for value in values):
        return None
    if len(set(values)) != len(values):
        return None
    return set(values)

def guarded_check(p):
    if not isinstance(p, dict):
        return "UNKNOWN_PACKET_SHAPE"
    critical = p.get("critical_failure", None)
    if type(critical) is not bool:
        return "UNKNOWN_CRITICAL_FAILURE_SHAPE"
    if critical:
        return "BLOCK_CRITICAL_FAILURE"
    claim = p.get("claim")
    if not isinstance(claim, dict):
        return "UNKNOWN_SCOPE_REQUIRED"
    level = claim.get("level")
    if not isinstance(level, str) or level not in {"N1", "N2", "N3", "N4", "N5"}:
        return "UNKNOWN_SCOPE_REQUIRED"
    horizon = claim.get("human_horizon_hours")
    finite_positive = ((type(horizon) is int and horizon > 0)
                       or (type(horizon) is float and math.isfinite(horizon) and horizon > 0))
    if claim.get("novel") is not True or claim.get("representative") is not True or not finite_positive:
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    candidate = p.get("candidate")
    if not isinstance(candidate, dict):
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    authors = id_set(candidate.get("author_ids"), 1)
    if authors is None:
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    raters = p.get("raters")
    if not isinstance(raters, list) or len(raters) < 2 or any(not isinstance(r, dict) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    rater_ids = id_set([r.get("id") for r in raters], 2)
    if rater_ids is None or rater_ids & authors:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    adjudication = p.get("adjudication")
    if not isinstance(adjudication, dict) or type(adjudication.get("disagreement")) is not bool:
        return "UNKNOWN_ADJUDICATION"
    if adjudication["disagreement"]:
        third = adjudication.get("third_rater")
        third_id = third.get("id") if isinstance(third, dict) else None
        if not isinstance(third_id, str) or not third_id.strip() or third_id in rater_ids or third_id in authors:
            return "UNKNOWN_ADJUDICATION"
    reliability = p.get("reliability")
    if not isinstance(reliability, dict) or not isinstance(reliability.get("statistic"), str):
        return "UNKNOWN_RATER_RELIABILITY"
    axes = p.get("metric_axes")
    if not isinstance(axes, list) or any(not isinstance(axis, str) for axis in axes):
        return "UNKNOWN_SEPARATE_METRIC_AXES"
    return original_check(p)

patched["check"] = guarded_check
patched["main"]()
new_expected = [
    ("unhashable_claim_level", lambda p: p["claim"].update(level=[]), "UNKNOWN_SCOPE_REQUIRED"),
    ("unhashable_reliability_statistic", lambda p: p["reliability"].update(statistic={}), "UNKNOWN_RATER_RELIABILITY"),
    ("unhashable_metric_axis", lambda p: p.update(metric_axes=[{}]), "UNKNOWN_SEPARATE_METRIC_AXES"),
    ("unhashable_rater_id", lambda p: p["raters"][0].update(id=[]), "UNKNOWN_INDEPENDENT_BLIND_RATERS"),
    ("unhashable_author_id", lambda p: p["candidate"].update(author_ids=[{}]), "UNKNOWN_CANDIDATE_PROVENANCE"),
    ("nan_human_horizon", lambda p: p["claim"].update(human_horizon_hours=float("nan")), "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"),
    ("infinite_human_horizon", lambda p: p["claim"].update(human_horizon_hours=float("inf")), "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"),
    ("integer_one_critical_failure", lambda p: p.update(critical_failure=1), "UNKNOWN_CRITICAL_FAILURE_SHAPE"),
    ("missing_critical_failure", lambda p: p.pop("critical_failure"), "UNKNOWN_CRITICAL_FAILURE_SHAPE"),
    ("whitespace_rater_id", lambda p: p["raters"][0].update(id=" "), "UNKNOWN_INDEPENDENT_BLIND_RATERS"),
    ("whitespace_author_id", lambda p: p["candidate"].update(author_ids=[" "]), "UNKNOWN_CANDIDATE_PROVENANCE"),
    ("whitespace_third_rater_id", lambda p: p["adjudication"].update(
        disagreement=True, third_rater={"id":" ","blind":True,"independent":True}), "UNKNOWN_ADJUDICATION"),
]
for name, mutate, expected in new_expected:
    p = copy.deepcopy(base_packet)
    mutate(p)
    actual = patched["check"](p)
    assert actual == expected, (name, actual, expected)

print("TI07_FULL_SOURCE_GUARD_GAP_CHALLENGE=PASS")
print(f"SOURCE_GIT_BLOB={git_blob}")
print(f"SOURCE_SHA256={file_sha}")
print("ORIGINAL_REGRESSION_CASES=21/21")
print("ORIGINAL_ADVERSARIAL_MUTATIONS=8/8")
print("BASELINE_UNHASHABLE_TYPEERRORS=5/5")
print("BASELINE_MALFORMED_OR_NONFINITE_FALSE_PASSES=7/7")
print("SCRATCH_GUARD_REGRESSION_CASES=21/21")
print("SCRATCH_GUARD_ADVERSARIAL_MUTATIONS=8/8")
print(f"SCRATCH_GUARD_NEW_EDGE_CASES={len(new_expected)}/{len(new_expected)}")
print("CANDIDATE_V2_SCOPE=FRAGMENT_ONLY_NOT_INTEGRATED")
print("CANDIDATE_V2_BLOB=479a92f544d2ce5149132dbba5d636347e3179bd")
print("SCRATCH_GUARD_SCOPE=TYPE_SHAPE_ONLY; NO_HUMAN_QUALIFICATION")
print("SOURCE_CHANGE=NONE")
print("HUMAN_REFERENCE_FINAL_CORPUS_MODEL_RUNTIME=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("LEVEL_QUALIFICATION=UNKNOWN")
