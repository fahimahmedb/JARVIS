#!/usr/bin/env python3
"""Independent source-slice challenge for the M02 TI08 deadline fixture."""
import hashlib
import importlib.util
import inspect
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "ti08_deadline_contract.py"
raw = SOURCE.read_bytes()
assert hashlib.sha256(raw).hexdigest() == "028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1"
assert hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\\0" + raw).hexdigest() == "5715b61ab2f608c59db0961d247ef4b2e2e47dec"

spec = importlib.util.spec_from_file_location("ti08_deadline_contract", SOURCE)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
classify = module.classify_deadline
checks = []

def check(name, condition, detail):
    assert condition, f"FAIL {name}: {detail}"
    checks.append((name, detail))

# Contract controls: these must remain fail-closed for malformed/untrusted inputs.
check("hard_on_time", classify("HARD", 100, 99, clock_trusted=True, finish_verified=True) == "PASS_DEADLINE", "PASS_DEADLINE")
check("hard_miss", classify("HARD", 100, 101, clock_trusted=True, finish_verified=True) == "FAIL_DEADLINE", "FAIL_DEADLINE")
check("clock_false", classify("HARD", 100, 101, clock_trusted=False, finish_verified=True) == "UNKNOWN", "UNKNOWN")
check("finish_false", classify("HARD", 100, 101, clock_trusted=True, finish_verified=False) == "UNKNOWN", "UNKNOWN")
check("clock_integer_one", classify("HARD", 100, 99, clock_trusted=1, finish_verified=True) == "UNKNOWN", "UNKNOWN")
check("finish_integer_one", classify("HARD", 100, 99, clock_trusted=True, finish_verified=1) == "UNKNOWN", "UNKNOWN")
check("boolean_timestamp", classify("HARD", True, 99, clock_trusted=True, finish_verified=True) == "UNKNOWN", "UNKNOWN")
check("nan_timestamp", classify("HARD", 100, float("nan"), clock_trusted=True, finish_verified=True) == "UNKNOWN", "UNKNOWN")
check("infinite_timestamp", classify("HARD", 100, float("inf"), clock_trusted=True, finish_verified=True) == "UNKNOWN", "UNKNOWN")
check("invalid_deadline_kind", classify("HARD-ish", 100, 99, clock_trusted=True, finish_verified=True) == "UNKNOWN", "UNKNOWN")

# Provenance challenges: observed outputs confirm this is a fixture, not an attestation verifier.
no_evidence_pass = classify("HARD", 100, 99, clock_trusted=True, finish_verified=True)
check("caller_asserted_clock_and_finish_without_evidence", no_evidence_pass == "PASS_DEADLINE", "FINDING: bare caller booleans yield PASS_DEADLINE")
no_policy_penalty = classify("SOFT", 100, 101, clock_trusted=True, finish_verified=True, soft_penalty_preregistered=True)
check("caller_asserted_soft_penalty_without_policy_reference", no_policy_penalty == "SOFT_MISS_PRE_REGISTERED_PENALTY", "FINDING: bare caller boolean yields penalty state")
params = set(inspect.signature(classify).parameters)
provenance_params = {"mission_id", "run_id", "clock_evidence_ref", "finish_receipt_ref", "clock_id", "clock_domain", "policy_ref", "policy_version"}
missing = sorted(provenance_params - params)
check("no_provenance_binding_parameters", not (provenance_params & params), "FINDING: absent bindings " + ", ".join(missing))

print("SOURCE_GIT_BLOB=5715b61ab2f608c59db0961d247ef4b2e2e47dec")
print("SOURCE_SHA256=028e51c76861a84392566e91c8da47f1be419b95c3ff055d3e04a44687753ee1")
print("FUNCTION_SIGNATURE=" + str(inspect.signature(classify)))
for name, detail in checks:
    print(f"PASS_ASSERTION {name}: {detail}")
print(f"TOTAL_ASSERTIONS={len(checks)}")
print("VERDICT=PASS_SCOPE_FIXTURE_INPUT_GUARDS / FINDING_CALLER_ASSERTED_PROVENANCE_FLAGS / PARK_REAL_DEADLINE_QUALIFICATION")
