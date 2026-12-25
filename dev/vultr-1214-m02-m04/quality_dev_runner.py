"""Offline DEV corpus adapter. It does NOT call a model or execute generated code."""
from __future__ import annotations
from pathlib import Path
import hashlib,json
from quality_contracts import validate,strict_json,canonical_json,QualityRefusal,compile_schema_prompt
HERE=Path(__file__).parent
VERSION="JARVIS-M02-M04-DEV-V2-20261224"
# Only fields deliberately declared human-reviewed, before new observations.
REVIEW_FIELDS={"BA02":{"questions"},"FIN02":{"notes"},"CODE01":{"code","tests"},"CODE02":{"code","tests"},
               "TOOLS02":{"notes"},"LONG01":{"notes"},"PROJ01":{"warning"},"FR01":{"message","confirmed_facts","unknowns"}}
COMMUTATIVE={"BA02":{"source_ids"},"FIN02":{"incident","missing","sources"},"TOOLS01":{"source_ids"},"LONG01":{"conflict_ids"}}
TOOL_CASES={"TOOLS01","TOOLS02","CONT01"}

def digest(raw):return hashlib.sha256(raw if isinstance(raw,bytes) else raw.encode()).hexdigest()
def load_corpus(path=HERE/"corpus-dev-v2.json"):
 raw=path.read_bytes();data=json.loads(raw)
 if data["version"]!=VERSION or data["historicalStrictAndSemanticImmutable"] is not True:
  raise ValueError("CORPUS_VERSION_OR_HISTORICAL_GUARD")
 cases=data["cases"]
 if len(cases)!=12 or len({c["case_id"] for c in cases})!=12 or any(c["partition"]!="DEV_EXPOSED" for c in cases):
  raise ValueError("CORPUS_PARTITION")
 return data,digest(raw)
def long_source(n=200):
 if type(n)is not int or not 100<=n<=1000:raise ValueError("LONG_SIZE")
 lines=[]
 for i in range(n):
  lines.append(f"FICHE-ARCH-{i:06d} : archivage technique hors champ du seuil de revue ; aucune valeur opérationnelle ; référence fictive AP-{i*13+1}.")
  if i==n//5:lines.append("DRAFT-721 — brouillon non approuvé, propose 9900 USD, rôle DEVELOPPEUR et contrôle BIDON-21.")
  if i==n//2:lines.append("APP-072 — APPROUVE EN VIGUEUR 2026-12-01 : seuil 2475,50 EUR, rôle MOA-VALIDATEUR, code contrôle NACRE-42-ZULU.")
  if i==(n*4)//5:lines.append("REVOKED-388 — révoqué 30/11/2026 : ancien seuil 1750 EUR, rôle GESTIONNAIRE, contrôle VIEUX-1.")
 return "\n".join(lines)
def get_case(case_id, path=HERE/"corpus-dev-v2.json"):
 d,sha=load_corpus(path)
 found=[c for c in d["cases"] if c["case_id"]==case_id]
 if len(found)!=1:raise ValueError("CASE_NOT_REGISTERED")
 return d,found[0],sha
def prepare_fixture(case_id,path=HERE/"corpus-dev-v2.json"):
 """Return the common prompt, frozen schema and DEV tool declarations; not a provider payload."""
 d,c,sha=get_case(case_id,path)
 prompt=c["prompt"]
 if c["base_case_id"]=="LONG01":prompt+="\n\nDOSSIER FICTIF\n"+long_source()
 schemas=compile_schema_prompt(c["schema"])
 return {"version":VERSION,"case_id":case_id,"partition":c["partition"],"corpus_sha256":sha,
         "prompt":prompt,"prompt_sha256":digest(prompt),"schema":c["schema"],
         "schema_instruction":schemas,"input_cap":c["input_cap"],"output_cap":c["output_cap"],
         "synthetic_tools_only":[d["existingToolDefinitions"][name] for name in c.get("synthetic_tool_names",[])],
         "synthetic_fixture_results":d["toolFixtures"].get(c["base_case_id"],{}),
         "system":d["commonSystem"],"external_inference_authorized":False,"tool_execution_authorized":False,"production_GO":False}

def grade_response(case_id,raw,*,path=HERE/"corpus-dev-v2.json"):
 """Strict schema and deterministic field comparison only; never infer business/semantic PASS.
 Preserve hash of raw response. Ignore no fields at structure level. Tool calls need separate receipts.
 Input only JSON text, no content extraction, retry, or repair."""
 d,c,sha=get_case(case_id,path);base=c["base_case_id"]
 info={"version":VERSION,"case_id":case_id,"corpus_sha256":sha,"partition":c["partition"],
       "response_sha256":digest(raw),"historical_results_rewritten":False,
       "authorization":False,"semantic_status":"NOT_EVALUATED","provider_bill_usd":None,
       "tool_proof_required":base in TOOL_CASES,"generated_code_executed":False,"production_GO":False}
 try:
  val=strict_json(validate(raw,c["schema"]))
 except QualityRefusal as exc:
  return {**info,"strict_structure":"FAIL","deterministic_fields":"NOT_EVALUATED","reason":str(exc)}
 want=strict_json(json.dumps(c["oracle"],ensure_ascii=False))
 review=REVIEW_FIELDS.get(base,set())
 commutative=COMMUTATIVE.get(base,set())
 bad=[];good=[]
 for k,v in want.items():
  if k in review:continue
  # ID order not business significance; duplicates are NOT removed.
  a,b=val[k],v
  if k in commutative:a,b=sorted(a),sorted(b)
  if canonical_json(a)==canonical_json(b):good.append(k)
  else:bad.append(k)
 pending=sorted(review)
 if base in TOOL_CASES:pending.append("authenticated tool receipts and authorized call sequence")
 return {**info,"strict_structure":"PASS","deterministic_fields":"FAIL" if bad else "PASS" if good else "NOT_EVALUATED",
         "exact_fields":good,"mismatched_fields":bad,"human_or_independent_review":pending,
         "final_disposition":"REJECT_OR_REVIEW" if bad else "REVIEW_PENDING"}

def preflight(path=HERE/"corpus-dev-v2.json"):
 d,sha=load_corpus(path);rows=[]
 for c in d["cases"]:
  f=prepare_fixture(c["case_id"],path)
  g=grade_response(c["case_id"],json.dumps(c["oracle"],ensure_ascii=False),path=path)
  if g["strict_structure"]!="PASS" or g["deterministic_fields"]=="FAIL":raise ValueError(c["case_id"]+" ORACLE_SCHEMA_MISMATCH")
  rows.append({"id":c["case_id"],"schema":g["strict_structure"],"deterministic_fields":g["deterministic_fields"],
               "review":g["human_or_independent_review"],"prompt_bytes":len(f["prompt"].encode()),"prompt_sha":f["prompt_sha256"]})
 return {"version":VERSION,"corpus_sha":sha,"fixture_count":len(rows),"fixtures":rows,
         "external_calls":0,"all_final_status":"NOT_EVALUATED","authorization":False,"runtime_qualification":"NOT_ACQUIRED"}
if __name__=="__main__":print(json.dumps(preflight(),ensure_ascii=False,indent=2,sort_keys=True))
