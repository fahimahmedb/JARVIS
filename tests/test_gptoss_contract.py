import json
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from jarvis.core import Store,Refusal
from jarvis.model import LocalBackend
from jarvis.daemon import serve
from test_model import endpoint,envelope,C,P

MODEL="gpt-oss-10.2b-q4-k-m"

class GPTOSSContractTests(unittest.TestCase):
    def call(self,content):
        with endpoint(envelope(content,model=MODEL)) as (b,seen):
            result=replace(b,model=MODEL).propose(C)
            return result,seen[0][1]
    def test_short_choice_schema_and_mapping(self):
        result,req=self.call('{"choice":"C1"}')
        self.assertEqual(result,P)
        self.assertEqual(req["reasoning_effort"],"low")
        schema=req["response_format"]["json_schema"]["schema"]
        self.assertEqual(schema["properties"]["choice"]["enum"],["PARK","C1","C2"])
        self.assertFalse(schema["additionalProperties"])
        self.assertNotIn("a"*64,json.dumps(req["messages"]))
        self.assertEqual(self.call('{"choice":"C2"}')[0]["task_id"],"b"*64)
        self.assertEqual(self.call('{"choice":"PARK"}')[0],{"decision":"PARK","task_id":None})
    def test_strict_choice_no_fallback(self):
        for content in ['{"choice":"C0"}','{"choice":"C3"}','{"choice":"C1","shell":"bad"}','{"choice":"PARK","choice":"C1"}','{"choice":true}',json.dumps(P)]:
            with self.subTest(content=content),endpoint(envelope(content,model=MODEL)) as (b,_):
                with self.assertRaises(Refusal):replace(b,model=MODEL).propose(C)
    def test_model_refusal_stops_one_wake_not_idle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/"state.sqlite"
            with Store(db,root,create=True):pass
            calls=[]
            def step(store):
                calls.append(1)
                return {"admission":{"status":"BLOCK","reason":"MODEL_PROPOSAL_REFUSED"},"execution":{"status":"IDLE_NO_ADMISSIBLE_WORK"}}
            result=serve(db,root,.1,1,4,step=step,stop_on_admission_refusal=True)
            self.assertEqual(len(calls),1)
            self.assertEqual(result["last_result"],"BLOCK")
            self.assertEqual(result["reason"],"MODEL_PROPOSAL_REFUSED")
            self.assertEqual(result["verified"],0)
            self.assertEqual(result["blocked"],1)
