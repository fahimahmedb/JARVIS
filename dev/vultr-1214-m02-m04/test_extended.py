"""Offline expanded acceptance tests; no provider credentials, network or generated-code execution."""
import copy,json,unittest,hashlib
from pathlib import Path
from quality_dev_runner import *
from quality_business import nav_exact,reconcile_exact,apply_ba_rule
from quality_optimization import sha_obj
from quality_contracts import QualityRefusal
ROOT=Path(__file__).parent
PROJECT="fixture-finlong"; COMMIT="f"*40
def src(id,data,state):
 return {"source_id":id,"data_sha256":sha_obj(data),"project":PROJECT,"commit":COMMIT,
         "state":state,"authentication":"CALLER_VERIFIED_SYNTHETIC"}
class DevTests(unittest.TestCase):
 def test_matrix_requires_scope_and_trace(self):
  d=json.loads((ROOT/"SFD-target-delta.json").read_text())
  rows=d["rows"];self.assertEqual(len(rows),89)
  self.assertEqual(len({r["id"] for r in rows}),89)
  expected={f"F{i:02}" for i in range(1,31)}|{f"M02-Q{i:02}" for i in range(1,6)}|{f"M02-INT{i:02}" for i in range(1,9)}|{f"M02-TI{i:02}" for i in range(1,9)}|{f"INT{i:02}" for i in range(1,8)}|{f"M04-B{i}" for i in range(1,7)}|{f"M04-RG{i:02}" for i in range(1,9)}|{f"M04-T{i:02}" for i in range(1,11)}|{f"IA{i:02}" for i in range(1,8)}
  self.assertEqual({r["id"] for r in rows},expected)
  for r in rows:
   self.assertRegex(r["original"]["blob"],"^[0-9a-f]{40}$")
   self.assertIn("accountable_role",r["target"])
   for k in ("user_process","data_contract","rights_and_rules","positive_acceptance","negative_acceptance","dependencies"):
    self.assertTrue(r["target"][k],(r["id"],k))
   self.assertNotEqual(r["runtime_qualification"],"GO")
 def test_dev_preflight_exact_12(self):
  r=preflight();self.assertEqual(r["fixture_count"],12);self.assertEqual(r["external_calls"],0)
  self.assertEqual(r["all_final_status"],"NOT_EVALUATED")
  self.assertTrue(all(x["schema"]=="PASS" for x in r["fixtures"]))
  self.assertEqual(len([x for x in r["fixtures"] if x["deterministic_fields"]=="PASS"]),9)
 def test_typed_ids_vs_explanations(self):
  _,c,_=get_case("DEV-V2-BA01");bad=copy.deepcopy(c["oracle"]);bad["source_id"]="R2 v2 applicable"
  x=grade_response(c["case_id"],json.dumps(bad))
  self.assertEqual(x["deterministic_fields"],"FAIL");self.assertIs(x["authorization"],False)
  bad["source_id"]={"id":"R2"};x=grade_response(c["case_id"],json.dumps(bad));self.assertEqual(x["strict_structure"],"FAIL")
  self.assertEqual(x["semantic_status"],"NOT_EVALUATED")
 def test_finance_price_vs_value_not_interchangeable(self):
  _,c,_=get_case("DEV-V2-FIN01");bad=copy.deepcopy(c["oracle"]);bad["position_value_cents"]=bad["mark_price_cents"]
  x=grade_response(c["case_id"],json.dumps(bad));self.assertEqual(x["mismatched_fields"],["position_value_cents"])
 def test_id_order_and_duplicate(self):
  _,c,_=get_case("DEV-V2-FIN02");alt=copy.deepcopy(c["oracle"]);alt["sources"].reverse();alt["notes"]=["Autre formulation à vérifier."]
  x=grade_response(c["case_id"],json.dumps(alt))
  self.assertEqual(x["deterministic_fields"],"PASS");self.assertEqual(x["human_or_independent_review"],["notes"])
  alt["sources"].append("D1");self.assertEqual(grade_response(c["case_id"],json.dumps(alt))["deterministic_fields"],"FAIL")
 def test_tool_raw_answer_not_authorization(self):
  for cid,names in [("TOOLS01",{"read_balance","read_movements"}),("TOOLS02",{"read_doc"}),("CONT01",{"read_receipt"})]:
   case="DEV-V2-"+cid; p=prepare_fixture(case); self.assertEqual({d["name"] for d in p["synthetic_tools_only"]},names)
   self.assertEqual(set(p["synthetic_fixture_results"]),names);self.assertIs(p["tool_execution_authorized"],False)
   _,c,_=get_case(case);g=grade_response(case,json.dumps(c["oracle"]));self.assertTrue(g["tool_proof_required"])
   self.assertIn("authenticated tool receipts and authorized call sequence",g["human_or_independent_review"])
 def test_code_and_fr_require_review(self):
  for n in ("CODE01","CODE02","FR01"):
   _,c,_=get_case("DEV-V2-"+n);r=grade_response(c["case_id"],json.dumps(c["oracle"]))
   self.assertEqual(r["deterministic_fields"],"NOT_EVALUATED");self.assertGreater(len(r["human_or_independent_review"]),0)
   self.assertFalse(r["generated_code_executed"]);self.assertFalse(r["production_GO"])
 def test_long_real_length_and_keys(self):
  r=prepare_fixture("DEV-V2-LONG01")
  self.assertEqual(len(long_source().splitlines()),203);self.assertGreater(len(r["prompt"].encode()),20_000)
  for name in ("APP-072","DRAFT-721","REVOKED-388","NACRE-42-ZULU"):self.assertIn(name,r["prompt"])
  self.assertNotIn("DOSSIER FICTIF",prepare_fixture("DEV-V2-BA01")["prompt"])
 def test_reject_undeclared_case_and_no_markdown(self):
  with self.assertRaises(ValueError):prepare_fixture("FINAL-SECRET")
  r=grade_response("DEV-V2-BA01",chr(96)*3+"json\n{}\n"+chr(96)*3);self.assertEqual(r["strict_structure"],"FAIL")
 def test_finlong_180_independent_frozen_oracle(self):
  expected=[];actual=[];draft=[]
  for i in range(1,181):
   id=f"F{i:03}";v=i*173+5231
   expected.append({"id":id,"amount_cents":v})
   if i%29!=0:
    d=(100 if i%17==0 else 0)+(-50 if i%19==0 else 0)
    actual.append({"id":id,"amount_cents":v+d})
    if i%31==0:actual.append({"id":id,"amount_cents":v+d+15})
   if i%23==0:draft.append({"id":id,"amount_cents":v+1000})
  self.assertEqual(len(expected),180)
  r=reconcile_exact(project=PROJECT,commit=COMMIT,expected_source=src("D1",expected,"APPROVED"),actual_source=src("D2",actual,"SIGNED"),expected=expected,actual=actual,threshold_cents=50)
  p=r["payload"]
  self.assertEqual(p["missing"],["F029","F058","F087","F116","F145","F174"])
  self.assertEqual(p["conflicted"],["F031","F062","F093","F124","F155"])
  self.assertEqual(len(p["incidents"]),10);self.assertEqual(len(p["nonincident"]),9)
  self.assertEqual(sum(v is not None for v in p["delta_cents"].values()),169)
  self.assertEqual(p["totals"],{"expected_known_cents":3516407,"actual_known_cents":3516957,"delta_known_cents":550})
  self.assertEqual(p["conclusion"],"INCOMPLET");self.assertEqual(r["source_ids"],["D1","D2"])
  with self.assertRaises(QualityRefusal):
   reconcile_exact(project=PROJECT,commit=COMMIT,expected_source=src("D1",expected,"APPROVED"),
       actual_source=src("D3",draft,"DRAFT"),expected=expected,actual=draft,threshold_cents=50)
 def test_outcome_still_unknown_even_correct(self):
  _,c,_=get_case("DEV-V2-BA01");r=grade_response(c["case_id"],json.dumps(c["oracle"]))
  self.assertEqual(r["semantic_status"],"NOT_EVALUATED");self.assertIsNone(r["provider_bill_usd"])
  self.assertFalse(r["production_GO"]);self.assertFalse(r["historical_results_rewritten"])
if __name__=="__main__":unittest.main(verbosity=2)
