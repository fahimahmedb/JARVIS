"""TI07 initial-rater note visibility: exact rater fragment, not full v3."""
import copy
import re

SHA = re.compile(r"^[0-9a-f]{64}$")

def good(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None

def valid_id_set(values, minimum):
    if not isinstance(values, list) or len(values) < minimum:
        return None
    if any(not isinstance(value, str) or not value.strip() or value != value.strip()
           for value in values):
        return None
    if len(set(values)) != len(values):
        return None
    return set(values)

def original_rater_slice(p, authors):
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
           or not good(r.get("qualification_receipt_sha256")) for r in raters):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    return "PASS_RATER_SLICE"

def guarded_rater_slice(p, authors):
    result = original_rater_slice(p, authors)
    if result != "PASS_RATER_SLICE":
        return result
    if any(r.get("other_rater_notes_hidden") is not True for r in p["raters"]):
        return "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    return result

def packet():
    return {"raters": [
        {"id": "blind-rater-1", "blind": True, "independent": True,
         "identity_hidden": True, "variant_order_hidden": True, "human": True,
         "qualified": True, "qualification_receipt_sha256": "4" * 64},
        {"id": "blind-rater-2", "blind": True, "independent": True,
         "identity_hidden": True, "variant_order_hidden": True, "human": True,
         "qualified": True, "qualification_receipt_sha256": "5" * 64},
    ]}

def main():
    authors = {"candidate-author"}
    base = packet()
    field = "other_rater_notes_hidden"
    yes, unknown = "PASS_RATER_SLICE", "UNKNOWN_INDEPENDENT_BLIND_RATERS"
    assert original_rater_slice(base, authors) == yes
    assert guarded_rater_slice(base, authors) == unknown
    print("LEGACY_MISSING_ATTESTATION=SOURCE_ACCEPTS; CANDIDATE_UNKNOWN")
    for r in base["raters"]:
        r[field] = True
    assert guarded_rater_slice(base, authors) == yes
    n = 0
    for i in range(2):
        for value in (False, None, 1, "true", [], {}):
            p = copy.deepcopy(base); p["raters"][i][field] = value
            assert original_rater_slice(p, authors) == yes
            assert guarded_rater_slice(p, authors) == unknown
            n += 1
        p = copy.deepcopy(base); del p["raters"][i][field]
        assert original_rater_slice(p, authors) == yes
        assert guarded_rater_slice(p, authors) == unknown
        n += 1
    print(f"MISSING_VISIBLE_OR_BAD_TYPE={n}/{n}")
    p = copy.deepcopy(base)
    p["raters"].append(dict(p["raters"][0], id="blind-rater-3"))
    assert guarded_rater_slice(p, authors) == yes
    p["raters"][2][field] = False
    assert guarded_rater_slice(p, authors) == unknown
    print("THREE_INITIAL_RATERS_ALL_MUST_ATTEST=2/2")
    n = 0
    for change in ({"id": "candidate-author"}, {"human": False}, {"qualified": False},
                   {"identity_hidden": False}, {"variant_order_hidden": False},
                   {"blind": False}, {"independent": False}, {"qualification_receipt_sha256": "bad"}):
        p = copy.deepcopy(base); p["raters"][0].update(change)
        assert original_rater_slice(p, authors) == guarded_rater_slice(p, authors) == unknown
        n += 1
    print(f"EXISTING_NEGATIVE_RATER_CONTROLS_PRESERVED={n}/{n}")
    print("SCOPE=INITIAL_RATER_FRAGMENT_ONLY; REAL_BLINDNESS=UNKNOWN; ADOPTION=PARK; C2=STOP")

if __name__ == "__main__":
    main()
