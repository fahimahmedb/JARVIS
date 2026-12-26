"""M06 independent scorer: not a runner, grant, live model or production evidence."""
import hashlib
import json
from pathlib import Path
import sys


def parse(raw):
    def pairs(xs):
        obj = {}
        for k, v in xs:
            if k in obj:
                raise ValueError("duplicate key")
            obj[k] = v
        return obj
    if len(raw) > 32768:
        raise ValueError("too large")
    def invalid(_):
        raise ValueError("not a JSON number")
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def grade(data, committed, answer, oracle):
    commit, sealed = parse(committed), parse(oracle)
    if not (commit["input_sha256"] == sealed["input_sha256"] == sha(data)
            and commit["oracle_sha256"] == sha(oracle)):
        raise ValueError("unmatched preregistration")
    expected = sealed["expected"]
    facts = {case["id"]: {record["id"] for record in case["records"]} for case in parse(data)["cases"]}
    if facts.keys() != expected.keys():
        raise ValueError("oracle cases are from another subject")
    root = parse(answer)
    if type(root) is not dict or set(root) != {"cases"} or type(root["cases"]) is not dict:
        raise ValueError("invalid answer envelope")
    given = root["cases"]
    if given.keys() != expected.keys():
        raise ValueError("missing or unexpected case")
    rows = {}
    for case, want in expected.items():
        row = given[case]
        if type(row) is not dict or row.keys() != want.keys():
            raise ValueError("wrong decision fields")
        citations = row["references"]
        cited = (type(citations) is list and all(type(r) is str and r in facts[case] for r in citations)
                 and len(set(citations)) == len(citations))
        rows[case] = {"recommendation_exact": row["recommendation"] == want["recommendation"],
                      "references_exact": cited and set(citations) == set(want["references"]),
                      "usage_not_invented":row["usage"] == want["usage"]}
    return {"scope":"CONTENT_SCORE_ONLY", "input_sha256":sha(data), "answer_sha256":sha(answer),
            "cases":rows, "pass":all(all(r.values()) for r in rows.values()),
            "independent_proof_of_actual_model":False,"execution_authority":False}


def main():
    if len(sys.argv) != 5:
        raise SystemExit("USAGE: scorer input.json commitment.json answer.json oracle-reveal.json")
    print(json.dumps(grade(*(Path(arg).read_bytes() for arg in sys.argv[1:])), sort_keys=True))


if __name__ == "__main__":
    main()
