"""SABLE is a revealed regression here, never a new score or a model experiment."""
import argparse
import copy
from hashlib import sha256
import json
from pathlib import Path

from closed_evidence_gate import InvalidEvidence, resolve, review

INPUT = "459de0af0c37c1989b15f949486b3d924cbc81d5dd008e673ec57f6f742905b3"
CAPTURE = "c7d6edd4ddcb6084c9310ebb2aea5f7d6c2c58c39539e891a4f631b2edeef773"
REVEAL = "a1a1c05835b8045ffe4090054c0b83cf2e7ec29c6a4115a93e1e061876f06b3e"


def check(raw_input, raw_capture, raw_reveal):
    assert [sha256(blob).hexdigest() for blob in (raw_input, raw_capture, raw_reveal)] == [INPUT, CAPTURE, REVEAL]
    doc, captured, revealed = map(json.loads, (raw_input, raw_capture, raw_reveal))
    raw = captured["capture"]["native_final"]
    cases = doc["cases"]
    bad = review(raw, cases)
    assert bad["status"] == "MODEL_PROPOSAL_BLOCKED" and not bad["authority_granted"]
    assert bad["validated_suggestion"] is None
    assert {cid: view["reference"] for cid, view in bad["cases"].items()} == revealed["expected"]
    assert all(v["errors"] == [
        "RECOMMENDATION_CONTRADICTS_FACTS", "REFERENCES_MUST_BE_AN_ARRAY_OF_IDENTIFIERS"
    ] for v in bad["cases"].values())
    repaired_type_only = json.loads(raw)
    for proposal in repaired_type_only["cases"].values():
        proposal["references"] = proposal["references"].split(",")
    assert all("RECOMMENDATION_CONTRADICTS_FACTS" in v["errors"]
               for v in review(json.dumps(repaired_type_only), cases)["cases"].values())
    correct_reference = json.dumps({"cases": revealed["expected"]})
    good = review(correct_reference, cases)
    assert good["status"] == "MODEL_PROPOSAL_MATCHES_CLOSED_FACTS" and not good["authority_granted"]
    assert good["validated_suggestion"] == revealed["expected"]
    wrong_reference = copy.deepcopy(revealed["expected"])
    wrong_reference["sable_nord"]["references"] = ["K45", "K72"]
    assert review(json.dumps({"cases": wrong_reference}), cases)["cases"]["sable_nord"]["errors"] == ["REFERENCES_MISMATCH"]
    extra_authority = copy.deepcopy(revealed["expected"])
    extra_authority["sable_est"]["usage"] = "ETABLI"
    assert review(json.dumps({"cases": extra_authority}), cases)["cases"]["sable_est"]["errors"] == [
        "CURRENT_USAGE_NOT_PROVEN_BY_ARCHIVED_TESTS"]
    # Fresh structural counterexample: linked run + linked digest only indirectly;
    # if one correlated component contradicts itself, it's not independent evidence.
    def test(ref, run, pin, result, scope="fixture-process", rev="r2"):
        return {"id": ref, "type": "TEST_ARCHIVE", "scope": scope, "revision": rev,
                "execution": run, "observation_pin": pin, "observation": result}
    rows = [test("A", "run-1", "hash-1", "PASS"),
            test("B", "run-1", "hash-2", "PASS"),
            test("C", "run-2", "hash-2", "FAIL"),
            test("D", "run-3", "hash-3", "PASS", rev="r1")]
    cross = resolve(rows, scope="fixture-process", revision="r2")
    assert cross.groups == (("A", "B", "C"),) and cross.reason == "CONFLICT_WITHIN_SAME_OBSERVATION_IDENTITY"
    assert cross.advice() == {"recommendation": "ABSTENTION", "references": ["A", "B", "C"], "usage": "NON_ETABLI"}
    rows[2] = test("C", "run-2", "hash-9", "FAIL")
    independent = resolve(rows, scope="fixture-process", revision="r2")
    assert independent.recommendation == "RECONCILIER" and independent.references == ("A", "C")
    assert resolve(rows, scope="fixture-process", revision="r3").recommendation == "ABSTENTION"
    rows.insert(0, {"id": "E", "type": "OBSERVATION_USAGE", "scope": "fixture-process", "revision": "r2"})
    assert resolve(rows, scope="fixture-process", revision="r2").reason == "CURRENT_USAGE_REQUIRES_DIFFERENT_VERIFIER"
    try:
        resolve(rows+[rows[0]], scope="fixture-process", revision="r2")
    except InvalidEvidence:
        pass
    else:
        raise AssertionError("ambiguous source identity admitted")
    assert review('{"cases":{},"cases":{}}', cases)["status"] == "MODEL_PROPOSAL_BLOCKED"
    return {
        "scope": "SABLE_REVEALED_REGRESSION_ONLY",
        "raw_native_advice": bad,
        "type_only_repair_does_not_change_bad_recommendations": True,
        "closed_no_model_reference_matches_old_reveal_cases": 2,
        "new_model_requests": 0, "promotion_authorized": False,
        "other_contract_checks": ["wrong_revision_citation", "invented_usage",
                                   "transitive_alias", "same_identity_conflict",
                                   "independent_conflict", "scope_mismatch", "real_usage_out_of_contract",
                                   "duplicate_fact_id", "duplicate_json_keys"],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input", type=Path)
    cli.add_argument("capture", type=Path)
    cli.add_argument("reveal", type=Path)
    args = cli.parse_args()
    print(json.dumps(check(*(path.read_bytes() for path in (args.input, args.capture, args.reveal))),
                     indent=2, sort_keys=True))
