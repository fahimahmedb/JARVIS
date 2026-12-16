#!/usr/bin/env python3
"""TI07 scratch-only composition probe for the adjudicator/rater ID binding gap.

Candidate source is an exact copy of the pinned v2 blob. Only its four predicate
helpers are AST-loaded; the original 38-case block is not rerun.
"""
import ast
import inspect
import math
import re
from pathlib import Path

source_path = Path(__file__).with_name("candidate_v2.py")
source = source_path.read_text(encoding="utf-8")
tree = ast.parse(source, filename=str(source_path))
wanted = {"good_sha", "id_set", "rater_guard", "adjudicator_guard"}
body = []
for node in tree.body:
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        body.append(node)
    elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SHA" for t in node.targets):
        body.append(node)
    elif isinstance(node, ast.FunctionDef) and node.name in wanted:
        body.append(node)
namespace = {"math": math, "re": re}
exec(compile(ast.Module(body=body, type_ignores=[]), str(source_path), "exec"), namespace)

rater_guard = namespace["rater_guard"]
adjudicator_guard = namespace["adjudicator_guard"]

def compose_validate_and_adjudicate(raters, author_ids, adjudication):
    """No caller-supplied rater_ids: derive them only after rater_guard passes."""
    verdict = rater_guard(raters, author_ids)
    if verdict != "PASS":
        return verdict
    validated_rater_ids = [r["id"] for r in raters]
    return adjudicator_guard(adjudication, validated_rater_ids, author_ids)

def sha(ch):
    return ch * 64

authors = ["candidate-author"]
raters = [
    {"id":"r1","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,
     "human":True,"qualified":True,"qualification_receipt_sha256":sha("1")},
    {"id":"r2","blind":True,"independent":True,"identity_hidden":True,"variant_order_hidden":True,
     "human":True,"qualified":True,"qualification_receipt_sha256":sha("2")},
]
def third(rater_id, receipt="3"):
    return {"id":rater_id,"blind":True,"independent":True,"identity_hidden":True,
            "variant_order_hidden":True,"human":True,"qualified":True,
            "qualification_receipt_sha256":sha(receipt)}

def outcome(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        return f"RAISED:{type(exc).__name__}"

cases = []
def check(name, actual, expected):
    ok = actual == expected
    cases.append((name, actual, expected, ok))
    print(f"{name}: actual={actual}; expected={expected}; match={'PASS' if ok else 'FAIL'}")
    assert ok, (name, actual, expected)

check("valid_distinct_third", compose_validate_and_adjudicate(raters, authors,
      {"disagreement":True,"third_rater":third("r3")}), "PASS")
for rid in ("r1", "r2"):
    check(f"third_overlaps_{rid}", compose_validate_and_adjudicate(raters, authors,
          {"disagreement":True,"third_rater":third(rid)}),
          "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")
check("third_overlaps_author", compose_validate_and_adjudicate(raters, authors,
      {"disagreement":True,"third_rater":third("candidate-author")}),
      "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")

# Reproduce the prior bypass and show that the composition function closes it.
overlap = {"disagreement":True,"third_rater":third("r1")}
old_decoy_result = adjudicator_guard(overlap, ["decoy-rater-a","decoy-rater-b"], authors)
new_bound_result = compose_validate_and_adjudicate(raters, authors, overlap)
check("old_decoy_id_bypass", old_decoy_result, "PASS")
check("composition_uses_validated_rater_ids", new_bound_result,
      "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")

duplicate = [dict(raters[0]), dict(raters[1])]
duplicate[1]["id"] = "r1"
check("duplicate_rater_registry", compose_validate_and_adjudicate(duplicate, authors,
      {"disagreement":False}), "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
malformed = [dict(raters[0]), dict(raters[1])]
malformed[0]["id"] = []
check("unhashable_rater_id", compose_validate_and_adjudicate(malformed, authors,
      {"disagreement":False}), "UNKNOWN_HUMAN_RATER_QUALIFICATION_OR_BLINDNESS")
check("empty_author_registry", compose_validate_and_adjudicate(raters, [],
      {"disagreement":False}), "UNKNOWN_CANDIDATE_PROVENANCE")
check("no_disagreement", compose_validate_and_adjudicate(raters, authors,
      {"disagreement":False,"third_rater":None}), "PASS")
check("missing_third_on_disagreement", compose_validate_and_adjudicate(raters, authors,
      {"disagreement":True}), "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION")

# Explicit known limitations: this helper cannot authenticate caller-supplied author IDs
# or the real identity behind syntactically valid qualification receipt hashes.
decoy_author_registry = ["decoy-author"]
check("untrusted_author_registry_can_pass_actual_author",
      compose_validate_and_adjudicate(raters, decoy_author_registry,
      {"disagreement":True,"third_rater":third("candidate-author")}), "PASS")
zero_hash_raters = [dict(r, qualification_receipt_sha256="0"*64) for r in raters]
check("zero_hash_qualification_receipts_are_syntactically_accepted",
      compose_validate_and_adjudicate(zero_hash_raters, authors,
      {"disagreement":True,"third_rater":third("r3","0")}), "PASS")

sig = str(inspect.signature(compose_validate_and_adjudicate))
assert "rater_ids" not in sig
print("CALLER_SUPPLIED_RATER_IDS_PARAMETER=NOT_ACCEPTED")
print(f"COMPOSITION_CASES={len(cases)}")
print(f"EXPECTED_OUTCOMES_MATCHED={sum(int(x[3]) for x in cases)}/{len(cases)}")
print("RATER_ID_BINDING_GAP_CLOSED_IN_SCRATCH_COMPOSITION=PASS")
print("AUTHOR_REGISTRY_PROVENANCE=UNKNOWN")
print("HUMAN_IDENTITY_AND_QUALIFICATION_PROVENANCE=UNKNOWN")
print("ZERO_HASH_AND_DECOY_AUTHOR_REGISTRY=KNOWN_LIMITATIONS")
print("REAL_HUMAN_OR_MODEL_RUNTIME_ORACLE_QUANT_C2=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("PRODUCT_PATCH=NOT_APPLIED")
print("ADOPTION=NOT_CLAIMED")
