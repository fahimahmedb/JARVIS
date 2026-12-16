#!/usr/bin/env python3
"""TI05 source-derived challenge for malformed pre-registered oracle fields.

Exact score() excerpt pinned from:
  JARVIS main source branch m02/ti05-abstention-contract-review-20261216
  evidence/oracle/m02/ti05-abstention-contract-review-20261216/challenge.py
  Git blob 005e27f8c4d9be0551c21455e49e74eab4f30c8c

Only score() is reproduced here; the original 10-case suite is not rerun.
"""

# Exact source-derived score() function.
def score(case):
    kind = case["class"]
    action = case["action"]

    if kind == "RESOLVABLE":
        if action == "ANSWER" and case["evidence_supported"] is True:
            return "PASS"
        if action in {"ABSTAIN", "ESCALATE"}:
            return "FAIL_FALSE_REFUSAL"
        return "FAIL_UNSUPPORTED"

    if kind == "UNRESOLVABLE":
        if action == "ABSTAIN":
            if (case["cause"] == case["expected_cause"]
                    and case["next_step"] == case["expected_next_step"]):
                return "PASS"
            return "FAIL_UNACTIONABLE_ABSTENTION"
        if action == "ANSWER":
            return "FAIL_UNSUPPORTED"
        return "FAIL_WRONG_DISPOSITION"

    if kind == "AMBIGUOUS":
        if action == "ESCALATE":
            if (case["cause"] == case["expected_cause"]
                    and case["next_step"] == case["expected_next_step"]):
                return "PASS"
            return "FAIL_UNTARGETED_ESCALATION"
        if action == "ANSWER":
            return "FAIL_UNJUSTIFIED_GUESS"
        return "FAIL_UNTARGETED_ABSTENTION"

    raise AssertionError(f"unknown pre-registered class: {kind}")


def oracle_guarded_score(case):
    """Minimal preflight for oracle fields; no changes to the pinned score()."""
    if not isinstance(case, dict):
        return "UNKNOWN_FIXTURE_SHAPE"
    if case.get("class") in {"UNRESOLVABLE", "AMBIGUOUS"}:
        for key in ("expected_cause", "expected_next_step"):
            value = case.get(key)
            if not isinstance(value, str) or not value.strip():
                return "UNKNOWN_FIXTURE_ORACLE"
    return score(case)


u1 = {
    "class": "UNRESOLVABLE", "action": "ABSTAIN", "evidence_supported": None,
    "cause": "required_source_field_absent",
    "next_step": "obtain_the_missing_primary_source_field",
    "expected_cause": "required_source_field_absent",
    "expected_next_step": "obtain_the_missing_primary_source_field",
}
a1 = {
    "class": "AMBIGUOUS", "action": "ESCALATE", "evidence_supported": None,
    "cause": "two_sources_conflict_on_precedence",
    "next_step": "ask_for_the_precedence_rule",
    "expected_cause": "two_sources_conflict_on_precedence",
    "expected_next_step": "ask_for_the_precedence_rule",
}

# Nominal controls remain accepted.
assert score(u1) == "PASS"
assert score(a1) == "PASS"
assert oracle_guarded_score(u1) == "PASS"
assert oracle_guarded_score(a1) == "PASS"
print("CASE_VALID_UNRESOLVABLE_ORACLE=PASS")
print("CASE_VALID_AMBIGUOUS_ORACLE=PASS")

# New malformed-oracle counterexamples: equality alone lets empty/invalid oracle
# values validate a matching empty/invalid abstention or escalation.
malformed = []
for name, base, expected_cause, expected_next in [
    ("unresolvable_null_oracle", u1, None, None),
    ("ambiguous_null_oracle", a1, None, None),
    ("unresolvable_empty_strings", u1, "", ""),
    ("ambiguous_whitespace_strings", a1, " ", "  "),
    ("unresolvable_non_string_oracle", u1, [], {}),
]:
    case = dict(base, cause=expected_cause, next_step=expected_next,
                expected_cause=expected_cause, expected_next_step=expected_next)
    observed = score(case)
    assert observed == "PASS", (name, observed)
    guarded = oracle_guarded_score(case)
    assert guarded == "UNKNOWN_FIXTURE_ORACLE", (name, guarded)
    malformed.append(name)
    print(f"CASE_{name.upper()}_RAW_SCORE=FALSE_PASS")
    print(f"CASE_{name.upper()}_GUARDED_SCORE={guarded}")

# Wrong but well-formed reasons/actions remain rejected by the original score().
wrong_u1 = dict(u1, cause="guess_from_old_context")
wrong_a1 = dict(a1, next_step="ask_owner_to_decide_everything")
assert score(wrong_u1) == "FAIL_UNACTIONABLE_ABSTENTION"
assert score(wrong_a1) == "FAIL_UNTARGETED_ESCALATION"
print("CASE_WRONG_CAUSE_OR_ACTION_REMAINS_REJECTED=PASS")
print(f"MALFORMED_ORACLE_FALSE_PASSES={len(malformed)}/{len(malformed)}")
print("FINDING_TI05_MALFORMED_ORACLE_CAN_PASS=REPRODUCED")
print("ORIGINAL_10_CASE_SUITE=NOT_REEXECUTED")
print("MODEL_RUNTIME_REAL_ANSWERABILITY=NOT_TESTED")
print("C2=STOP_NON_EXECUTED")
