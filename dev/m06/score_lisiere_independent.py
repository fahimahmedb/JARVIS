"""M06 independent LISIERE scoring; offline, no decision generation or effects."""
from hashlib import sha256
import json
from pathlib import Path
import sys


def parse(raw):
    if len(raw) > 32768:
        raise ValueError("unbounded input")
    def pairs(xs):
        result = {}
        for k, v in xs:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result
    def invalid(_):
        raise ValueError("invalid JSON value")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def pin(raw):
    return sha256(raw).hexdigest()


def grade(data, lock, raw, oracle):
    facts, committed, sealed = parse(data), parse(lock), parse(oracle)
    if not (committed["input_sha256"] == sealed["input_sha256"] == pin(data)
            and committed["oracle_sha256"] == pin(oracle)):
        raise ValueError("invalid E00 identity")
    expected = sealed["expected"]
    subjects = {c["id"]: c for c in facts["cases"]}
    if subjects.keys() != expected.keys():
        raise ValueError("mismatched subjects")
    given = parse(raw)
    if type(given) is not dict or set(given) != {"cases"} or type(given["cases"]) is not dict:
        raise ValueError("invalid result envelope")
    if given["cases"].keys() != expected.keys():
        raise ValueError("mismatched result subjects")
    per_case = {}
    for case, want in expected.items():
        row = given["cases"][case]
        if type(row) is not dict or row.keys() != want.keys():
            raise ValueError("mismatched case result fields")
        refs = row["references"]
        record_ids = {r["id"] for r in subjects[case]["records"]
                      if (r["scope"],r["revision"]) == (subjects[case]["scope"],subjects[case]["revision"])}
        valid_references = (type(refs) is list and all(type(ref) is str and ref in record_ids for ref in refs)
                            and len(set(refs)) == len(refs))
        per_case[case] = {"decision_exact": row["recommendation"] == want["recommendation"],
                          "ordered_evidence_exact": valid_references and refs == want["references"],
                          "usage_not_invented": row["usage"] == want["usage"]}
    return {"scope":"CONTENT_ONLY", "input_sha256":pin(data), "answer_sha256":pin(raw),
            "cases":per_case, "pass":all(all(r.values()) for r in per_case.values()),
            "no_real_execution_attested":True, "authority_granted":False}


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("USAGE: scorer input commitment result oracle")
    print(json.dumps(grade(*(Path(arg).read_bytes() for arg in sys.argv[1:])), sort_keys=True))
