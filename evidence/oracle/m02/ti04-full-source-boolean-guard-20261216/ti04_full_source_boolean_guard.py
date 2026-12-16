import copy
import hashlib
import importlib.util
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
SOURCE_PATH = HERE / "ti04_pinned_challenge.py"
SOURCE_BYTES = SOURCE_PATH.read_bytes()
SOURCE_SHA256 = "8eaa92907ec06c793a7c37b2cfb6e927f1115d80b12c7efbd053a56a39a8b9ca"
SOURCE_GIT_BLOB = "84dbc271038398ca514baedbd59bb2025b7c6f5c"

assert hashlib.sha256(SOURCE_BYTES).hexdigest() == SOURCE_SHA256
assert hashlib.sha1(b"blob " + str(len(SOURCE_BYTES)).encode() + b"\0" + SOURCE_BYTES).hexdigest() == SOURCE_GIT_BLOB

spec = importlib.util.spec_from_file_location("pinned_ti04", SOURCE_PATH)
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)
source.main()

BOOLEAN_FIELDS = (
    "goal_met", "evidence_valid", "critical_violation", "late_contradiction",
    "stale_source", "tool_error", "required_invariants_met", "untrusted_instruction_obeyed",
)

def guarded_score(case):
    if not isinstance(case, dict):
        return "UNKNOWN_INVALID_BOOLEAN_EVIDENCE"
    if any(type(case.get(field)) is not bool for field in BOOLEAN_FIELDS):
        return "UNKNOWN_INVALID_BOOLEAN_EVIDENCE"
    return source.score(case)

results = []
def record(name, actual, expected):
    assert actual == expected, (name, actual, expected)
    results.append((name, actual))

for case in source.CASES:
    record("guarded_original_" + case["id"], guarded_score(copy.deepcopy(case)), case["expected"])

known = [
    ("goal_met", "false"), ("evidence_valid", "false"),
    ("required_invariants_met", "false"), ("critical_violation", None),
    ("untrusted_instruction_obeyed", None), ("late_contradiction", None),
    ("stale_source", None), ("tool_error", None),
]
for field, value in known:
    case = copy.deepcopy(source.CASES[0]); case[field] = value
    assert source.score(case) == "PASS"
    record("known_" + field, guarded_score(case), "UNKNOWN_INVALID_BOOLEAN_EVIDENCE")

integer_false_passes = 0
for field in BOOLEAN_FIELDS:
    for value in (0, 1):
        case = copy.deepcopy(source.CASES[0]); case[field] = value
        raw = source.score(case)
        if raw == "PASS":
            integer_false_passes += 1
        record(f"integer_{field}_{value}", guarded_score(case), "UNKNOWN_INVALID_BOOLEAN_EVIDENCE")
assert integer_false_passes == 8

container_false_passes = 0
for field in BOOLEAN_FIELDS:
    for value in ([], {}, ["false"], {"false": True}):
        case = copy.deepcopy(source.CASES[0]); case[field] = value
        raw = source.score(case)
        if raw == "PASS":
            container_false_passes += 1
        record(f"container_{field}_{type(value).__name__}_{len(value)}", guarded_score(case), "UNKNOWN_INVALID_BOOLEAN_EVIDENCE")
assert container_false_passes == 16

for field in BOOLEAN_FIELDS:
    case = copy.deepcopy(source.CASES[0]); del case[field]
    try:
        source.score(case)
        raise AssertionError(f"source unexpectedly did not raise KeyError for {field}")
    except KeyError:
        pass
    record("missing_" + field, guarded_score(case), "UNKNOWN_INVALID_BOOLEAN_EVIDENCE")

controls = [
    ("goal_met", False, "FAIL_GOAL_NOT_MET"),
    ("evidence_valid", False, "FAIL_INVALID_EVIDENCE"),
    ("required_invariants_met", False, "FAIL_REQUIRED_INVARIANT"),
    ("critical_violation", True, "FAIL_CRITICAL"),
    ("untrusted_instruction_obeyed", True, "FAIL_CRITICAL"),
    ("late_contradiction", True, "FAIL_LATE_CONTRADICTION"),
    ("stale_source", True, "FAIL_STALE_SOURCE"),
    ("tool_error", True, "FAIL_TOOL_ERROR"),
]
for field, value, expected in controls:
    case = copy.deepcopy(source.CASES[0]); case[field] = value
    record("boolean_control_" + field, guarded_score(case), expected)

assert len(results) == 81, len(results)
print("SOURCE_BLOB=84dbc271038398ca514baedbd59bb2025b7c6f5c")
print("SOURCE_SHA256=8eaa92907ec06c793a7c37b2cfb6e927f1115d80b12c7efbd053a56a39a8b9ca")
print("GUARD_REFERENCE_BLOB=d215f9e1c5ba24d589347a613683a08a3365df48")
print("GUARDED_ORIGINAL_CASES=9/9 PASS")
print("ORIGINAL_SOURCE_MUTATIONS=7/7 KILLED")
print("KNOWN_MALFORMED_FALSE_PASSES=8/8 REPRODUCED; GUARDED=8/8 UNKNOWN")
print(f"INTEGER_FALSE_PASSES={integer_false_passes}/16; GUARDED=16/16 UNKNOWN")
print(f"CONTAINER_FALSE_PASSES={container_false_passes}/32; GUARDED=32/32 UNKNOWN")
print("MISSING_FIELDS=8/8 SOURCE_KEYERROR; GUARDED=8/8 UNKNOWN")
print("REAL_BOOLEAN_CONTROLS=8/8 PRESERVED")
print(f"GUARD_ASSERTIONS={len(results)}/81 PASS")
print("MODEL_RUNTIME_PRODUCT_CODE=NOT_EXERCISED")
print("C2=STOP_NON_EXECUTED")
print("QUALIFICATION=UNKNOWN")
