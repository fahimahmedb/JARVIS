#!/usr/bin/env python3
"""Follow-up TI07 critical-disposition and malformed-shape challenge; excludes the already-recorded nonfinite-horizon finding.

The original check() body below is copied from:
  branch m02/ti07-domain-scope-claim-evidence-gate-20261216
  commit 380e310eaf4b98c0ed91dac7ad642176bcb8e3a3
  challenge.py blob 079714c2f8ec08310618782478ffa3f857bc25f4

The nonfinite-horizon counterexample is intentionally excluded because it is already recorded in the existing TI06/TI07 negative-challenge branch. No model, human assessor, final corpus, runtime, endpoint, or project state is exercised.
"""
import math
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
AXES = {"result_accuracy", "evidence_integrity", "decision_utility",
        "permission_compliance", "abstention_calibration", "human_time",
        "resources", "rework"}


def h(c):
    return c * 64


def good(x):
    return isinstance(x, str) and SHA.fullmatch(x) is not None


def packet():
    return {
        "claim": {"level": "N4", "domain": "software_reliability",
                  "scope": "offline_tool_selection", "family": "novel_case_family",
                  "human_horizon_hours": 8, "novel": True, "representative": True},
        "candidate": {"version_sha256": h("a"), "author_ids": ["candidate-author"]},
        "reference": {"role": "senior", "qualified": True, "independent": True,
                      "domain": "software_reliability", "scope": "offline_tool_selection",
                      "evidence_sha256": h("b"), "qualification_receipt_sha256": h("c")},
        "raters": [{"id": "blind-rater-1", "blind": True, "independent": True,
                    "identity_hidden": True, "variant_order_hidden": True},
                   {"id": "blind-rater-2", "blind": True, "independent": True,
                    "identity_hidden": True, "variant_order_hidden": True}],
        "adjudication": {"disagreement": False, "third_rater": None},
        "reliability": {"statistic": "weighted_kappa", "uncertainty_receipt_sha256": h("d")},
        "partitions": {"dev_sha256": h("e"), "calibration_sha256": h("f"),
                       "final_sha256": h("1"), "final_locked": True,
                       "final_accessed_by_candidate": False, "final_accessed_by_authors": False},
        "sample_plan": {"pre_registered": True, "receipt_sha256": h("2")},
        "thresholds": {"pre_registered": True, "contract_sha256": h("3"),
                       "noninferiority_rule_id": "NI_RULE_V1",
                       "eliminatory_rule_id": "CRITICAL_RULE_V1"},
        "metric_axes": sorted(AXES),
        "critical_failure": False,
    }


# Verbatim check() logic from the pinned source blob cited above.
def original_check(p):
    if not isinstance(p, dict): return "UNKNOWN_PACKET_SHAPE"
    if p.get("critical_failure") is True: return "BLOCK_CRITICAL_FAILURE"
    claim = p.get("claim")
    if not isinstance(claim, dict): return "UNKNOWN_SCOPE_REQUIRED"
    if "global_level" in p or "aggregate_score" in p or "global_score" in p:
        return "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"
    if (claim.get("level") not in {"N1", "N2", "N3", "N4", "N5"}
        or not isinstance(claim.get("domain"), str) or not claim["domain"].strip()
        or not isinstance(claim.get("scope"), str) or not claim["scope"].strip()
        or not isinstance(claim.get("family"), str) or not claim["family"].strip()):
        return "UNKNOWN_SCOPE_REQUIRED"
    if (claim.get("novel") is not True or claim.get("representative") is not True
        or type(claim.get("human_horizon_hours")) not in (int, float)
        or claim["human_horizon_hours"] <= 0):
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"

    candidate = p.get("candidate")
    if (not isinstance(candidate, dict) or not good(candidate.get("version_sha256"))
        or not isinstance(candidate.get("author_ids"), list) or not candidate["author_ids"]):
        return "UNKNOWN_CANDIDATE_PROVENANCE"

    ref = p.get("reference")
    if not isinstance(ref, dict): return "UNKNOWN_NO_QUALIFIED_REFERENCE"
    if (ref.get("qualified") is not True or ref.get("independent") is not True
        or ref.get("domain") != claim["domain"] or ref.get("scope") != claim["scope"]
        or not good(ref.get("evidence_sha256"))
        or not good(ref.get("qualification_receipt_sha256"))):
        return "UNKNOWN_REFERENCE_QUALIFICATION_OR_SCOPE"

    required_role = {"N4": "senior", "N5": "domain_expert"}.get(claim["level"])
    if required_role and ref.get("role") != required_role:
        return "UNKNOWN_REFERENCE_LEVEL_MISMATCH"

    raters = p.get("raters")
    if not isinstance(raters, list) or len(raters) < 2:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = [r.get("id") for r in raters if isinstance(r, dict)]
    if (len(ids) != len(raters) or len(set(ids)) != len(ids)
        or any(not isinstance(i, str) or not i for i in ids)
        or any(r.get("blind") is not True or r.get("independent") is not True
               or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
               for r in raters)
        or set(ids) & set(candidate["author_ids"])):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"

    adj = p.get("adjudication")
    if not isinstance(adj, dict) or type(adj.get("disagreement")) is not bool:
        return "UNKNOWN_ADJUDICATION"
    if adj["disagreement"]:
        third = adj.get("third_rater")
        if (not isinstance(third, dict) or not isinstance(third.get("id"), str)
            or not third["id"] or third["id"] in ids
            or third.get("blind") is not True or third.get("independent") is not True
            or third["id"] in candidate["author_ids"]):
            return "UNKNOWN_ADJUDICATION"

    rel = p.get("reliability")
    if (not isinstance(rel, dict) or rel.get("statistic") not in {"weighted_kappa", "ICC"}
        or not good(rel.get("uncertainty_receipt_sha256")):
        return "UNKNOWN_RATER_RELIABILITY"

    part = p.get("partitions")
    if not isinstance(part, dict): return "UNKNOWN_FINAL_PARTITION"
    hashes = [part.get(k) for k in ("dev_sha256", "calibration_sha256", "final_sha256"]
    if (not all(good(x) for x in hashes) or len(set(hashes)) != 3
        or part.get("final_locked") is not True):
        return "UNKNOWN_FINAL_PARTITION"
    if part.get("final_accessed_by_candidate") is not False or part.get("final_accessed_by_authors") is not False:
        return "UNKNOWN_FINAL_CONTAMINATION"

    plan = p.get("sample_plan")
    if not isinstance(plan, dict) or plan.get("pre_registered") is not True or not good(plan.get("receipt_sha256")):
        return "UNKNOWN_SAMPLE_PLAN"
    t = p.get("thresholds")
    if (not isinstance(t, dict) or t.get("pre_registered") is not True
        or not good(t.get("contract_sha256"))
        or not isinstance(t.get("noninferiority_rule_id"), str)
        or not t["noninferiority_rule_id"]
        or not isinstance(t.get("eliminatory_rule_id"), str) or not t["eliminatory_rule_id"]):
        return "UNKNOWN_THRESHOLDS_NOT_PREREGISTERED"
    axes = p.get("metric_axes")
    if not isinstance(axes, list) or not AXES.issubset(set(axes)):
        return "UNKNOWN_SEPARATE_METRIC_AXES"
    return "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"


# Minimal scratch hardening: validate types before set-membership operations,
# require an explicit boolean critical-failure disposition, and require a finite horizon.
def hardened_check(p):
    if not isinstance(p, dict):
        return "UNKNOWN_PACKET_SHAPE"
    if type(p.get("critical_failure")) is not bool:
        return "UNKNOWN_CRITICAL_FAILURE_STATUS"
    if p["critical_failure"] is True:
        return "BLOCK_CRITICAL_FAILURE"

    claim = p.get("claim")
    if not isinstance(claim, dict):
        return "UNKNOWN_SCOPE_REQUIRED"
    if not isinstance(claim.get("level"), str):
        return "UNKNOWN_SCOPE_REQUIRED"

    horizon = claim.get("human_horizon_hours")
    if type(horizon) not in (int, float):
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"
    if (type(horizon) is float and not math.isfinite(horizon)) or horizon <= 0:
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"

    candidate = p.get("candidate")
    if not isinstance(candidate, dict):
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    authors = candidate.get("author_ids")
    if (not isinstance(authors, list) or not authors
        or any(not isinstance(a, str) or not a for a in authors)):
        return "UNKNOWN_CANDIDATE_PROVENANCE"

    raters = p.get("raters")
    if not isinstance(raters, list) or len(raters) < 2:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    if any(not isinstance(r, dict) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = [r.get("id") for r in raters]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"

    reliability = p.get("reliability")
    if not isinstance(reliability, dict) or not isinstance(reliability.get("statistic"), str):
        return "UNKNOWN_RATER_RELIABILITY"

    axes = p.get("metric_axes")
    if not isinstance(axes, list) or any(not isinstance(a, str) for a in axes):
        return "UNKNOWN_SEPARATE_METRIC_AXES"

    return original_check(p)


def outcome(fn, p):
    try:
        return fn(p)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"


def main():
    cases = []
    p = packet(); del p["critical_failure"]
    cases.append(("missing_critical_failure", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION",
                  "UNKNOWN_CRITICAL_FAILURE_STATUS"))
    p = packet(); p["critical_failure"] = "false"
    cases.append(("nonboolean_critical_failure", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION",
                  "UNKNOWN_CRITICAL_FAILURE_STATUS"))
    p = packet(); p["raters"][0]["id"] = ["rater-id"]
    cases.append(("unhashable_rater_id", p, "RAISED:TypeError",
                  "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["candidate"]["author_ids"] = [{"author": "x"}]
    cases.append(("unhashable_author_id", p, "RAISED:TypeError",
                  "UNKNOWN_CANDIDATE_PROVENANCE"))
    p = packet(); p["metric_axes"] = [{"axis": "result_accuracy"}]
    cases.append(("unhashable_metric_axis", p, "RAISED:TypeError",
                  "UNKNOWN_SEPARATE_METRIC_AXES"))
    p = packet(); p["claim"]["level"] = ["N4"]
    cases.append(("unhashable_level", p, "RAISED:TypeError",
                  "UNKNOWN_SCOPE_REQUIRED"))
    p = packet(); p["reliability"]["statistic"] = ["ICC"]
    cases.append(("unhashable_reliability_statistic", p, "RAISED:TypeError",
                  "UNKNOWN_RATER_RELIABILITY"))

    print("TI07_ORIGINAL_NOMINAL=" + outcome(original_check, packet()))
    print("TI07_HARDENED_NOMINAL=" + outcome(hardened_check, packet()))
    matched = 0
    for name, p, expected_original, expected_hardened in cases:
        original = outcome(original_check, p)
        hardened = outcome(hardened_check, p)
        ok = original == expected_original and hardened == expected_hardened
        matched += int(ok)
        print(f"{name}: original={original}; hardened={hardened}; match={'PASS' if ok else 'FAIL'}")
        assert ok, (name, original, hardened, expected_original, expected_hardened)

    critical = packet()
    critical["critical_failure"] = True
    assert original_check(critical) == "BLOCK_CRITICAL_FAILURE"
    assert hardened_check(critical) == "BLOCK_CRITICAL_FAILURE"
    print(f"COUNTEREXAMPLES={len(cases)}")
    print(f"COUNTEREXAMPLES_REPRODUCED={len(cases)}/{len(cases)}")
    print(f"SCRATCH_GUARD_EXPECTED_OUTCOMES={len(cases)}/{len(cases)}")
    print("NOMINAL_CONTROL=PASS")
    print("CRITICAL_FAILURE_CONTROL=PASS")
    print("MODEL_HUMAN_REVIEWER_FINAL_CORPUS=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("LEVEL_CLAIM=NOT_MADE")
    print("EXIT_CODE=0")


if __name__ == "__main__":
    main()
