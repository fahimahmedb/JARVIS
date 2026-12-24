"""Traceability acceptance. Validates adaptation completeness without treating specifications as runtime proofs."""
import json,unittest
from pathlib import Path
ROOT=Path(__file__).parent
class SupplementMatrixTests(unittest.TestCase):
 def test_ba_supplement_and_astra_counts(self):
  d=json.loads((ROOT/"SFD-target-complement.json").read_text())
  rows=d["rows"];self.assertEqual(len(rows),106);self.assertEqual(len(set(r["canonical_id"] for r in rows)),106)
  self.assertEqual(sum(r["canonical_id"].startswith("M02:") for r in rows),17)
  self.assertEqual(sum(r["canonical_id"].startswith("M04:") for r in rows),42)
  self.assertEqual(sum(r["canonical_id"].startswith("ASTRA:") for r in rows),47)
  self.assertTrue(all(r["original_status_preserved"] for r in rows))
  for r in rows:
   self.assertNotEqual(r["runtime_qualification"],"GO")
   if r["original"]["source_ref"] is not None:
    self.assertRegex(r["original"]["source_ref"]["blob"],"^[0-9a-f]{40}$")
   else:
    anchors=r["original"]["source_resolution_anchors"]
    self.assertTrue(anchors)
    for a in anchors:self.assertRegex(a.get("blob") or a["canonical_ref"]["blob"],"^[0-9a-f]{40}$")
    self.assertIn("no fabricated",r["original"]["source_resolution_disposition"])
   for k in ("accountable_role","user_process","data_contract","rights_and_rules","positive_acceptance","negative_acceptance","dependencies"):
    self.assertTrue(r["target"][k],(r["canonical_id"],k))
  astra=[r for r in rows if r["canonical_id"].startswith("ASTRA:")]
  self.assertEqual(sum(r["component_status"]=="NO_ACTIVATION" for r in astra),14)
  self.assertEqual(sum(r["target"]["M02_M04_scope"]=="RESPONSIBLE_FUNCTIONAL_DELTA" for r in astra),20)
  for r in astra:
   if any(x in r["original"]["prior_disposition"] for x in ("PARK","REJECTED","BLOCK")):
    self.assertEqual(r["component_status"],"NO_ACTIVATION")
 def test_new_voice_not_mutating_previous_requirements(self):
  s=(ROOT/"SFD-vocal-complement.md").read_text()
  for i in range(1,11):self.assertIn(f"| VOC{i:02} |",s)
  self.assertIn("identifiants VOC nouveaux n'altèrent aucune SFD antérieure",s)
if __name__=="__main__":unittest.main(verbosity=2)
