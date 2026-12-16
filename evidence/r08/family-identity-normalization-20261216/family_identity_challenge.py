"""Synthetic DEV falsification of text normalization as family identity."""
from __future__ import annotations
from dataclasses import dataclass
import json, platform, sys, unicodedata, unittest
PREREG_COMMIT = "1fd89b6db0d78d492adec4cadce15b3eb1812997"
ASTRA_EVIDENCE_BLOB = "137383196ff4c4dc61f27bf937859edf06decdf5"
R08_COMBINED_RECEIPT_BLOB = "11ad50f321d828ed145747cf87531bb5846b1445"
R08_COMBINED_RUNNER_BLOB = "ee260230590870b1ba6f9e0706615378f02e3c8e"
M02_TI_STRATEGY_BLOB = "c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0"
@dataclass(frozen=True)
class Pair:
    name: str
    left: str
    right: str
    left_namespace: str
    right_namespace: str
    same_family: bool
PAIRS = (
    Pair("ascii_case_alias","holdout-family","HOLDOUT-FAMILY","registry-A","registry-A",True),
    Pair("unicode_canonical_equivalence","café-family","cafe\u0301-family","registry-A","registry-A",True),
    Pair("unicode_compatibility_width","family-1","ｆａｍｉｌｙ-１","registry-A","registry-A",True),
    Pair("zero_width_alias","family-1","family-\u200b1","registry-A","registry-A",True),
    Pair("cross_script_homoglyph","family-a","family-\u0430","registry-A","registry-A",True),
    Pair("semantic_alias","customer-17","acme-cohort","registry-A","registry-A",True),
    Pair("case_sensitive_distinct_ids","Family-X","family-x","case-sensitive-registry","case-sensitive-registry",False),
    Pair("same_label_different_namespace","family-1","family-1","registry-A","registry-B",False),
    Pair("exact_same_family_control","family-1","family-1","registry-A","registry-A",True),
)
def n0(s): return s
def n1(s): return s.strip().casefold()
def n2(s): return unicodedata.normalize("NFC",s.strip()).casefold()
def n3(s): return unicodedata.normalize("NFKC",s.strip()).casefold()
def n4(s): return unicodedata.normalize("NFKC",s.replace("\u200b","").strip()).casefold()
METHODS = {
 "N0_exact":lambda p,side:n0(getattr(p,side)),
 "N1_strip_casefold":lambda p,side:n1(getattr(p,side)),
 "N2_NFC_casefold":lambda p,side:n2(getattr(p,side)),
 "N3_NFKC_casefold":lambda p,side:n3(getattr(p,side)),
 "N4_NFKC_casefold_drop_U200B":lambda p,side:n4(getattr(p,side)),
 "N5_namespace_plus_N4":lambda p,side:(getattr(p,side+"_namespace"),n4(getattr(p,side))),
}
def classify(method,pair): return method(pair,"left")==method(pair,"right")
def score(method):
 fn=[]; fp=[]
 for p in PAIRS:
  predicted=classify(method,p)
  if p.same_family and not predicted: fn.append(p.name)
  if not p.same_family and predicted: fp.append(p.name)
 return {"false_negatives":fn,"false_positives":fp,"fn_count":len(fn),"fp_count":len(fp),"zero_error":not fn and not fp}
class FamilyIdentityChallenge(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.scores={name:score(method) for name,method in METHODS.items()}
  print("RUN_CONTEXT",json.dumps({"implementation":platform.python_implementation(),"python":platform.python_version(),"unicode_database":unicodedata.unidata_version,"platform":platform.platform(),"prereg_commit":PREREG_COMMIT,"source_pins":{"astra2_evidence_blob":ASTRA_EVIDENCE_BLOB,"r08_combined_receipt_blob":R08_COMBINED_RECEIPT_BLOB,"r08_combined_runner_blob":R08_COMBINED_RUNNER_BLOB,"m02_ti_strategy_blob":M02_TI_STRATEGY_BLOB}},sort_keys=True))
  print("MATRIX_JSON",json.dumps({n:{"false_negatives":s["false_negatives"],"false_positives":s["false_positives"],"fn_count":s["fn_count"],"fp_count":s["fp_count"]} for n,s in cls.scores.items()},ensure_ascii=True,sort_keys=True))
 def test_exact_duplicate_positive_control(self):
  p=next(p for p in PAIRS if p.name=="exact_same_family_control")
  for name,method in METHODS.items():
   with self.subTest(method=name): self.assertTrue(classify(method,p))
 def test_nfc_and_nfkc_cover_only_bounded_syntactic_aliases(self):
  d={p.name:p for p in PAIRS}
  self.assertFalse(classify(METHODS["N1_strip_casefold"],d["unicode_canonical_equivalence"]))
  self.assertTrue(classify(METHODS["N2_NFC_casefold"],d["unicode_canonical_equivalence"]))
  self.assertFalse(classify(METHODS["N2_NFC_casefold"],d["unicode_compatibility_width"]))
  self.assertTrue(classify(METHODS["N3_NFKC_casefold"],d["unicode_compatibility_width"]))
 def test_zero_width_homoglyph_and_semantic_aliases_survive_normalization(self):
  d={p.name:p for p in PAIRS}
  for mn in ("N0_exact","N1_strip_casefold","N2_NFC_casefold","N3_NFKC_casefold"):
   for pn in ("zero_width_alias","cross_script_homoglyph","semantic_alias"):
    with self.subTest(method=mn,pair=pn): self.assertFalse(classify(METHODS[mn],d[pn]))
  self.assertTrue(classify(METHODS["N4_NFKC_casefold_drop_U200B"],d["zero_width_alias"]))
  self.assertFalse(classify(METHODS["N4_NFKC_casefold_drop_U200B"],d["cross_script_homoglyph"]))
  self.assertFalse(classify(METHODS["N4_NFKC_casefold_drop_U200B"],d["semantic_alias"]))
 def test_casefold_can_merge_distinct_case_sensitive_opaque_ids(self):
  p=next(p for p in PAIRS if p.name=="case_sensitive_distinct_ids")
  self.assertFalse(classify(METHODS["N0_exact"],p))
  for mn in ("N1_strip_casefold","N2_NFC_casefold","N3_NFKC_casefold","N4_NFKC_casefold_drop_U200B","N5_namespace_plus_N4"):
   with self.subTest(method=mn): self.assertTrue(classify(METHODS[mn],p))
 def test_namespace_avoids_local_label_collision_only(self):
  p=next(p for p in PAIRS if p.name=="same_label_different_namespace")
  for mn in ("N0_exact","N1_strip_casefold","N2_NFC_casefold","N3_NFKC_casefold","N4_NFKC_casefold_drop_U200B"):
   with self.subTest(method=mn): self.assertTrue(classify(METHODS[mn],p))
  self.assertFalse(classify(METHODS["N5_namespace_plus_N4"],p))
 def test_no_bounded_text_method_meets_zero_error_criterion(self):
  self.assertTrue(all(not s["zero_error"] for s in self.scores.values()))
  self.assertEqual({n:(s["fn_count"],s["fp_count"]) for n,s in self.scores.items()},{"N0_exact":(6,1),"N1_strip_casefold":(5,2),"N2_NFC_casefold":(4,2),"N3_NFKC_casefold":(3,2),"N4_NFKC_casefold_drop_U200B":(2,2),"N5_namespace_plus_N4":(2,1)})
def main():
 suite=unittest.defaultTestLoader.loadTestsFromTestCase(FamilyIdentityChallenge)
 result=unittest.TextTestRunner(verbosity=2).run(suite)
 if not result.wasSuccessful(): raise SystemExit(1)
 print(f"SUMMARY methods={len(METHODS)} pairs={len(PAIRS)} tests={result.testsRun}/{result.testsRun} PASS")
 print("DECISION=REJECT_TEXT_NORMALIZATION_AS_FAMILY_IDENTITY")
 print("LIMIT=synthetic matrix only; no corpus, holdout, custody, true independence, or statistical validity tested")
 print("NEXT=consumer contract requires curator-issued opaque family identity plus independently pinned manifest; missing custody => UNKNOWN/BLOCK")
if __name__=="__main__": main()
