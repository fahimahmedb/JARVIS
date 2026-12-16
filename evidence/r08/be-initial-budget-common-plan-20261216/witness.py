"""R08 source-slice witness: pre-registered B/E common first-body plan.

No network, model, HTTPX send, runtime, native authority, persistence or dispatch.
Exact helper fragments are pinned in SOURCE_PINS.json.
"""
from hashlib import sha256
from math import isfinite
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parent
PLAN_RAW = (ROOT / "PLAN_BODY.json").read_bytes()
PLAN_RAW_SHA256 = "77be326efca5a37b20a16d34023fa81774e66af961dbb515b4e0a812ca0754d4"
PLAN_CANONICAL_SHA256 = "dabbab3e43d10de5d016fc99ef9dadb9fb61b4cbeef40f7fe8b8b01258c1fc82"
OUTPUT_BUDGET = 128
ALLOWED_ALIASES = ("n_predict",)
MAX_REQUEST = 1024**2

# Exact M02 m02_native_response.py source fragment, lines 8 and 11–28.
def _pairs(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


def _finite(value):
    v = float(value)
    if not isfinite(v):
        raise ValueError("nonfinite number")
    return v


def _constant(_):
    raise ValueError("nonfinite constant")


# Exact M02 m02_feedback_exchange.py source fragment: lines 24–29.
def _hash(raw):
    return sha256(raw).hexdigest()


def _pin(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None


# Exact M02 m02_feedback_exchange.py source fragment: lines 223–259.
def check_initial_budget(raw, *, expected_body_sha256, output_budget, allowed_aliases):
    """Check the planned first B/E budget before the existing caller sends.

    The budget, allowed aliases and raw pin must come independently from the
    admitted plan. This does not replace the first-body/profile, context-count,
    attempt, authority or STOP checks. In particular, accepting an alias here
    does not add it to the stricter Astra/canary profile. No I/O or permission.
    """
    def fail(status):
        return {"status": status, "execution_authorized": False}

    known = ("max_completion_tokens", "n_predict")
    if (type(raw) is not bytes or not 1 <= len(raw) <= MAX_REQUEST
            or not _pin(expected_body_sha256)
            or type(output_budget) is not int or output_budget <= 0
            or type(allowed_aliases) is not tuple
            or any(type(a) is not str or a not in known for a in allowed_aliases)
            or len(set(allowed_aliases)) != len(allowed_aliases)):
        return fail("UNBOUND_INITIAL_BUDGET")
    if _hash(raw) != expected_body_sha256:
        return fail("INITIAL_REQUEST_PIN_DRIFT")
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_float=_finite, parse_constant=_constant)
        if type(body) is not dict:
            return fail("INVALID_INITIAL_REQUEST")
        if ("n_cmpl" in body
                or any(a in body and a not in allowed_aliases for a in known)):
            return fail("INITIAL_ALIAS_UNADMITTED")
        if (type(body.get("max_tokens")) is not int or body["max_tokens"] != output_budget
                or any(a in body and (type(body[a]) is not int or body[a] != output_budget)
                       for a in known)):
            return fail("INITIAL_BUDGET_DRIFT")
        return {"status": "INITIAL_BUDGET_MATCH", "execution_authorized": False,
                "body_sha256": expected_body_sha256}
    except (ValueError, TypeError, RecursionError, OverflowError):
        return fail("INVALID_INITIAL_REQUEST")


def canonical_hash(raw):
    obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                     parse_float=_finite, parse_constant=_constant)
    canonical = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                           separators=(",", ":"), allow_nan=False).encode("utf-8")
    return sha256(canonical).hexdigest()


def pair_plan_accept(raw):
    """Independent pair-level oracle fixed by the pre-registered plan."""
    try:
        return (type(raw) is bytes and raw == PLAN_RAW
                and _hash(raw) == PLAN_RAW_SHA256
                and canonical_hash(raw) == PLAN_CANONICAL_SHA256)
    except (ValueError, TypeError, RecursionError, OverflowError, UnicodeDecodeError):
        return False


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def plan_object():
    return json.loads(PLAN_RAW.decode("utf-8"), object_pairs_hook=_pairs)


def result_for(raw, *, pin=PLAN_RAW_SHA256, budget=OUTPUT_BUDGET,
               aliases=ALLOWED_ALIASES):
    result = check_initial_budget(raw, expected_body_sha256=pin,
                                  output_budget=budget, allowed_aliases=aliases)
    assert result.get("execution_authorized") is False
    return result


class InitialBudgetCompositionTests(unittest.TestCase):
    def setUp(self):
        self.assertEqual(_hash(PLAN_RAW), PLAN_RAW_SHA256)
        self.assertEqual(canonical_hash(PLAN_RAW), PLAN_CANONICAL_SHA256)

    def test_nominal_common_plan_b_and_e(self):
        for arm in ("B", "E"):
            with self.subTest(arm=arm):
                observed = bytes(PLAN_RAW)
                self.assertTrue(pair_plan_accept(observed))
                self.assertEqual(result_for(observed)["status"], "INITIAL_BUDGET_MATCH")
        self.assertEqual(PLAN_RAW, PLAN_RAW)

    def test_key_order_only_wire_drift_is_not_same_profile(self):
        obj = plan_object()
        reserialized = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8")
        self.assertNotEqual(reserialized, PLAN_RAW)
        self.assertEqual(canonical_hash(reserialized), PLAN_CANONICAL_SHA256)
        self.assertFalse(pair_plan_accept(reserialized))
        self.assertEqual(result_for(reserialized)["status"], "INITIAL_REQUEST_PIN_DRIFT")

    def test_semantic_drift_rejected_by_independent_common_plan(self):
        obj = plan_object()
        obj["temperature"] = 0.2
        changed = dump(obj)
        self.assertFalse(pair_plan_accept(changed))
        self.assertEqual(result_for(changed)["status"], "INITIAL_REQUEST_PIN_DRIFT")

    def test_autopin_counterexample_requires_independent_pair_pin(self):
        obj = plan_object()
        obj["temperature"] = 0.2
        changed = dump(obj)
        caller_derived_pin = _hash(changed)  # Deliberately invalid caller behavior.
        self.assertEqual(result_for(changed, pin=caller_derived_pin)["status"],
                         "INITIAL_BUDGET_MATCH")
        self.assertFalse(pair_plan_accept(changed))

    def test_unadmitted_completion_tokens_alias(self):
        obj = plan_object()
        obj["max_completion_tokens"] = OUTPUT_BUDGET
        raw = dump(obj)
        self.assertEqual(result_for(raw, pin=_hash(raw))["status"],
                         "INITIAL_ALIAS_UNADMITTED")

    def test_forbidden_n_cmpl_alias(self):
        obj = plan_object()
        obj["n_cmpl"] = OUTPUT_BUDGET
        raw = dump(obj)
        self.assertEqual(result_for(raw, pin=_hash(raw))["status"],
                         "INITIAL_ALIAS_UNADMITTED")

    def test_wrong_and_boolean_alias_budgets(self):
        wrong = plan_object()
        wrong["n_predict"] = 4096
        wrong_raw = dump(wrong)
        self.assertEqual(result_for(wrong_raw, pin=_hash(wrong_raw))["status"],
                         "INITIAL_BUDGET_DRIFT")
        boolean_alias = plan_object()
        boolean_alias["n_predict"] = True
        boolean_raw = dump(boolean_alias)
        self.assertEqual(result_for(boolean_raw, pin=_hash(boolean_raw))["status"],
                         "INITIAL_BUDGET_DRIFT")

    def test_boolean_required_max_tokens_is_not_integer(self):
        obj = plan_object()
        obj["max_tokens"] = True
        raw = dump(obj)
        self.assertEqual(result_for(raw, pin=_hash(raw))["status"],
                         "INITIAL_BUDGET_DRIFT")

    def test_duplicate_json_key_is_rejected(self):
        raw = (b'{"model":"jarvis-qwen35-4b","stream":false,"tools":[],'
               b'"tool_choice":"none","max_tokens":128,"max_tokens":128,'
               b'"n_predict":128,"messages":[{"role":"user","content":"fixture: X Y Z"}]}')
        self.assertEqual(result_for(raw, pin=_hash(raw))["status"],
                         "INVALID_INITIAL_REQUEST")

    def test_malformed_alias_declarations_and_boolean_budget_fail_closed(self):
        self.assertEqual(result_for(PLAN_RAW, aliases=["n_predict"])["status"],
                         "UNBOUND_INITIAL_BUDGET")
        self.assertEqual(result_for(PLAN_RAW, aliases=("n_predict", "n_predict"))["status"],
                         "UNBOUND_INITIAL_BUDGET")
        self.assertEqual(result_for(PLAN_RAW, budget=True)["status"],
                         "UNBOUND_INITIAL_BUDGET")

    def test_missing_required_max_tokens_is_budget_drift(self):
        obj = plan_object()
        del obj["max_tokens"]
        raw = dump(obj)
        self.assertEqual(result_for(raw, pin=_hash(raw))["status"],
                         "INITIAL_BUDGET_DRIFT")


if __name__ == "__main__":
    print("ENVIRONMENT CPython", __import__("sys").version.split()[0])
    print("PLAN_RAW_SHA256", _hash(PLAN_RAW))
    print("PLAN_CANONICAL_SHA256", canonical_hash(PLAN_RAW))
    unittest.main(verbosity=2)
