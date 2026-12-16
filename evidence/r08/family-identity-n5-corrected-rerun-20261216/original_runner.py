import json, platform, unicodedata, unittest

PRE_REG = "1fd89b6db0d78d492adec4cadce15b3eb1812997"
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
    value = norm(value, "N4" if method == "N5" else method)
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
        print("RUN_CONTEXT", json.dumps({"python": platform.python_version(), "implementation": platform.python_implementation(), "unicode": unicodedata.unidata_version, "prereg_commit": PRE_REG}, sort_keys=True))
        print("MATRIX_JSON", json.dumps({m: {"fn": s[0], "fp": s[1], "false_negatives": s[2], "false_positives": s[3]} for m, s in cls.scores.items()}, sort_keys=True))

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

    def test_no_candidate_has_zero_errors(self):
        expected = {"N0": (6, 1), "N1": (5, 2), "N2": (4, 2), "N3": (3, 2), "N4": (2, 2), "N5": (2, 1)}
        self.assertEqual({m: s[:2] for m, s in self.scores.items()}, expected)
        self.assertTrue(all(fn > 0 or fp > 0 for fn, fp, _, _ in self.scores.values()))

if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(Challenge)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful(): raise SystemExit(1)
    print(f"SUMMARY methods={len(METHODS)} pairs={len(PAIRS)} tests={result.testsRun}/{result.testsRun} PASS")
    print("DECISION=REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY")
    print("LIMIT=synthetic only; no corpus, holdout, custody, true independence, or statistical validity tested")
