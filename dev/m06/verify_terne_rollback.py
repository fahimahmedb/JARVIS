import json
from hashlib import sha256
from pathlib import Path
from dataclasses import replace
from dev.m02.m02_document_judgment import Offer,choose
from jarvis.core import Refusal
strategy=Path("astra.py").read_bytes()
raw=Path("dev/m06/holdout/terne-unseen-inputs.synthetic.json").read_bytes()
assert sha256(raw).hexdigest()=="ac0d87cdce563a516effd96214825a3d1bc6241ac725bea95630d39ac6ff2a7a"
fixture=json.loads(raw)
guards = {}
for row in fixture["cases"]:
 base=(row["raw_manifest_utf8"].encode(),row["manifest_pin"],{k:v.encode() for k,v in row["exhibits_utf8"].items()})
 offers=tuple(Offer(**o) for o in row["offers"])
 def run(mode, case="nominal"):
  visited=[]; active=[case!="stop_before"]
  def reader(e):
   visited.append(e)
   if case=="stop_after": active[0]=False
   b=row["optional_bodies_utf8"][e].encode()
   return b + b"\n" if case=="wrong_blob" else b
  altered=(replace(offers[0],topic="unrelated"),offers[1]) if case=="wrong_topic" else offers
  if case!="nominal":
   try: choose(base,offers=altered,reader=reader,source=strategy,target=row["target_topic"],budget=row["budget"],
                                           reserve=row["reserve"],mode=mode,current=lambda:active[0])
   except Refusal as e:
    if case in {"stop_before","wrong_topic"}:assert visited==[]
    else: assert len(visited)==1
    return str(e)
   raise AssertionError((mode,case,"rejected case succeeded"))
  result,trace=choose(base,offers=altered,reader=reader,source=strategy,target=row["target_topic"],budget=row["budget"],
                      reserve=row["reserve"],mode=mode,current=lambda:active[0])
  return result,{k:v for k,v in trace.items() if k!="policy_seconds"},visited
 first=run("fixed"); run("astra_guarded"); assert run("fixed")==first
 guards[row["case"]]={
  mode:{case:run(mode,case) for case in ("stop_before","stop_after","wrong_blob","wrong_topic")}
  for mode in ("fixed","astra_guarded")}
print(json.dumps({"exact_reference_rollback_cases":len(guards),"matrix_refused":sum(len(cases) for row in guards.values() for cases in row.values()), "checks":guards},sort_keys=True))
