#!/usr/bin/env python3
"""Verify the exact TI07 synthetic v3 note-blinding composition, offline."""
import ast
import copy
import hashlib
import pathlib
import sys
import types

OLD = "8478b49e4f6204508488ba666257b5529151bd05"
NEW = "6cedb0bde6bfdf4e134faa1bf5b7156c639ff3b3"
FIELD = "other_rater_notes_hidden"
GOOD = "PASS_EVIDENCE_PACKET_COMPLETE_NO_LEVEL_QUALIFICATION"
BAD = "UNKNOWN_INDEPENDENT_BLIND_RATERS"
GUARD_LINE = '           or r.get("other_rater_notes_hidden") is not True\n'

def blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

def load(raw, name):
    mod = types.ModuleType(name)
    exec(compile(raw, name + ".py", "exec"), mod.__dict__)
    return mod

def main():
    before, after = (pathlib.Path(x).read_bytes() for x in sys.argv[1:])
    assert blob(before) == OLD and blob(after) == NEW
    print("SOURCE_BLOB_PINS=2/2")
    old, new = load(before, "baseline"), load(after, "composed")
    a, b = before.decode(), after.decode()
    fixture_line = '             "other_rater_notes_hidden": True,\n'
    assert b.count(fixture_line) == 2 and b.count(GUARD_LINE) == 1
    assert b.replace(fixture_line, "").replace(GUARD_LINE, "") == a
    print("EXACT_DIFF=3_ADDITIONS_ONLY")
    # Verify top-level function bodies other than the two expected changes.
    def funcs(s):
        return {f.name: ast.dump(f) for f in ast.parse(s).body if isinstance(f, ast.FunctionDef)}
    fa, fb = funcs(a), funcs(b)
    assert fa.keys() == fb.keys()
    assert {k for k in fa if fa[k] != fb[k]} == {"packet", "precheck"}
    print("UNCHANGED_FUNCTIONS_EXCEPT_PACKET_AND_PRECHECK=PASS")
    # Regressions on the new composition, not a replay of the original terminal.
    for name in ("source_cases", "source_mutations", "new_counterexamples"):
        cases = getattr(new, name)()
        for case, p, expected in cases:
            assert new.check_v3(p) == expected, (name, case, expected)
        print(name.upper() + "=" + str(len(cases)) + "/" + str(len(cases)))
    p = old.packet()
    assert old.check_v3(p) == GOOD and new.check_v3(p) == BAD
    assert new.check_v3(new.packet()) == GOOD
    print("LEGACY_AND_NOMINAL=2/2")

    mutant = load(b.replace(GUARD_LINE, "").encode(), "guard_removed")
    negatives = 0
    for i in range(2):
        for value in (False, None, 0, 1, "true", [], {}):
            p = new.packet()
            p["raters"][i][FIELD] = value
            assert old.check_v3(p) == mutant.check_v3(p) == GOOD
            assert new.check_v3(p) == BAD
            negatives += 1
        p = new.packet()
        del p["raters"][i][FIELD]
        assert old.check_v3(p) == mutant.check_v3(p) == GOOD
        assert new.check_v3(p) == BAD
        negatives += 1
    assert negatives == 16
    print("FULL_PACKET_NEW_NEGATIVES=16/16")
    print("GUARD_REMOVAL_MUTATION_KILLED=16/16")

    p = new.packet()
    p["raters"].append(dict(p["raters"][0], id="initial-3"))
    assert new.check_v3(p) == GOOD
    del p["raters"][2][FIELD]
    assert new.check_v3(p) == BAD
    print("THREE_INITIAL_RATERS=2/2")
    p = new.packet()
    third = dict(p["raters"][0], id="adjudicator-3")
    del third[FIELD]
    p["adjudication"] = {"disagreement": True, "third_rater": third}
    assert new.check_v3(p) == GOOD
    p["adjudication"]["third_rater"]["id"] = p["raters"][0]["id"]
    assert new.check_v3(p) == "UNKNOWN_ADJUDICATION"
    print("ADJUDICATOR_SCOPE_AND_DISTINCTNESS=2/2")

    assert new.check_v3({"critical_failure": True}) == "BLOCK_CRITICAL_FAILURE"
    p = old.packet()
    p["critical_failure"] = True
    assert new.check_v3(p) == "BLOCK_CRITICAL_FAILURE"
    print("CRITICAL_VETO_PRECEDENCE=2/2")
    p = old.packet()
    del p["claim"]
    assert new.check_v3(p) == "UNKNOWN_SCOPE_REQUIRED"
    p = old.packet()
    del p["candidate"]
    assert new.check_v3(p) == "UNKNOWN_CANDIDATE_PROVENANCE"
    p = old.packet()
    del p["reference"]
    assert new.check_v3(p) == "UNKNOWN_NO_QUALIFIED_REFERENCE"
    p = old.packet()
    p["critical_failure"] = None
    assert new.check_v3(p) == "UNKNOWN_CRITICAL_DISPOSITION"
    print("EARLIER_GUARDS_PRECEDENCE=4/4")
    p = new.packet()
    p["adjudication"]["disagreement"] = True
    assert new.check_v3(p) == "UNKNOWN_ADJUDICATION"
    del p["raters"][0][FIELD]
    assert new.check_v3(p) == BAD
    print("RATER_BEFORE_ADJUDICATION=2/2")
    p = new.packet()
    original = copy.deepcopy(p)
    assert new.check_v3(p) == GOOD and p == original
    print("INPUT_NOT_MUTATED=PASS")
    print("TI07_FULL_COMPOSITION=PASS; AUTHENTIC_BLINDNESS=UNKNOWN; ADOPTION=PARK; C2=STOP/NON_EXECUTED")

if __name__ == "__main__":
    main()
