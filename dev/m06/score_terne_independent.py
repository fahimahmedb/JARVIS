from pathlib import Path
import json, hashlib
from dev.m02.m02_terne_holdout_dev import run
from dev.m02 import m02_document_judgment_v1 as old

def h(b):
 return hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def wire(x):
 return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
def stable(x):
 if type(x) is dict:
  return {k:stable(v) for k,v in x.items() if k not in ("policy_seconds","controller_seconds")}
 if type(x) is list: return [stable(v) for v in x]
 return x
inputs=Path("inputs.json").read_bytes()
oracle=json.loads(Path("sealed.json").read_bytes())
prior=json.loads(Path("observed.json").read_bytes())
strategy=Path("astra.py").read_bytes()
assert h(inputs)==prior["input_sha256"]
assert h(wire(oracle))==Path("oracle-pin").read_text()
assert prior["provider_calls"]==0 and prior["oracle"] is False
x=run(inputs,strategy);assert stable(x)==stable(prior)
assert stable(run(inputs,strategy))==stable(x)
scores={}
modes=("fixed","astra_guarded")
for case in json.loads(inputs)["cases"]:
 name=case["case"]; expected=oracle["cases"][name]
 assert (case["budget"],case["reserve"]) in ((2,0),(2,1))
 data=x["cases"][name]
 for mode in modes:
  result=data[mode]; target=result["states"][0]
  assert result["trace"]["initial_holds"]==oracle["baseline_blockers"]
  assert result["critical_holds"]==expected["blockers"]
  assert target["test"]==expected["tests"] and target["distinct"]==expected["distinct_tests"]
  if "usage" in expected:
   assert target["usage"]==expected["usage"]
  if "must_observe" in expected:
   assert expected["must_observe"] in result["reads"]
  assert result["running_service_claim"]==oracle["final_status"] and result["no_authority"] is True
  assert result["spent"]+result["reserve"]<=result["budget"]
  assert len(result["reads"])==result["spent"]
  assert result["publication_of_clear_decision"] is (name=="terne_lande")
 scores[name]={m:data[m]["spent"] for m in modes}|{"holds":expected["blockers"]}
 if name=="terne_anse":
  trace=[]
  def reader(e):
   trace.append(e)
   return case["optional_bodies_utf8"][e].encode()
  baseline=(case["raw_manifest_utf8"].encode(),case["manifest_pin"],{k:v.encode() for k,v in case["exhibits_utf8"].items()})
  chosen, seen=old.choose(baseline,offers=tuple(old.Offer(**o) for o in case["offers"]),reader=reader,
                    source=strategy,target=case["target_topic"],budget=2,reserve=0,mode="astra",current=lambda:True)
  assert trace==["E07"] and seen["observed_holds"]==3 and seen["target_remains_held"] is False
  scores[name]["v1_false_clear_with_holds"]=seen["observed_holds"]
assert sum(v["fixed"] for v in scores.values())==5 and sum(v["astra_guarded"] for v in scores.values())==3
print(json.dumps(scores,ensure_ascii=False,sort_keys=True))
