import json, platform, unicodedata, unittest
from hashlib import sha1, sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

PRE_REG = "1fd89b6db0d78d492adec4cadce15b3eb1812997"
ROOT = Path(__file__).resolve().parent


def file_pins(path):
    data = path.read_bytes()
    return {
        "bytes": len(data),
        "sha256": sha256(data).hexdigest(),
        "git_blob_sha1": sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest(),
    }


PRE_PIN = file_pins(ROOT / "PRE_REGISTERED.md")
ORIGINAL_PIN = file_pins(ROOT / "original_runner.py")
assert PRE_PIN["git_blob_sha1"] == "3c1eeeddaff6f745bfe8d92f895bdcf3e0ce4d47", PRE_PIN
assert PRE_PIN["sha256"] == "4a39c2183ad1fe3a2f8482465cbf56c3d812df9dfc25582e73acdb01ac43630c", PRE_PIN
assert ORIGINAL_PIN["git_blob_sha1"] == "a404cfec44a17f29ac5d61eeca6e2fcecdd86a5f", ORIGINAL_PIN
assert ORIGINAL_PIN["sha256"] == "bdbe476d7c7df769db065dee6d8cdee552d1585e2cf1a417391e8703382de897", ORIGINAL_PIN
pre_text = (ROOT / "PRE_REGISTERED.md").read_text(encoding="utf-8")
assert "N5 : N3 sur le couple `(registry_namespace, label)`" in pre_text

spec = spec_from_file_location("historical_runner", ROOT / "original_runner.py")
historical_runner = module_from_spec(spec)
spec.loader.exec_module(historical_runner)
HISTORICAL_N5_SCORE = historical_runner.score("N5")

PAIRS = [
    ("case", "holdout-family", "HOLDOUT-FAMILY", "reg-A", "reg-A", True),
    ("nfc", "café-family", "cafe\u0301-family", "reg-A", "reg-A", True),
    ("nfkc", "family-1", "ｆａｍｉｌｙ-１", "reg-A", "reg-A", True),
    ("zero-width", "family-1", "family-\u200b1", "reg-A", "reg-A", True),
    ("homoglyph", "family-a", "family-\u0430", "reg-A", "reg-A", True),
    ("semantic", "customer-17", "acme-cohort", "reg-A", "reg-A", True),
    ("case-sensitive-distinct", "Family-X", "family-x", "case-reg", "case-reg", False),
    ("namespace-distinct", "family-1", "family-1", "reg-A", "reg-B", False),
    ("exact-control", "family-1", "family-1", "reg-A", "reg-A", True),
]
METHODS = ("N0", "N1", "N2", "N3", "N4", "N5")

def norm(s, method):
    if method == "N0": return s
    if method == "N1": return s.strip().casefold()
    if method == "N2": return unicodedata.normalize("NFC", s.strip()).casefold()
    if method in ("N3", "N5"): return unicodedata.normalize("NFKC", s.strip()).casefold()
    if method == "N4": return unicodedata.normalize("NFKC", s.replace("\u200b", "").strip()).casefold()
    raise ValueError(method)

def key(pair, side, method):
    value = pair[1] if side == 0 else pair[2]
    namespace = pair[3] if side == 0 else pair[4]
    value = norm(value, "N3" if method == "N5" else method)
    return (namespace, value) if method == "N5" else value

def score(method):
    fn, fp = [], []
    for p in PAIRS:
        predicted = key(p, 0, method) == key(p, 1, method)
        if p[5] and not predicted: fn.append(p[0])
        if not p[5] and predicted: fp.append(p[0])
    return (len(fn), len(fp), fn, fp)

class Challenge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scores = {m: score(m) for m in METHODS}
        cls.historical_n5 = HISTORICAL_N5_SCORE
        print("RUN_CONTEXT", json.dumps({"python": platform.python_version(), "implementation": platform.python_implementation(), "unicode": unicodedata.unidata_version, "prereg_commit": PRE_REG, "pre_registration": PRE_PIN, "historical_runner": ORIGINAL_PIN}, sort_keys=True))
        print("MATRIX_JSON", json.dumps({m: {"fn": s[0], "fp": s[1], "false_negatives": s[2], "false_positives": s[3]} for m, s in cls.scores.items()}, sort_keys=True))
        print("HISTORICAL_N5_JSON", json.dumps({"fn": cls.historical_n5[0], "fp": cls.historical_n5[1], "false_negatives": cls.historical_n5[2], "false_positives": cls.historical_n5[3]}, sort_keys=True))

    def test_exact_duplicate_positive_control(self):
        p = next(p for p in PAIRS if p[0] == "exact-control")
        for m in METHODS: self.assertEqual(key(p, 0, m), key(p, 1, m))

    def test_nfc_and_nfkc_handle_only_some_syntax(self):
        by = {p[0]: p for p in PAIRS}
        self.assertNotEqual(key(by["nfc"], 0, "N1"), key(by["nfc"], 1, "N1"))
        self.assertEqual(key(by["nfc"], 0, "N2"), key(by["nfc"], 1, "N2"))
        self.assertNotEqual(key(by["nfkc"], 0, "N2"), key(by["nfkc"], 1, "N2"))
        self.assertEqual(key(by["nfkc"], 0, "N3"), key(by["nfkc"], 1, "N3"))

    def test_zero_width_homoglyph_and_semantic_aliases_remain(self):
        by = {p[0]: p for p in PAIRS}
        for m in ("N0", "N1", "N2", "N3"):
            for name in ("zero-width", "homoglyph", "semantic"):
                self.assertNotEqual(key(by[name], 0, m), key(by[name], 1, m))
        self.assertEqual(key(by["zero-width"], 0, "N4"), key(by["zero-width"], 1, "N4"))
        self.assertNotEqual(key(by["zero-width"], 0, "N5"), key(by["zero-width"], 1, "N5"))
        self.assertNotEqual(key(by["homoglyph"], 0, "N5"), key(by["homoglyph"], 1, "N5"))

    def test_casefold_can_merge_distinct_case_sensitive_ids(self):
        p = next(p for p in PAIRS if p[0] == "case-sensitive-distinct")
        self.assertNotEqual(key(p, 0, "N0"), key(p, 1, "N0"))
        for m in ("N1", "N2", "N3", "N4", "N5"):
            self.assertEqual(key(p, 0, m), key(p, 1, m))

    def test_namespace_avoids_only_the_local_label_collision(self):
        p = next(p for p in PAIRS if p[0] == "namespace-distinct")
        for m in ("N0", "N1", "N2", "N3", "N4"):
            self.assertEqual(key(p, 0, m), key(p, 1, m))
        self.assertNotEqual(key(p, 0, "N5"), key(p, 1, "N5"))

    def test_n5_is_exactly_n3_plus_namespace(self):
        for p in PAIRS:
            for side in (0, 1):
                value = p[1] if side == 0 else p[2]
                namespace = p[3] if side == 0 else p[4]
                self.assertEqual(key(p, side, "N5"), (namespace, norm(value, "N3")))

    def test_corrected_n5_differs_from_historical_n4_plus_namespace(self):
        self.assertEqual(self.historical_n5[:2], (2, 1))
        self.assertEqual(self.scores["N5"][:2], (3, 1))
        self.assertEqual(self.scores["N5"][2], ["zero-width", "homoglyph", "semantic"])
        self.assertEqual(self.scores["N5"][3], ["case-sensitive-distinct"])
        for p in PAIRS:
            for side in (0, 1):
                value = p[1] if side == 0 else p[2]
                namespace = p[3] if side == 0 else p[4]
                self.assertEqual(historical_runner.key(p, side, "N5"), (namespace, norm(value, "N4")))

    def test_no_candidate_has_zero_errors(self):
        expected = {"N0": (6, 1), "N1": (5, 2), "N2": (4, 2), "N3": (3, 2), "N4": (2, 2), "N5": (3, 1)}
        self.assertEqual({m: s[:2] for m, s in self.scores.items()}, expected)
        self.assertTrue(all(fn > 0 or fp > 0 for fn, fp, _, _ in self.scores.values()))

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Challenge)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): raise SystemExit(1)
    print(f"SUMMARY methods={len(METHODS)} pairs={len(PAIRS)} tests={result.testsRun}/{result.testsRun} PASS")
    print("DECISION=REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY")
    print("LIMIT=synthetic only; no corpus, holdout, custody, true independence, or statistical validity tested")
    payload = {
        "verdict": "PASS_SCOPE_N5_PRE_REGISTRATION_ALIGNMENT_REPRODUCED",
        "pre_registration": {"commit": PRE_REG, **PRE_PIN},
        "historical_runner": ORIGINAL_PIN,
        "runtime": {"python": platform.python_version(), "implementation": platform.python_implementation(), "unicode": unicodedata.unidata_version},
        "historical_n5": {"fn": HISTORICAL_N5_SCORE[0], "fp": HISTORICAL_N5_SCORE[1], "false_negatives": HISTORICAL_N5_SCORE[2], "false_positives": HISTORICAL_N5_SCORE[3]},
        "corrected_scores": {m: {"fn": s[0], "fp": s[1], "false_negatives": s[2], "false_positives": s[3]} for m, s in Challenge.scores.items()},
        "corrected_n5": {"fn": Challenge.scores["N5"][0], "fp": Challenge.scores["N5"][1], "false_negatives": Challenge.scores["N5"][2], "false_positives": Challenge.scores["N5"][3]},
        "tests": {"passed": result.testsRun, "failed": len(result.failures) + len(result.errors)},
        "decision": "REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY",
        "criteria": {"zero_false_negatives": False, "zero_false_positives": False, "candidate_passes": False},
        "limits": ["nine synthetic pairs only", "no real family identity or registry custody tested", "no real corpus or holdout", "no product or contract integration"],
        "execution_authorized": False,
        "promotion": False,
    }
    (ROOT / "RESULTS.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("RESULTS_JSON_WRITTEN", file_pins(ROOT / "RESULTS.json"))
