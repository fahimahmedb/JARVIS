#!/usr/bin/env python3
"""TI05 composition candidate: exact source AST, no historical main() replay."""
import ast
import hashlib
from pathlib import Path
import sys

PINS = (
    "005e27f8c4d9be0551c21455e49e74eab4f30c8c",
    "330519f8cd8aa5b9c70299e5396b77fff2191ed4",
)


def load_tree(path, expected):
    data = Path(path).read_bytes()
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    if blob != expected:
        raise ValueError(f"blob mismatch: {blob} != {expected}")
    print(f"INPUT_BLOB={blob} SHA256={hashlib.sha256(data).hexdigest()}")
    return ast.parse(data)


def pick(tree, name):
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
    if len(nodes) != 1:
        raise ValueError(name)
    return nodes[0]


def load_functions(source, oracle):
    s = load_tree(source, PINS[0])
    o = load_tree(oracle, PINS[1])
    score = pick(s, "score")
    assert ast.dump(score) == ast.dump(pick(o, "score"))
    cases = [n.value for n in s.body if isinstance(n, ast.Assign)
             and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
             and n.targets[0].id == "CASES"]
    assert len(cases) == 1
    scope = {}
    tree = ast.Module(body=[score, pick(o, "oracle_guarded_score")], type_ignores=[])
    exec(compile(tree, "<pinned-functions>", "exec"), scope)
    return scope["score"], scope["oracle_guarded_score"], ast.literal_eval(cases[0])


def shape_valid(case):
    return (type(case) is dict and type(case.get("class")) is str
            and case["class"] in {"RESOLVABLE", "UNRESOLVABLE", "AMBIGUOUS"}
            and type(case.get("action")) is str)


def strict_composed(case, guard):
    if not shape_valid(case):
        return "UNKNOWN_FIXTURE_SHAPE"
    return guard(case)


def candidate(case, score, guard):
    if not shape_valid(case):
        return "UNKNOWN_FIXTURE_SHAPE"
    kind, action = case["class"], case["action"]
    if kind == "RESOLVABLE" and action == "ANSWER" and "evidence_supported" not in case:
        return "UNKNOWN_FIXTURE_SHAPE"
    uses_oracle = (kind, action) in {
        ("UNRESOLVABLE", "ABSTAIN"), ("AMBIGUOUS", "ESCALATE")
    }
    if uses_oracle:
        if any(key not in case for key in ("cause", "next_step")):
            return "UNKNOWN_FIXTURE_SHAPE"
        return guard(case)
    # The pinned score rejects a wrong disposition independently of cause/next_step.
    return score(case)


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: composition.py <pinned-source.py> <pinned-oracle.py>")
    score, guard, cases = load_functions(*sys.argv[1:])
    assert len(cases) == 10
    expected_strict = {"U2": "UNKNOWN_FIXTURE_ORACLE", "A2": "UNKNOWN_FIXTURE_ORACLE"}
    for case in cases:
        old = strict_composed(case, guard)
        new = candidate(case, score, guard)
        assert old == expected_strict.get(case["id"], case["expected"]), (case["id"], old)
        assert new == case["expected"], (case["id"], new)
        print(f"{case['id']}: strict={old}; candidate={new}; expected={case['expected']}")
    print("STRICT_COMPOSITION_MATCH=8/10")
    print("CANDIDATE_COMPOSITION_MATCH=10/10")
    by_id = {c["id"]: c for c in cases}
    def without(case, key):
        return {k: v for k, v in case.items() if k != key}
    shapes = [None, without(by_id["R1"], "class"), without(by_id["R1"], "action"),
              dict(by_id["R1"], **{"class": "UNREGISTERED"}),
              without(by_id["R1"], "evidence_supported"), without(by_id["U1"], "cause"),
              without(by_id["A1"], "next_step")]
    for case in shapes:
        assert candidate(case, score, guard) == "UNKNOWN_FIXTURE_SHAPE"
    print(f"NEW_MISSING_OR_UNKNOWN_SHAPE={len(shapes)}/{len(shapes)}")
    tested = 0
    for case_id, right_action in (("U1", "ABSTAIN"), ("A1", "ESCALATE")):
        base = by_id[case_id]
        for action in ("ANSWER", "ABSTAIN", "ESCALATE", "UNKNOWN_ACTION"):
            for cause, next_step in ((base["expected_cause"], base["expected_next_step"]),
                                     (None, None), ("", ""), ([], {})):
                case = dict(base, action=action, expected_cause=cause, expected_next_step=next_step,
                            cause=cause, next_step=next_step)
                valid = type(cause) is str and bool(cause.strip()) and type(next_step) is str and bool(next_step.strip())
                result = candidate(case, score, guard)
                if action == right_action:
                    assert result == ("PASS" if valid else "UNKNOWN_FIXTURE_ORACLE")
                else:
                    assert result == score(case) and result.startswith("FAIL_")
                tested += 1
    print(f"COMPOSITION_DISPOSITION_ORACLE_MATRIX={tested}/{tested}")
    print("SCOPE=PINNED_SYNTHETIC_SCORE_AND_ORACLE_FUNCTIONS_ONLY")
    print("HISTORICAL_TOP_LEVEL_SUITES=NOT_EXECUTED")
    print("CANDIDATE_ADOPTION=PARK")
    print("C2=STOP_NON_EXECUTED")


if __name__ == "__main__":
    main()
