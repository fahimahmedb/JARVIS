import hashlib
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import v30_owner_skill_canonical_evidence_digest as mod


def sha(literal):
    return hashlib.sha256(literal.encode("utf-8")).hexdigest()


class Tests(unittest.TestCase):
    def test_dict_permutation_and_utf8_known_digest(self):
        literal = '{"a":[1,true,"1",null],"b":"café"}'
        expected = sha(literal)
        v1 = {"b": "café", "a": [1, True, "1", None]}
        v2 = {"a": [1, True, "1", None], "b": "café"}
        self.assertEqual(mod.canonical_skill_digest(v1), expected)
        self.assertEqual(mod.canonical_skill_digest(v2), expected)

    def test_types_and_order_distinction(self):
        cases = [
            ("1", '"1"'),
            (1, "1"),
            (True, "true"),
            (False, "false"),
            ([1, 2], "[1,2]"),
            ([2, 1], "[2,1]"),
            (None, "null"),
        ]
        digests = []
        for value, literal in cases:
            d = mod.canonical_skill_digest(value)
            self.assertEqual(d, sha(literal))
            digests.append(d)
        self.assertEqual(len(set(digests)), len(cases))

    def test_nested_shared_noncyclic_and_boundaries(self):
        shared = [1, "é"]
        value = {"b": shared, "a": shared}
        literal = '{"a":[1,"é"],"b":[1,"é"]}'
        self.assertEqual(mod.canonical_skill_digest(value), sha(literal))
        self.assertEqual(mod.canonical_skill_digest({}), sha("{}"))
        self.assertEqual(mod.canonical_skill_digest([]), sha("[]"))
        self.assertEqual(mod.canonical_skill_digest(1.5), sha("1.5"))
        self.assertEqual(mod.canonical_skill_digest("é"), sha('"é"'))

    def test_reject_non_string_keys(self):
        for key in (1, True, None, 1.5, ("a",)):
            with self.assertRaises(mod.CanonicalJSONError):
                mod.canonical_skill_digest({key: "x"})
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest({"ok": {2: "x"}})

    def test_reject_nonfinite_floats(self):
        for bad in (float("nan"), float("inf"), float("-inf"), [1, {"x": float("nan")}]):
            with self.assertRaises(mod.CanonicalJSONError):
                mod.canonical_skill_digest(bad)

    def test_reject_non_json_objects(self):
        for bad in (object(), {1}, (1, 2), b"bytes", complex(1, 2)):
            with self.assertRaises(mod.CanonicalJSONError):
                mod.canonical_skill_digest(bad)
        class S(str):
            pass
        class I(int):
            pass
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest({S("k"): 1})
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest({"k": I(1)})
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest(S("x"))

    def test_reject_cycles(self):
        lst = []
        lst.append(lst)
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest(lst)
        d = {}
        d["self"] = d
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest(d)
        a = []
        b = {"a": a}
        a.append(b)
        with self.assertRaises(mod.CanonicalJSONError):
            mod.canonical_skill_digest(a)


if __name__ == "__main__":
    unittest.main()
