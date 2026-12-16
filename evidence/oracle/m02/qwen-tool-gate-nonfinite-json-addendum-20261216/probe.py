import json
import math
import hashlib
import unittest
import sys

SOURCE_BLOB = "91402a43d730c80a4c4a4aa6f157898a72b75329"

class Block(ValueError):
    pass

def require(ok, reason):
    if not ok:
        raise Block(reason)

def strict_json_before(s):
    # Exact strict_json logic from tools/qwen_tool_gate.py @ SOURCE_BLOB,
    # without the parse_float correction proposed in the existing receipt.
    def pairs(xs):
        d = {}
        for k, v in xs:
            if k in d:
                raise Block("DUPLICATE_JSON_KEY")
            d[k] = v
        return d
    def constant(_):
        raise Block("NONFINITE_JSON")
    return json.loads(s, object_pairs_hook=pairs, parse_constant=constant)

def strict_json_after(s):
    # Minimal proposed correction: reject float overflow before it reaches callers.
    def pairs(xs):
        d = {}
        for k, v in xs:
            if k in d:
                raise Block("DUPLICATE_JSON_KEY")
            d[k] = v
        return d
    def constant(_):
        raise Block("NONFINITE_JSON")
    def finite_float(token):
        value = float(token)
        if not math.isfinite(value):
            raise Block("NONFINITE_JSON")
        return value
    return json.loads(s, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite_float)

class OverflowProbe(unittest.TestCase):
    def test_baseline_accepts_overflow_as_inf(self):
        obj = strict_json_before('{"usage":{"ratio":1e9999}}')
        self.assertTrue(math.isinf(obj["usage"]["ratio"]))

    def test_positive_and_negative_exponent_overflow_rejected(self):
        for raw in ('{"x":1e9999}', '{"x":-1e9999}', '{"x":1e309}', '{"x":-1e309}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(Block, "NONFINITE_JSON"):
                strict_json_after(raw)

    def test_nested_exponent_overflow_rejected(self):
        for raw in ('{"x":[0,1e9999]}', '{"x":{"y":-1e9999}}', '{"x":1E+9999}', '{"x":-0.1e9999}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(Block, "NONFINITE_JSON"):
                strict_json_after(raw)

    def test_finite_boundary_values_preserved(self):
        obj = strict_json_after('{"a":1.25,"b":1e308,"c":-1e308,"d":-0.0,"e":1e-308}')
        self.assertEqual(obj["a"], 1.25)
        for key in ("a", "b", "c", "d", "e"):
            self.assertTrue(math.isfinite(obj[key]))

    def test_explicit_nonfinite_constants_still_rejected(self):
        for raw in ('{"x":NaN}', '{"x":Infinity}', '{"x":-Infinity}'):
            with self.subTest(raw=raw), self.assertRaisesRegex(Block, "NONFINITE_JSON"):
                strict_json_after(raw)

    def test_duplicate_keys_still_rejected(self):
        with self.assertRaisesRegex(Block, "DUPLICATE_JSON_KEY"):
            strict_json_after('{"x":1,"x":2}')

    def test_underflow_is_finite_but_loses_magnitude(self):
        obj = strict_json_after('{"x":1e-9999}')
        self.assertEqual(obj["x"], 0.0)
        self.assertTrue(math.isfinite(obj["x"]))

    def test_default_json_dumps_emits_nonstandard_infinity(self):
        line = json.dumps({"ratio": float("inf")}, sort_keys=True)
        self.assertEqual(line, '{"ratio": Infinity}')
        with self.assertRaisesRegex(Block, "NONFINITE_JSON"):
            strict_json_after(line)

    def test_strict_json_emission_guard_rejects_nonfinite(self):
        with self.assertRaises(ValueError):
            json.dumps({"ratio": float("inf")}, sort_keys=True, allow_nan=False)
        self.assertEqual(json.dumps({"ratio": 1.25}, allow_nan=False), '{"ratio": 1.25}')

if __name__ == "__main__":
    print(f"python={sys.version.split()[0]} source_blob={SOURCE_BLOB}")
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(OverflowProbe)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
