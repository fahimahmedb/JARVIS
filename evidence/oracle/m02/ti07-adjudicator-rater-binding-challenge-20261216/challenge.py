#!/usr/bin/env python3
"""New negative challenge against exact TI07 candidate-v2 predicate functions.

The candidate file is an exact copy of the pinned evidence blob. AST extraction loads
only the four predicate helpers; the candidate's existing 38-case fixture block is not
executed again. This challenge tests a new input-binding counterexample.
"""
import ast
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
sha = lambda c: c * 64
authors = ["candidate-author"]
raters = [
    {"id": "r1", "blind": True, "independent": True, "identity_hidden": True,
     "variant_order_hidden": True, "human": True, "qualified": True,
     "qualification_receipt_sha256": sha("1")},
    {"id": "r2", "blind": True, "independent": True, "identity_hidden": True,
     "variant_order_hidden": True, "human": True, "qualified": True,
     "qualification_receipt_sha256": sha("2")},
]
third_rater_overlapping = {
    "id": "r1", "blind": True, "independent": True, "identity_hidden": True,
    "variant_order_hidden": True, "human": True, "qualified": True,
    "qualification_receipt_sha256": sha("3"),
}
third_rater_distinct = dict(third_rater_overlapping, id="r3")
adjudication_overlap = {"disagreement": True, "third_rater": third_rater_overlapping}
adjudication_distinct = {"disagreement": True, "third_rater": third_rater_distinct}

rater_result = rater_guard(raters, authors)
assert rater_result == "PASS", rater_result
print("CASE_VALID_RATER_REGISTRY=" + rater_result)

actual_rater_ids = [r["id"] for r in raters]
bound_overlap = adjudicator_guard(adjudication_overlap, actual_rater_ids, authors)
assert bound_overlap == "UNKNOWN_ADJUDICATOR_BLINDNESS_OR_QUALIFICATION", bound_overlap
print("CASE_OVERLAP_WITH_BOUND_RATER_IDS=" + bound_overlap)

bound_distinct = adjudicator_guard(adjudication_distinct, actual_rater_ids, authors)
assert bound_distinct == "PASS", bound_distinct
print("CASE_DISTINCT_ADJUDICATOR_WITH_BOUND_IDS=" + bound_distinct)

decoy_rater_ids = ["decoy-rater-a", "decoy-rater-b"]
unbound_overlap = adjudicator_guard(adjudication_overlap, decoy_rater_ids, authors)
assert unbound_overlap == "PASS", unbound_overlap
print("CASE_OVERLAP_WITH_UNBOUND_DECOY_IDS=" + unbound_overlap)
print("FINDING_ADJUDICATOR_RATER_ID_INPUT_NOT_BOUND=REPRODUCED")
print("EXISTING_38_CASE_FIXTURE_BLOCK=NOT_REEXECUTED")
print("REAL_HUMAN_IDENTITY_OR_REGISTRY=NOT_TESTED")
print("C2=STOP_NON_EXECUTED")
