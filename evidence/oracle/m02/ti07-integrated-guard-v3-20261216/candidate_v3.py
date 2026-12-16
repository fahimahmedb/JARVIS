#!/usr/bin/env python3
"""TI07 integrated fail-closed claim/evidence gate candidate v3; synthetic fixtures only."""
import copy
import math
import re

SHA = re.compile(r"^[0-9a-f]{64}$")
AXES = {"result_accuracy", "evidence_integrity", "decision_utility",
        "permission_compliance", "abstention_calibration", "human_time",
        "resources", "rework"}
LEVELS = {"N1", "N2", "N3", "N4", "N5"}

def h(ch):
    return ch * 64

def good(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

def packet(level="N4", role=None):
    if role is None:
        role = {"N4": "senior", "N5": "domain_expert"}.get(level, "qualified_human")
    return {
        "claim": {"level": level, "domain": "software_reliability",
                  "scope": "offline_tool_selection", "family": "novel_case_family",
                  "human_horizon_hours": 8, "novel": True, "representative": True},
        "candidate": {"version_sha256": h("a"), "author_ids": ["candidate-author"]},
        "reference": {"role": role, "qualified": True, "independent": True,
                      "domain": "software_reliability", "scope": "offline_tool_selection",
                      "evidence_sha256": h("b"), "qualification_receipt_sha256": h("c")},
        "raters": [
            {"id": "blind-rater-1", "blind": True, "independent": True,
             "identity_hidden": True, "variant_order_hidden": True, "human": True,
             "other_rater_notes_hidden": True,
             "qualified": True, "qualification_receipt_sha256": h("4")},
            {"id": "blind-rater-2", "blind": True, "independent": True,
             "identity_hidden": True, "variant_order_hidden": True, "human": True,
             "other_rater_notes_hidden": True,
             "qualified": True, "qualification_receipt_sha256": h("5")}
        ],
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

# Exact source check() logic copied from challenge.py blob
# 079714c2f8ec08310618782478ffa3f857bc25f4.
def source_check(p):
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

def valid_id_set(values, minimum):
    if not isinstance(values, list) or len(values) < minimum:
        return None
    if any(not isinstance(value, str) or not value.strip() or value != value.strip()
           for value in values):
        return None
    if len(set(values)) != len(values):
        return None
    return set(values)

def precheck(p):
    if not isinstance(p, dict):
        return "UNKNOWN_PACKET_SHAPE"
    if "critical_failure" not in p or type(p["critical_failure"]) is not bool:
        return "UNKNOWN_CRITICAL_DISPOSITION"
    if p["critical_failure"] is True:
        return "BLOCK_CRITICAL_FAILURE"

    claim = p.get("claim")
    if not isinstance(claim, dict):
        return "UNKNOWN_SCOPE_REQUIRED"
    if "global_level" in p or "aggregate_score" in p or "global_score" in p:
        return "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"
    level = claim.get("level")
    if (not isinstance(level, str) or level not in LEVELS
        or not isinstance(claim.get("domain"), str) or not claim["domain"].strip()
        or not isinstance(claim.get("scope"), str) or not claim["scope"].strip()
        or not isinstance(claim.get("family"), str) or not claim["family"].strip()):
        return "UNKNOWN_SCOPE_REQUIRED"
    horizon = claim.get("human_horizon_hours")
    finite_positive = ((type(horizon) is int and horizon > 0)
                       or (type(horizon) is float and math.isfinite(horizon) and horizon > 0))
    if claim.get("novel") is not True or claim.get("representative") is not True or not finite_positive:
        return "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"

    candidate = p.get("candidate")
    if not isinstance(candidate, dict) or not good(candidate.get("version_sha256")):
        return "UNKNOWN_CANDIDATE_PROVENANCE"
    authors = valid_id_set(candidate.get("author_ids"), 1)
    if authors is None:
        return "UNKNOWN_CANDIDATE_PROVENANCE"

    ref = p.get("reference")
    if not isinstance(ref, dict):
        return "UNKNOWN_NO_QUALIFIED_REFERENCE"
    if (ref.get("qualified") is not True or ref.get("independent") is not True
        or ref.get("domain") != claim["domain"] or ref.get("scope") != claim["scope"]
        or not good(ref.get("evidence_sha256"))
        or not good(ref.get("qualification_receipt_sha256"))):
        return "UNKNOWN_REFERENCE_QUALIFICATION_OR_SCOPE"
    required_role = {"N4": "senior", "N5": "domain_expert"}.get(level)
    if required_role and ref.get("role") != required_role:
        return "UNKNOWN_REFERENCE_LEVEL_MISMATCH"

    raters = p.get("raters")
    if not isinstance(raters, list) or len(raters) < 2 or any(not isinstance(r, dict) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    ids = [r.get("id") for r in raters]
    rater_ids = valid_id_set(ids, 2)
    if rater_ids is None or rater_ids & authors:
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    if any(r.get("blind") is not True or r.get("independent") is not True
           or r.get("identity_hidden") is not True or r.get("variant_order_hidden") is not True
           or r.get("human") is not True or r.get("qualified") is not True
           or r.get("other_rater_notes_hidden") is not True
           or not good(r.get("qualification_receipt_sha256")) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"

    adj = p.get("adjudication")
    if not isinstance(adj, dict) or type(adj.get("disagreement")) is not bool:
        return "UNKNOWN_ADJUDICATION"
    if adj["disagreement"]:
        third = adj.get("third_rater")
        if not isinstance(third, dict):
            return "UNKNOWN_ADJUDICATION"
        third_ids = valid_id_set([third.get("id")], 1)
        if third_ids is None or third_ids & (rater_ids | authors):
            return "UNKNOWN_ADJUDICATION"
        if (third.get("blind") is not True or third.get("independent") is not True
            or third.get("identity_hidden") is not True or third.get("variant_order_hidden") is not True
            or third.get("human") is not True or third.get("qualified") is not True
            or not good(third.get("qualification_receipt_sha256"))):
            return "UNKNOWN_ADJUDICATION"

    rel = p.get("reliability")
    if not isinstance(rel, dict):
        return "UNKNOWN_RATER_RELIABILITY"
    statistic = rel.get("statistic")
    if (not isinstance(statistic, str) or statistic not in {"weighted_kappa", "ICC"}
        or not good(rel.get("uncertainty_receipt_sha256"))):
        return "UNKNOWN_RATER_RELIABILITY"

    part = p.get("partitions")
    if not isinstance(part, dict):
        return "UNKNOWN_FINAL_PARTITION"
    hashes = [part.get(k) for k in ("dev_sha256", "calibration_sha256", "final_sha256")]
    if (not all(good(x) for x in hashes) or len(set(hashes)) != 3
        or part.get("final_locked") is not True):
        return "UNKNOWN_FINAL_PARTITION"
    if part.get("final_accessed_by_candidate") is not False or part.get("final_accessed_by_authors") is not False:
        return "UNKNOWN_FINAL_CONTAMINATION"

    plan = p.get("sample_plan")
    if not isinstance(plan, dict) or plan.get("pre_registered") is not True or not good(plan.get("receipt_sha256")):
        return "UNKNOWN_SAMPLE_PLAN"
    thresholds = p.get("thresholds")
    if (not isinstance(thresholds, dict) or thresholds.get("pre_registered") is not True
        or not good(thresholds.get("contract_sha256"))
        or not isinstance(thresholds.get("noninferiority_rule_id"), str)
        or not thresholds["noninferiority_rule_id"].strip()
        or not isinstance(thresholds.get("eliminatory_rule_id"), str)
        or not thresholds["eliminatory_rule_id"].strip()):
        return "UNKNOWN_THRESHOLDS_NOT_PREREGISTERED"

    axes = p.get("metric_axes")
    if not isinstance(axes, list) or any(not isinstance(axis, str) or not axis.strip() for axis in axes):
        return "UNKNOWN_SEPARATE_METRIC_AXES"
    if not AXES.issubset(set(axes)):
        return "UNKNOWN_SEPARATE_METRIC_AXES"
    return "PASS"

def check_v3(p):
    guard = precheck(p)
    if guard != "PASS":
        return guard
    try:
        return source_check(p)
    except (TypeError, ValueError, OverflowError):
        return "UNKNOWN_MALFORMED_PACKET"

def source_cases():
    cases = []
    p = packet(); cases.append(("valid_n4_scope", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"))
    p = packet("N5"); cases.append(("valid_n5_domain_expert_scope", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"))
    p = packet("N3"); cases.append(("valid_n3_scope", p, "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"))
    p = packet(); del p["claim"]["domain"]; cases.append(("missing_domain", p, "UNKNOWN_SCOPE_REQUIRED"))
    p = packet(); del p["reference"]; cases.append(("missing_reference", p, "UNKNOWN_NO_QUALIFIED_REFERENCE"))
    p = packet(); p["reference"]["independent"] = False; cases.append(("non_independent_reference", p, "UNKNOWN_REFERENCE_QUALIFICATION_OR_SCOPE"))
    p = packet(); p["raters"][0]["blind"] = False; cases.append(("non_blind_rater", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["raters"] = p["raters"][:1]; cases.append(("single_rater", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["adjudication"] = {"disagreement": True, "third_rater": None}; cases.append(("disagreement_without_adjudicator", p, "UNKNOWN_ADJUDICATION"))
    p = packet(); del p["reliability"]["uncertainty_receipt_sha256"]; cases.append(("agreement_without_uncertainty", p, "UNKNOWN_RATER_RELIABILITY"))
    p = packet(); p["partitions"]["final_sha256"] = p["partitions"]["dev_sha256"]; cases.append(("final_partition_overlap", p, "UNKNOWN_FINAL_PARTITION"))
    p = packet(); p["partitions"]["final_accessed_by_authors"] = True; cases.append(("final_contamination", p, "UNKNOWN_FINAL_CONTAMINATION"))
    p = packet(); p["thresholds"]["pre_registered"] = False; cases.append(("thresholds_not_preregistered", p, "UNKNOWN_THRESHOLDS_NOT_PREREGISTERED"))
    p = packet(); p["global_level"] = "N4"; cases.append(("global_level_claim", p, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    p = packet(); p["aggregate_score"] = 0.9; cases.append(("compensatory_score", p, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    p = packet(); p["critical_failure"] = True; cases.append(("critical_failure", p, "BLOCK_CRITICAL_FAILURE"))
    p = packet(); p["reference"]["role"] = "junior"; cases.append(("n4_without_senior_reference", p, "UNKNOWN_REFERENCE_LEVEL_MISMATCH"))
    p = packet("N5"); p["reference"]["role"] = "senior"; cases.append(("n5_without_domain_expert_reference", p, "UNKNOWN_REFERENCE_LEVEL_MISMATCH"))
    p = packet(); p["metric_axes"] = ["result_accuracy"]; cases.append(("missing_separate_axes", p, "UNKNOWN_SEPARATE_METRIC_AXES"))
    p = packet(); p["claim"]["novel"] = False; cases.append(("non_novel_final_case", p, "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"))
    p = packet(); p["raters"][0]["identity_hidden"] = False; cases.append(("rater_identity_not_hidden", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    return cases

def source_mutations():
    valid = packet()
    mutations = []
    m = copy.deepcopy(valid); m["global_level"] = "N4"; mutations.append(("allow_global_level", m, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    m = copy.deepcopy(valid); m["aggregate_score"] = 1.0; mutations.append(("allow_compensatory_score", m, "UNKNOWN_GLOBAL_CLAIM_OR_COMPENSATORY_SCORE"))
    m = copy.deepcopy(valid); m["partitions"]["final_accessed_by_candidate"] = True; mutations.append(("allow_final_contamination", m, "UNKNOWN_FINAL_CONTAMINATION"))
    m = copy.deepcopy(valid); m["raters"][0]["blind"] = False; mutations.append(("allow_nonblind_rater", m, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    m = copy.deepcopy(valid); m["reference"]["independent"] = False; mutations.append(("allow_nonindependent_reference", m, "UNKNOWN_REFERENCE_QUALIFICATION_OR_SCOPE"))
    m = copy.deepcopy(valid); m["critical_failure"] = True; mutations.append(("compensate_critical_failure", m, "BLOCK_CRITICAL_FAILURE"))
    m = copy.deepcopy(valid); m["adjudication"]["disagreement"] = True; mutations.append(("allow_unadjudicated_disagreement", m, "UNKNOWN_ADJUDICATION"))
    m = copy.deepcopy(valid); m["raters"][0]["variant_order_hidden"] = False; mutations.append(("allow_visible_variant_order", m, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    return mutations

def new_counterexamples():
    cases = []
    p = packet(); p["claim"]["level"] = []; cases.append(("unhashable_claim_level", p, "UNKNOWN_SCOPE_REQUIRED"))
    p = packet(); p["reliability"]["statistic"] = []; cases.append(("unhashable_reliability_statistic", p, "UNKNOWN_RATER_RELIABILITY"))
    p = packet(); p["metric_axes"] = sorted(AXES) + [{}]; cases.append(("unhashable_metric_axis", p, "UNKNOWN_SEPARATE_METRIC_AXES"))
    p = packet(); p["raters"][0]["id"] = []; cases.append(("unhashable_rater_id", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["candidate"]["author_ids"] = [{}]; cases.append(("unhashable_author_id", p, "UNKNOWN_CANDIDATE_PROVENANCE"))
    p = packet(); p["claim"]["human_horizon_hours"] = float("nan"); cases.append(("nan_horizon", p, "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"))
    p = packet(); p["claim"]["human_horizon_hours"] = float("inf"); cases.append(("infinite_horizon", p, "UNKNOWN_FINAL_NOVELTY_OR_HORIZON"))
    p = packet(); p["critical_failure"] = 1; cases.append(("integer_critical_failure", p, "UNKNOWN_CRITICAL_DISPOSITION"))
    p = packet(); del p["critical_failure"]; cases.append(("missing_critical_failure", p, "UNKNOWN_CRITICAL_DISPOSITION"))
    p = packet(); p["raters"][0]["id"] = "   "; cases.append(("blank_rater_id", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["candidate"]["author_ids"] = ["   "]; cases.append(("blank_author_id", p, "UNKNOWN_CANDIDATE_PROVENANCE"))
    p = packet(); p["adjudication"] = {"disagreement": True, "third_rater": {
        "id": "   ", "blind": True, "independent": True, "identity_hidden": True,
        "variant_order_hidden": True, "human": True, "qualified": True,
        "qualification_receipt_sha256": h("6")}}
    cases.append(("blank_adjudicator_id", p, "UNKNOWN_ADJUDICATION"))
    p = packet(); p["critical_failure"] = 0; cases.append(("zero_critical_failure", p, "UNKNOWN_CRITICAL_DISPOSITION"))
    p = packet(); p["critical_failure"] = "false"; cases.append(("string_critical_failure", p, "UNKNOWN_CRITICAL_DISPOSITION"))
    p = packet(); p["adjudication"] = {"disagreement": True, "third_rater": {
        "id": [1], "blind": True, "independent": True, "identity_hidden": True,
        "variant_order_hidden": True, "human": True, "qualified": True,
        "qualification_receipt_sha256": h("6")}}
    cases.append(("untyped_adjudicator_id", p, "UNKNOWN_ADJUDICATION"))
    p = packet(); p["raters"][0].pop("human"); cases.append(("missing_rater_human_flag", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["raters"][0].pop("qualification_receipt_sha256"); cases.append(("missing_rater_qualification_receipt", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["candidate"]["author_ids"] = ["candidate-author", "candidate-author"]
    cases.append(("duplicate_author_ids", p, "UNKNOWN_CANDIDATE_PROVENANCE"))
    p = packet(); p["candidate"]["author_ids"] = [""]
    cases.append(("empty_author_id", p, "UNKNOWN_CANDIDATE_PROVENANCE"))
    p = packet(); p["raters"][0]["id"] = " blind-rater-1 "
    cases.append(("padded_rater_id", p, "UNKNOWN_INDEPENDENT_BLIND_RATERS"))
    p = packet(); p["candidate"]["author_ids"] = [" candidate-author "]
    cases.append(("padded_author_id", p, "UNKNOWN_CANDIDATE_PROVENANCE"))
    return cases

def main():
    cases = source_cases()
    mutations = source_mutations()
    new_cases = new_counterexamples()
    for name, p, expected in cases:
        actual = check_v3(p)
        assert actual == expected, (name, actual, expected)
    for name, p, expected in mutations:
        actual = check_v3(p)
        assert actual == expected, (name, actual, expected)

    type_cases = []
    for name, p, expected in new_cases[:5]:
        try:
            source_check(p)
        except TypeError:
            type_cases.append(name)
        else:
            raise AssertionError((name, "expected source TypeError"))
    assert len(type_cases) == 5, type_cases

    false_pass_cases = []
    source_already_rejected = []
    for name, p, expected in new_cases[5:]:
        actual = source_check(p)
        if name == "untyped_adjudicator_id":
            assert actual == "UNKNOWN_ADJUDICATION", (name, actual)
            source_already_rejected.append(name)
            continue
        assert actual == "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION", (name, actual)
        false_pass_cases.append(name)
    assert len(false_pass_cases) == 15, false_pass_cases
    assert len(source_already_rejected) == 1, source_already_rejected

    for name, p, expected in new_cases:
        actual = check_v3(p)
        assert actual == expected, (name, actual, expected)

    positive_third = packet()
    positive_third["adjudication"] = {"disagreement": True, "third_rater": {
        "id": "blind-rater-3", "blind": True, "independent": True,
        "identity_hidden": True, "variant_order_hidden": True, "human": True,
        "qualified": True, "qualification_receipt_sha256": h("6")}}
    assert check_v3(positive_third) == "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"

    zero_sha = packet()
    zero_sha["reference"]["qualification_receipt_sha256"] = "0" * 64
    assert check_v3(zero_sha) == "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"

    print("TI07_INTEGRATED_FAIL_CLOSED_GUARD_CANDIDATE_V3=PASS")
    print(f"ORIGINAL_SOURCE_CASES={len(cases)}/{len(cases)}")
    print(f"ORIGINAL_ADVERSARIAL_MUTATIONS={len(mutations)}/{len(mutations)}")
    print(f"SOURCE_TYPEERRORS_REPRODUCED={len(type_cases)}/{len(type_cases)}")
    print(f"SOURCE_FALSE_PASSES_REPRODUCED={len(false_pass_cases)}/{len(false_pass_cases)}")
    print(f"SOURCE_ALREADY_REJECTED_COUNTEREXAMPLES_PRESERVED={len(source_already_rejected)}/{len(source_already_rejected)}")
    print(f"NEW_COUNTEREXAMPLES_BLOCKED_OR_UNKNOWN={len(new_cases)}/{len(new_cases)}")
    print("HARNESS_CLASSIFICATION_CORRECTED_AFTER_SOURCE_RECHECK=PASS")
    print("VALID_THIRD_ADJUDICATOR_POSITIVE_CONTROL=PASS")
    print("ZERO_SHA256_ACCEPTED_AS_SYNTAX_ONLY=KNOWN_LIMITATION")
    print("GUARD_INTEGRATED_IN_CHECK_V3=PASS")
    print("FINITE_POSITIVE_HORIZON_REQUIRED=PASS")
    print("CRITICAL_FAILURE_EXACT_BOOL_REQUIRED=PASS")
    print("RATER_AND_AUTHOR_IDS_TYPED_NONBLANK_UNIQUE=PASS")
    print("ADJUDICATOR_ID_TYPED_NONBLANK_DISTINCT=PASS")
    print("METRIC_AXES_TYPED_BEFORE_SET=PASS")
    print("REAL_HUMAN_REFERENCE_AUTHENTICITY=UNKNOWN")
    print("FINAL_HOLDOUT_ORACLE=NOT_ACCESSED")
    print("MODEL_HERMES_QWEN_RUNTIME=NOT_EXECUTED")
    print("C2=STOP_NON_EXECUTED")
    print("QUALIFICATION=UNKNOWN")

if __name__ == "__main__":
    main()
