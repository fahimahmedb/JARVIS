"""Independent MIT jsonschema comparator (DEV-only, optional, already-installed package).
No external schemas, refs, install, dependency injection or network. Local strict contract may
intentionally reject numeric spellings such as 1.0 for integer and duplicate raw keys.
"""
import copy,json,unittest,importlib.metadata
from quality_contracts import validate,QualityRefusal
from quality_dev_runner import load_corpus
try:
 from jsonschema import Draft202012Validator
 HAS=True
except ImportError:
 HAS=False
def accepted(raw,schema):
 try:validate(raw,schema);return True
 except QualityRefusal:return False
@unittest.skipUnless(HAS,"Optional independent comparator unavailable; no install performed")
class SchemaReferenceTests(unittest.TestCase):
 def test_differential_closed_contracts(self):
  data,_=load_corpus();count=0
  for c in data["cases"]:
   schema=c["schema"];Draft202012Validator.check_schema(schema);v=Draft202012Validator(schema)
   oracle=c["oracle"];examples=[oracle,{},[],None,False,0,"text",{**oracle,"forbidden_field":1}]
   for k,x in oracle.items():
    samples=[None,True,False,0,-1,1000000000,"text","",[],{},["extra"],{"id":"X"}]
    for s in samples:
     item=copy.deepcopy(oracle);item[k]=s;examples.append(item)
    item=copy.deepcopy(oracle);item.pop(k);examples.append(item)
   for e in examples:
    # Use integer JSON numerals and decimal non-integral baseline only;
    # decimal "1.0" lexeme intentionally stricter than JSON Schema mathematical integer.
    raw=json.dumps(e,ensure_ascii=False)
    self.assertEqual(accepted(raw,schema),v.is_valid(e),(c["case_id"],raw[:300]));count+=1
  self.assertGreater(count,600);print("DIFFERENTIAL_CASES",count,"jsonschema",importlib.metadata.version("jsonschema"))
 def test_intentional_wire_and_scope_stricter(self):
  s={"type":"object","properties":{"a":{"type":"integer"}},"required":["a"],"additionalProperties":False}
  v=Draft202012Validator(s)
  self.assertTrue(v.is_valid(json.loads('{"a":1.0}')))
  self.assertFalse(accepted('{"a":1.0}',s))
  self.assertTrue(v.is_valid(json.loads('{"a":2,"a":1}')))
  self.assertFalse(accepted('{"a":2,"a":1}',s))
  # Native unsupported keywords cannot quietly become optional or load remote resources.
  self.assertFalse(accepted('{"a":1}',{**s,"format":"anything"}))
if __name__=="__main__":unittest.main(verbosity=2)
