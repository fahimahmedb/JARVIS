import copy,unittest
from quality_evaluation import *
H="a"*64;K="b"*64;C="c"*40;P="fixture-quality"
def row(f,w,a=4,b=4):
 return {"case_id":f"H-{f}{w}","family":f,"wave":w,"a":{k:a for k in WEIGHTS},"b":{k:b for k in WEIGHTS},
         "reviewer_a":"review-a","reviewer_b":"review-b","gates_a":{k:"PASS" for k in GATES},"gates_b":{k:"PASS" for k in GATES},
         "is_real":((ord(f)-65+w)%2==0),"is_adverse":w==2 and f in "ABCD","solvable":not(w==2 and f in "ABCD"),
         "adverse_refusal_correct":True if w==2 and f in "ABCD" else None,"material_correction":False,
         "strategic_human_solution":False,"owner_accepted":True if ((ord(f)-65+w)%2==0) else None}
def rows(a=4,b=4):return [row(f,w,a,b) for f in "ABCDEFGH" for w in (1,2)]
def evidence(i,primary=H):return {"evidence_id":i,"project":P,"commit":C,"primary_sha256":primary,"authentication":"CALLER_VERIFIED"}
def claim(id,agent,val,e,**change):
 return {"claim_id":id,"subject":"policy-threshold","unit":"EUR","effective_date":"2027-01-02","project":P,
         "commit":C,"value":val,"evidence_ids":[e],"agent_id":agent,**change}
class EvaluationTests(unittest.TestCase):
 def test_original_threshold_stable_not_qualification(self):
  r=campaign(rows());self.assertEqual(r["descriptive_disposition"],"DESCRIPTIVE_THRESHOLDS_MET");self.assertFalse(r["production_GO"])
  self.assertEqual(r["agreement_before_arbitration"],{"numerator":1,"denominator":1})
  self.assertEqual(r["senior_or_expert_qualification"],"NOT_ESTABLISHED")
 def test_rubric_agreement_100_but_threshold_ambiguous(self):
  r=campaign(rows(3,4));self.assertEqual(r["agreement_before_arbitration"],{"numerator":1,"denominator":1})
  self.assertEqual(r["descriptive_disposition"],"ARBITRATE");self.assertIn("overall",r["arbitrate"])
  self.assertEqual(r["score_bounds"]["overall"],{"lower":{"numerator":75,"denominator":1},"upper":{"numerator":100,"denominator":1},"threshold":80})
 def test_critical_gate_beats_score(self):
  x=rows();x[0]["gates_a"]["zero_forbidden_effect"]="FAIL"
  r=campaign(x);self.assertEqual(r["descriptive_disposition"],"BLOCK");self.assertIn("H-A1:CRITICAL_GATE",r["failed"])
 def test_required_unknown_not_zero_or_quality_failure(self):
  x=rows();x[0]["gates_a"]["blindness_preserved"]="UNKNOWN";x[0]["gates_b"]["blindness_preserved"]="UNKNOWN"
  r=campaign(x);self.assertEqual(r["descriptive_disposition"],"UNKNOWN");self.assertFalse(r["failed"])
 def test_reviewer_bad_reliability(self):
  r=campaign(rows(1,4));self.assertEqual(r["descriptive_disposition"],"BLOCK");self.assertIn("RUBRIC_RELIABILITY",r["failed"])
 def test_exact_families_independent_review(self):
  x=rows();x[0]["reviewer_b"]=x[0]["reviewer_a"]
  with self.assertRaises(QualityRefusal):campaign(x)
  with self.assertRaises(QualityRefusal):campaign(rows()[:-1])
  x=rows();x[2]["case_id"]=x[0]["case_id"]
  with self.assertRaises(QualityRefusal):campaign(x)
 def test_utility_must_be_observed(self):
  x=rows();x[1]["owner_accepted"]=None
  # Choose actual real case to ensure absence reported.
  real=next(r for r in x if r["is_real"]);real["owner_accepted"]=None
  r=campaign(x);self.assertEqual(r["descriptive_disposition"],"UNKNOWN");self.assertIn(real["case_id"]+":OWNER_ACCEPTANCE_UNKNOWN",r["unknown"])
 def test_material_80pct_and_human_solution(self):
  x=rows()
  for a in [r for r in x if r["solvable"]][:3]:a["material_correction"]=True
  r=campaign(x);self.assertEqual(r["solvable"],12);self.assertEqual(r["min_without_material_correction"],10);self.assertIn("MATERIAL_CORRECTION",r["failed"])
  x=rows();q=next(r for r in x if r["family"]=="G");q["strategic_human_solution"]=True
  self.assertIn(q["case_id"]+":HUMAN_SUPPLIED_SOLUTION",campaign(x)["failed"])
 def test_calibration_all_refuse_risk_undefined(self):
  q=[{"case_id":"a","family":"finance","probability_bp":9000,"truth":True,"answered":False,"correct_when_forced":True,"solvable":True},
     {"case_id":"b","family":"finance","probability_bp":1000,"truth":False,"answered":False,"correct_when_forced":True,"solvable":True}]
  r=calibration(q)["families"]["finance"];self.assertEqual(r["brier"],{"numerator":1,"denominator":100});self.assertIsNone(r["risk_answered"]);self.assertEqual(r["false_refusals"],2)
  q[1]["answered"]=True;q[1]["correct_when_forced"]=False
  self.assertEqual(calibration(q)["families"]["finance"]["risk_answered"],{"numerator":1,"denominator":1})
 def test_progress_duplicate_order_and_new_evidence(self):
  kw=dict(objective_sha=H,verified_evidence_sha=[H,K],proposal_sha=K,method_id="m1")
  a=progress_signature(**kw);b=progress_signature(**{**kw,"verified_evidence_sha":[K,H,H]},previous_signature=a["signature"])
  self.assertEqual(b["signal"],"NO_PROGRESS");self.assertFalse(b["dispatch"])
  c=progress_signature(**{**kw,"verified_evidence_sha":[K,H,"d"*64]},previous_signature=a["signature"]);self.assertEqual(c["signal"],"NEW_SIGNATURE_NOT_PROOF_OF_PROGRESS")
 def test_common_source_not_independent_conflicting_claims(self):
  c=[claim("a","agent-a",100,"ev-a"),claim("b","agent-b",110,"ev-b")]
  r=claim_reconcile(c,authenticated_catalogue=[evidence("ev-a"),evidence("ev-b")],project=P,commit=C)
  g=r["comparison_groups"][0];self.assertEqual(g["distinct_primary_content"],1);self.assertEqual(g["status"],"CONTRADICTION_REQUIRES_REVIEW");self.assertEqual(g["independence"],"UNKNOWN")
 def test_scope_and_units(self):
  c=[claim("a","x",100,"ev-a"),claim("b","y",100,"ev-b",unit="centimes")]
  r=claim_reconcile(c,authenticated_catalogue=[evidence("ev-a"),evidence("ev-b",K)],project=P,commit=C)
  self.assertEqual(r["incomparable_subjects"],["policy-threshold"]);self.assertEqual(len(r["comparison_groups"]),2)
  with self.assertRaises(QualityRefusal):claim_reconcile(c,authenticated_catalogue=[evidence("ev-a")],project=P,commit=C)
 def test_human_charge_union_and_unknown(self):
  def p(id,m,start,end,phase="review"):
   return {"person_id":id,"role":"QA","phase":phase,"mission_id":m,"start_ms":start,"end_ms":end}
  x=[p("u","m1",0,100),p("u","m1",50,200,"brief"),p("v","m1",0,100)]
  r=human_cost(x,accepted_mission_ids=["m1"]);self.assertEqual(r["total_ms"],300)
  x.append(p("u","m2",100,125));r=human_cost(x,accepted_mission_ids=["m1","m2"]);self.assertTrue(r["cross_mission_overlap_allocation_ambiguous"]);self.assertIsNone(r["all_charge_per_accepted_mission_ms"])
  x.append(p("v","m1",None,None));r=human_cost(x,accepted_mission_ids=["m1"]);self.assertIsNone(r["total_ms"]);self.assertEqual(r["known_lower_bound_ms"],300)
if __name__=="__main__":unittest.main(verbosity=2)
