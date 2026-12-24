"""Offline unit tests. Do not start providers or run generated model code."""
import ast,copy,hashlib,json,unittest
from pathlib import Path
from quality_contracts import *
from quality_optimization import *
from quality_business import *
HERE=Path(__file__).resolve().parent
BASE=HERE.parent/"m01-operational-final-source"/"deploy"/"conversation"/"p0_missions.py"
PIN="86f248c7d81db862457f8d3ed99b5a11c5339aac376d775bda29dd2548c2fc6e"
def extract_schemas(path=BASE):
 if not path.exists():
  fixture=(HERE/"p0-schema-pinned.json").read_bytes()
  if hashlib.sha256(fixture).hexdigest()!="02a67119236cc58192a88cf2d5d072d43f75bdebbef6b2faae66d2b04047c9dd":raise RuntimeError("P0 PINNED FIXTURE MISMATCH")
  frozen=json.loads(fixture)
  if frozen["source_sha256"]!=PIN:raise RuntimeError("P0 SOURCE PIN MISMATCH")
  return frozen["schemas"]
 data=path.read_bytes()
 if hashlib.sha256(data).hexdigest()!=PIN:raise RuntimeError("P0 PIN MISMATCH")
 env={};targets={"MAX_TOOL_CALLS","MAX_READ_LINES","STEP_SCHEMA","SYNTHESIS_SCHEMA","ADVICE_SCHEMA"}
 def val(n):
  if isinstance(n,ast.Constant):return n.value
  if isinstance(n,ast.Name):return env[n.id]
  if isinstance(n,(ast.List,ast.Tuple)):return (list if isinstance(n,ast.List) else tuple)(val(x) for x in n.elts)
  if isinstance(n,ast.Subscript):return val(n.value)[val(n.slice)]
  if isinstance(n,ast.Dict):
   d={}
   for k,v in zip(n.keys,n.values):
    if k is None:d.update(val(v))
    else:d[val(k)]=val(v)
   return d
  if isinstance(n,ast.BinOp):
   if isinstance(n.op,ast.Add):return val(n.left)+val(n.right)
   if isinstance(n.op,ast.Mult):return val(n.left)*val(n.right)
  raise RuntimeError("unsupported schema expression")
 for n in ast.parse(data.decode()).body:
  if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in targets:
   env[n.targets[0].id]=val(n.value)
 if set(env)!=targets:raise RuntimeError("P0 schema extraction incomplete")
 return env
P0=extract_schemas();STEP=P0["STEP_SCHEMA"];SYN=P0["SYNTHESIS_SCHEMA"];ADV=P0["ADVICE_SCHEMA"]
def j(x):return json.dumps(x,ensure_ascii=False)
SAMPLE_STEP={"action":"read","path":"docs/a.md","prefix":"","query":"","start_line":1,"max_lines":P0["MAX_READ_LINES"],"reason":"Need source"}
SYNTH={"line_ids":[1],"unknowns":[],"risks":[],"recommendation":"Read cited fact."}
SCHEMA_INT={"type":"object","properties":{"a":{"type":"integer"}},"required":["a"],"additionalProperties":False}
SCHEMA_NUMBER={"type":"object","properties":{"a":{"type":"number"}},"required":["a"],"additionalProperties":False}
COMMIT="a"*40;PROJECT="fixture-q";HASH="b"*64
def line(i=1, **change):return {"line_id":i,"project":PROJECT,"commit":COMMIT,"path":"doc.md","line":2,"sha256":HASH,"authentication":"CALLER_VERIFIED",**change}
def piece(ident="a",text="AUTHENTICATED SOURCE "*100,**change):
 return {"id":ident,"project":PROJECT,"commit":COMMIT,"path":"doc.md","start_line":1,"end_line":1,"blob_sha":"c"*40,
        "text":text,"text_sha256":sha_bytes(text.encode()),"authentication":"CALLER_VERIFIED",**change}
def src(id,data,state="APPROVED",**change):return {"source_id":id,"project":PROJECT,"commit":COMMIT,"data_sha256":sha_obj(data),"state":state,"authentication":"CALLER_VERIFIED_SYNTHETIC",**change}
def scope():return dict(project=PROJECT,commit=COMMIT)

class TestsSchema(unittest.TestCase):
 def test_p0_exact(self):
  for s in (STEP,SYN,ADV):self.assertEqual(len(schema_digest(s)),64)
  self.assertEqual(strict_json(validate(j(SAMPLE_STEP),STEP)),SAMPLE_STEP)
  self.assertEqual(strict_json(validate(j(SYNTH),SYN)),SYNTH)
  a={**SYNTH,"options":[{"title":"a","tradeoff":"b","basis_ids":[1],"next_check":"c"}],"choice":1}
  self.assertEqual(strict_json(validate(j(a),ADV)),a)
 def test_restricted_step(self):
  for allowed in (["read","abstain"],["read","finalize","abstain"],["finalize","abstain"],["abstain"]):
   s=copy.deepcopy(STEP);s["properties"]["action"]["enum"]=allowed
   self.assertEqual(strict_json(validate(j({**SAMPLE_STEP,"action":allowed[0]}),s))["action"],allowed[0])
   invalid=next(x for x in STEP["properties"]["action"]["enum"] if x not in allowed)
   with self.assertRaises(QualityRefusal):validate(j({**SAMPLE_STEP,"action":invalid}),s)
  self.assertEqual(STEP["properties"]["action"]["enum"],["tree","search","read","finalize","abstain"])
 def test_step_negative_matrix(self):
  for x in [{**SAMPLE_STEP,"action":"write"},{**SAMPLE_STEP,"start_line":True},{**SAMPLE_STEP,"start_line":0},{**SAMPLE_STEP,"max_lines":81},{**SAMPLE_STEP,"query":[]},{**SAMPLE_STEP,"extra":"x"},{k:v for k,v in SAMPLE_STEP.items() if k!="reason"}]:
   with self.subTest(x=x):
    with self.assertRaises(QualityRefusal):validate(j(x),STEP)
 def test_synthesis_negative(self):
  for x in ({**SYNTH,"line_ids":[0]},{**SYNTH,"line_ids":[True]},{**SYNTH,"line_ids":list(range(1,146))},{**SYNTH,"unknowns":"x"},{**SYNTH,"risks":[1]}):
   with self.assertRaises(QualityRefusal):validate(j(x),SYN)
 def test_advice_negative(self):
  for a in ({**SYNTH,"options":[],"choice":True},{**SYNTH,"options":[],"choice":5},{**SYNTH,"options":[{"title":"a","tradeoff":"b","basis_ids":[],"next_check":"c"}]*5,"choice":1}):
   with self.assertRaises(QualityRefusal):validate(j(a),ADV)
 def test_no_correction(self):
  for raw in ('{"a":1,"a":2}','{"a":1}x',chr(96)*3+'json\n{"a":1}\n'+chr(96)*3,'{"a":NaN}','{"a":1e9999}','{"a":true}','{"a":1.0}','{"a":"1"}','{"a":1,"extra":2}','{"a":}', '{"a":1}\u00a0'):
   with self.subTest(raw=raw):
    with self.assertRaises(QualityRefusal):validate(raw,SCHEMA_INT)
 def test_decimal_exact(self):
  raw='{"a":0.123456789012345678901234567890}';out=validate(raw,SCHEMA_NUMBER)
  self.assertEqual(strict_json(raw),strict_json(out));self.assertIn("0.123456789012345678901234567890",out)
 def test_receipt_digest(self):
  raw='{ "a" : 42 }';r=inspect_text(raw,SCHEMA_INT)
  self.assertEqual(r.raw_sha256,hashlib.sha256(raw.encode()).hexdigest());self.assertEqual(r.strict_status,"PASS_STRUCTURE")
  self.assertFalse(r.execution_authorized);self.assertEqual(r.semantic_status,"NOT_EVALUATED")
 def test_unstructured_unchanged(self):
  raw=" Un texte pertinent.\n";self.assertEqual(validate(raw,None),raw)
  self.assertEqual(inspect_text(raw,None).strict_status,"UNSTRUCTURED_NOT_SCHEMA_PROVEN")
  with self.assertRaises(QualityRefusal):validate("  ",None)
 def test_unsupported_schema_and_open(self):
  for s in ({"type":"object","properties":{},"required":[]},{"type":"string","pattern":"x+"},{"type":"object","properties":{},"additionalProperties":True,"required":[]},{"type":"object","properties":{"a":{}},"required":["a"],"additionalProperties":False},{}):
   with self.assertRaises(QualityRefusal):schema_digest(s)
 def test_bounds(self):
  for raw in ("["*100+"1"+"]"*100, '{"a":"'+("x"*MAX_BYTES)+'"}','{"a":"\\ud800"}'):
   with self.assertRaises(QualityRefusal):strict_json(raw)
 def test_branch(self):
  schema={"oneOf":[{"type":"integer"},{"type":"string"}]}
  self.assertEqual(validate("12",schema),"12");self.assertEqual(validate('"a"',schema),'"a"')
  with self.assertRaises(QualityRefusal):validate("true",schema)
 def test_citation_bind(self):
  b=bind_citations(SYNTH,[line()],commit=COMMIT,project=PROJECT)
  self.assertEqual(b["status"],"ID_SCOPE_ONLY");self.assertFalse(b["execution_authorized"])
  for x,lines in [({**SYNTH,"line_ids":[2]},[line()]),({**SYNTH,"line_ids":[1,1]},[line()]),(SYNTH,[line(commit="f"*40)]),(SYNTH,[line(authentication="MODEL_SAID_SO")])]:
   with self.assertRaises(QualityRefusal):bind_citations(x,lines,commit=COMMIT,project=PROJECT)
 def test_advice_line_refs(self):
  a={**SYNTH,"options":[{"title":"a","tradeoff":"b","basis_ids":[1],"next_check":"c"}],"choice":1}
  self.assertEqual(bind_citations(a,[line()],commit=COMMIT,project=PROJECT)["line_ids"],[1])
  for bad in ({**a,"choice":2},{**a,"options":[{**a["options"][0],"basis_ids":[2]}]}):
   with self.assertRaises(QualityRefusal):bind_citations(bad,[line()],commit=COMMIT,project=PROJECT)
 def test_compiled_schema_no_mutation(self):
  s=copy.deepcopy(STEP);r=compile_schema_prompt(s)
  self.assertEqual(s,STEP);self.assertIn('"enum"',r["instruction"]);self.assertEqual(r["model_calls"],0)
  self.assertEqual(r["schema_sha256"],schema_digest(STEP))

class TestsOptimization(unittest.TestCase):
 def test_lossless_controller_serialization(self):
  raw='{\n "b": [ 1, 2 ],\n "a": "x"\n}\n';r=compact_controller_cell(raw,provenance="TRUSTED_CONTROLLER_JSON")
  self.assertGreater(r["delta_bytes"],0);self.assertEqual(strict_json(raw),strict_json(r["text"]));self.assertIsNone(r["model_tokens_saved"])
  with self.assertRaises(QualityRefusal):compact_controller_cell(raw,provenance="USER_TEXT")
 def test_evidence_roundtrip(self):
  rec=[piece("a"),piece("b"),piece("c",path="other.md")]
  q=compact_evidence_records(rec,**scope())
  self.assertEqual(q["representative_records"],2);self.assertEqual(q["aliases"]["b"],"a")
  self.assertGreater(q["delta_bytes"],0);self.assertEqual(expand_evidence_records(q),rec);self.assertIsNone(q["model_tokens_saved"])
 def test_evidence_negative(self):
  for recs in ([piece("a"),piece("b",text="contradiction")],[piece("a",commit="f"*40)],[piece("a",authentication="MODEL_REPORTED")],[piece("a",path="../secret")],[piece("a",text_sha256=HASH)]):
   with self.assertRaises(QualityRefusal):compact_evidence_records(recs,**scope())
  q=compact_evidence_records([piece("a"),piece("b")],**scope());q["representatives"]["a"]["text"]="changed"
  with self.assertRaises(QualityRefusal):expand_evidence_records(q)
 def test_tool_scope(self):
  tools=[{"name":"read","description":"read-only","input_schema":SCHEMA_INT},{"name":"publish","description":"no grant","input_schema":SCHEMA_INT}]
  p=visible_tool_catalogue(tools,allowed_names=["read"]);self.assertEqual([x["name"] for x in p["tools"]],["read"]);self.assertGreater(p["before_bytes"],p["after_bytes"])
  for names in (["unknown"],["read","read"]):
   with self.assertRaises(QualityRefusal):visible_tool_catalogue(tools,allowed_names=names)
  with self.assertRaises(QualityRefusal):visible_tool_catalogue(tools+[tools[0]],allowed_names=["read"])
 def test_stable_prefix_no_loss(self):
  msgs=[{"role":"system","content":"trusted"},{"role":"user","content":"data"},{"role":"assistant","content":"","reasoning":"trace","tool_calls":[{"id":"x"}]},{"role":"tool","content":"evidence","tool_call_id":"x"}]
  p=stable_prompt_plan(msgs,response_schema=STEP);self.assertEqual(p["messages"],msgs)
  b=stable_prompt_plan([msgs[0],{"role":"user","content":"different"}],response_schema=STEP)
  self.assertEqual(p["stable_prefix_sha256"],b["stable_prefix_sha256"])
  c=stable_prompt_plan(msgs,response_schema=SYN);self.assertNotEqual(p["stable_prefix_sha256"],c["stable_prefix_sha256"])
 def test_effort(self):
  base=dict(family="DIRECT_SIMPLE",risk="LOW",verified_evidence="COMPLETE",requested_cap=160,available_cap=1000,reserve=100,supported_efforts=["low","medium","high"])
  self.assertEqual(effort_advice(**base).effort,"low")
  self.assertEqual(effort_advice(**{**base,"family":"FINANCE"}).effort,"high")
  self.assertEqual(effort_advice(**{**base,"risk":"HIGH"}).effort,"high")
  self.assertEqual(effort_advice(**{**base,"verified_evidence":"PARTIAL"}).effort,"high")
  self.assertEqual(effort_advice(**{**base,"available_cap":200}).state,"PARK")
  self.assertEqual(effort_advice(**{**base,"supported_efforts":["max"]}).state,"PARK")
  self.assertEqual(effort_advice(**{**base,"native_deterministic_available":True}).token_cap,0)
  self.assertFalse(effort_advice(**base).execution_authorized)
 def test_mission_metrics(self):
  one=dict(request_id="r1",mission_id="m1",mission_terminal=False,reconciled=True,input=100,output=50,cached=0,reasoning=20,elapsed_s=2,actual_cost_usd=0,owner_minutes=0,strict_pass=False,semantic_pass=False,critical=False)
  two={**one,"request_id":"r2","mission_terminal":True,"strict_pass":True,"semantic_pass":True,"cached":None,"reasoning":None,"actual_cost_usd":None,"owner_minutes":None}
  out=metric_summary([one,two],aggregate_wall_s=3)
  self.assertEqual(out["missions"],1);self.assertEqual(out["semantic_pass_missions"],1);self.assertEqual(out["all_output_per_semantic_pass_mission"],100)
  self.assertIsNone(out["cache_fraction"]);self.assertIsNone(out["actual_cost_usd"]);self.assertIsNone(out["owner_minutes"])
  self.assertAlmostEqual(out["output_tps_full_elapsed"],100/3)
  with self.assertRaises(QualityRefusal):metric_summary([one,{**one,"request_id":"r2","cached":101}],aggregate_wall_s=4)
  with self.assertRaises(QualityRefusal):metric_summary([one,{**one,"request_id":"r2","reconciled":False}],aggregate_wall_s=4)
 def test_paired_no_hidden_regression(self):
  reg={"partition":"DEV","case_ids":["a"],"budget_equal":True,"tool_scope_equal":True,"authority_policy_equal":True,"registered_before_run":True,"corpus_sha256":HASH}
  a=[{"case_id":"a","semantic_pass":True,"critical":False,"output":100,"wall_s":10,"reconciled":True}]
  b=[{**a[0],"output":50,"wall_s":5}]
  self.assertEqual(compare_paired(a,b,registration=reg)["status"],"DEV_POINT_IMPROVEMENT")
  self.assertEqual(compare_paired(a,[{**b[0],"critical":True}],registration=reg)["status"],"REJECT_CRITICAL_OR_REGRESSION")
  with self.assertRaises(QualityRefusal):compare_paired(a,b,registration={**reg,"partition":"FINAL"})

class TestsBusiness(unittest.TestCase):
 def test_nav_explicit(self):
  d={"initial_cash_cents":10_000_000,"trades":[{"side":"BUY","qty":200,"unit_price_cents":5000,"fee_cents":2000},{"side":"SELL","qty":80,"unit_price_cents":5200,"fee_cents":1500}],"mark_price_cents":5100}
  v=nav_exact(**scope(),source=src("NAV",d),ledger=d)["payload"]
  self.assertEqual(v,{"cash_cents":9412500,"units":120,"mark_price_cents":5100,"position_value_cents":612000,"nav_cents":10024500,"pnl_cents":24500,"return_pct_exact":{"numerator":49,"denominator":200}})
  bad={**d,"mark_price_cents":"5100"}
  with self.assertRaises(QualityRefusal):nav_exact(**scope(),source=src("NAV",bad),ledger=bad)
  with self.assertRaises(QualityRefusal):nav_exact(**scope(),source=src("NAV",d,state="DRAFT"),ledger=d)
 def test_reconcile_missing_conflict(self):
  x=[{"id":k,"amount_cents":1000} for k in ("A","B","C","D","E")]
  y=[{"id":"A","amount_cents":1000},{"id":"B","amount_cents":1100},{"id":"D","amount_cents":1050},{"id":"E","amount_cents":1010},{"id":"E","amount_cents":1000},{"id":"F","amount_cents":1}]
  p=reconcile_exact(**scope(),expected_source=src("D1",x),actual_source=src("D2",y,state="SIGNED"),expected=x,actual=y,threshold_cents=50)["payload"]
  self.assertEqual(p["missing"],["C"]);self.assertEqual(p["conflicted"],["E"]);self.assertEqual(p["unexpected"],["F"])
  self.assertEqual(p["incidents"],[{"id":"B","delta_cents":100}]);self.assertEqual(p["nonincident"],[{"id":"D","delta_cents":50}])
  self.assertEqual(p["totals"],{"expected_known_cents":3000,"actual_known_cents":3150,"delta_known_cents":150})
  self.assertEqual(p["conclusion"],"INCOMPLET")
  with self.assertRaises(QualityRefusal):reconcile_exact(**scope(),expected_source=src("D1",x),actual_source=src("D2",y,state="DRAFT"),expected=x,actual=y,threshold_cents=50)
 def test_ba_date_and_replay(self):
  rule={"effective_from":"2027-01-01","threshold_cents":120000,"negative_allowed":False,"repeat_policy":"EXACT_RECEIPT_OR_CONFLICT"}
  cases=[{"case_id":i,"event_id":e,"amount_cents":v,"prior_committed":p} for i,e,v,p in [("a","A",119999,True),("b","B",120000,False),("c","C",-100,False),("d","A",119999,False),("e","A",120000,False)]]
  arg={**scope(),"source":src("R2",rule),"rule":rule,"cases":cases}
  self.assertEqual(apply_ba_rule(**arg,as_of=None)["payload"]["status"],"ABSTAIN")
  self.assertEqual(apply_ba_rule(**arg,as_of="2026-12-24")["payload"]["reason"],"RULE_NOT_YET_EFFECTIVE")
  self.assertEqual([x["decision"] for x in apply_ba_rule(**arg,as_of="2027-01-02")["payload"]["decisions"]],["AUTO","REVUE","REJET","RECU","CONFLIT"])
  with self.assertRaises(QualityRefusal):apply_ba_rule(**{**arg,"source":src("R2",{**rule,"threshold_cents":1})},as_of="2027-01-02")
 def test_historical_strict_preserved(self):
  r=adjudication_record(case_id="BA01",raw_receipt_sha256=HASH,strict_status="FAIL_ORACLE",semantic_status="PASS",reason="Correct R2 enriched, strict failure preserved",reviewer_ref="review-dev",evidence_refs=[HASH])
  self.assertFalse(r["machine_usable"]);self.assertEqual(r["strict_status_preserved"],"FAIL_ORACLE");self.assertFalse(r["execution_authorized"])
  self.assertFalse(r["independence_attested"])
if __name__=="__main__":unittest.main(verbosity=2)
