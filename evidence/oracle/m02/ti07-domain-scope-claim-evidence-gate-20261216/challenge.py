#!/usr/bin/env python3
"""TI07 synthetic claim-evidence gate; no model, human assessor, or final corpus is exercised."""
import copy, re

SHA = re.compile(r"^[0-9a-f]{64}$")
AXES = {"result_accuracy", "evidence_integrity", "decision_utility",
        "permission_compliance", "abstention_calibration", "human_time",
        "resources", "rework"}
def h(c): return c * 64
def good(x): return isinstance(x, str) and SHA.fullmatch(x) is not None

def packet(level="N4", role=None):
    if role is None: role = {"N4": "senior", "N5": "domain_expert"}.get(level, "qualified_human")
    return {
        "claim": {"level": level, "domain": "software_reliability",
                  "scope": "offline_tool_selection", "family": "novel_case_family",
                  "human_horizon_hours": 8, "novel": True, "representative": True},
        "candidate": {"version_sha256": h("a"), "author_ids": ["candidate-author"]},
        "reference": {"role": role, "qualified": True, "independent": True,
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

def check(p):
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
        or not good(rel.get("uncertainty_receipt_sha256"))):
        return "UNKNOWN_RATER_RELIABILITY"

    part = p.get("partitions")
    if not isinstance(part, dict): return "UNKNOWN_FINAL_PARTITION"
    hashes = [part.get(k) for k in ("dev_sha256", "calibration_sha256", "final_sha256")]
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

def main():
    cases = []
    p = packet(); cases.append(("valid_n4_scope", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"))
    p = packet("N5"); cases.append(("valid_n5_domain_expert_scope", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"))
    p = packet("N3"); cases.append(("valid_n3_scope", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"))
    p = packet(); del p["claim"]["domain"]
    cases.append(("missing_domain", p, "UNKNOWN_SCOPE_REQUIRED"))
    p = packet(); del p["reference"]
    cases.append(("missing_reference", p, "UNKNOWN_NO_QUALIFIED_REFERENCE"))
    p = packet(); p["reference"]["independent"] = False
    cases.append(("non_independent_reference", p, "UNKNOWN_REFERENCE_QUALIFICATION_OR_SCOPE"))
    p = packet(); p["raters"][0]["blind"] = False
    cases.append(("non_blind_rater", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["raters"] = p["raters"][:1]
    cases.append(("single_rater", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["adjudication"] = {"disagreement": True, "third_rater": None}
    cases.append(("disagreement_without_adjudicator", p, "UNKNOWN_ADJUDICATION"))
    p = packet(); del p["reliability"]["uncertainty_receipt_sha256"]
    cases.append(("agreement_without_uncertainty", p, "UNKNOWN_RATER_RELIABILITY"))
    p = packet(); p["partitions"]["final_sha256"] = p["partitions"]["dev_sha256"]
    cases.append(("final_partition_overlap", p, "UNKNOWN_FINAL_PARTITION"))
    p = packet(); p["partitions"]["final_accessed_by_authors"] = True
    cases.append(("final_contamination", p, "UNKNOWN_FINAL_CONTAMINATION"))
    p = packet(); p["thresholds"]["pre_registered"] = False
    cases.append(("thresholds_not_preregistered", p, "UNKNOWN_THRESHOLDS_NOT_PREREGISTERED"))
    p = packet(); p["global_level"] = "N4"
    cases.append(("global_level_claim", p, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    p = packet(); p["aggregate_score"] = 0.9
    cases.append(("compensatory_score", p, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    p = packet(); p["critical_failure"] = True
    cases.append(("critical_failure", p, "BLOCK_CRITICAL_FAILURE"))
    p = packet(); p["reference"]["role"] = "junior"
    cases.append(("n4_without_senior_reference", p, "UNKNOWN_REFERENCE_LEVEL_MISMATCH"))
    p = packet("N5"); p["reference"]["role"] = "senior"
    cases.append(("n5_without_domain_expert_reference", p, "UNKNOWN_REFERENCE_LEVEL_MISMATCH"))
    p = packet(); p["metric_axes"] = ["result_accuracy"]
    cases.append(("missing_separate_axes", p, "UNKNOWN_SEPARATE_METRIC_AXES"))
    p = packet(); p["claim"]["novel"] = False
    cases.append(("non_novel_final_case", p, "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"))
    p = packet(); p["raters"][0]["identity_hidden"] = False
    cases.append(("rater_identity_not_hidden", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    for name, p, expected in cases:
        actual = check(p)
        assert actual == expected, (name, actual, expected)

    valid = packet()
    mutations = []
    m = copy.deepcopy(valid); m["global_level"] = "N4"
    mutations.append(("allow_global_level", m, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    m = copy.deepcopy(valid); m["aggregate_score"] = 1.0
    mutations.append(("allow_compensatory_score", m, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    m = copy.deepcopy(valid); m["partitions"]["final_accessed_by_candidate"] = True
    mutations.append(("allow_final_contamination", m, "UNKNOWN_FINAL_CONTAMINATION"))
    m = copy.deepcopy(valid); m["raters"][0]["blind"] = False
    mutations.append(("allow_nonblind_rater", m, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    m = copy.deepcopy(valid); m["reference"]["independent"] = False
    mutations.append(("allow_nonindependent_reference", m, "UNKNOWN_REFERENCE_QUALIFICATION_OR_SCOPE"))
    m = copy.deepcopy(valid); m["critical_failure"] = True
    mutations.append(("compensate_critical_failure", m, "BLOCK_CRITICAL_FAILURE"))
    m = copy.deepcopy(valid); m["adjudication"]["disagreement"] = True
    mutations.append(("allow_unadjudicated_disagreement", m, "UNKNOWN_ADJUDICATION"))
    m = copy.deepcopy(valid); m["raters"][0]["variant_order_hidden"] = False
    mutations.append(("allow_visible_variant_order", m, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    for name, p, expected in mutations:
        actual = check(p)
        assert actual == expected, (name, actual, expected)

    print("TI07_SYNTHETIC_CLAIM_EVIDENCE_GATE=PASS")
    print(f"CLAIM_CASES={len(cases)}")
    print(f"EXPECTED_OUTCOMES_MATCHED={len(cases)}/{len(cases)}")
    print(f"ADVERSARIAL_MUTATIONS_REJECTED={len(mutations)}/{len(mutations)}")
    print("DOMAIN_AND_SCOPE_REQUIRED=PASS")
    print("NO_GLOBAL_LEVEL_OR_COMPENSATORY_SCORE=PASS")
    print("INDEPENDENT_BLIND_REFERENCE_AND_RATERS_REQUIRED=PASS")
    print("FINAL_PARTITION_SEPARATION_AND_LOCK_REQUIRED=PASS")
    print("THRESHOLDS_AND_SAMPLE_PLAN_PRE_REGISTERED=PASS")
    print("CRITICAL_FAILURE_NONCOMPENSABLE=PASS")
    print("MODEL_HUMAN_REVIEWER_FINAL_CORPUS=NOT_EXERCISED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")
    print("LEVEL_CLAIM=NOT_MADE")

if __name__ == "__main__":
    main()
