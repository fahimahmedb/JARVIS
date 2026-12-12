import copy
import json
import unittest
from tools.qwen_tool_gate import MODEL,SHA,Block,tool_call,final,check_slots,strict_json

def response(msg,finish="tool_calls"):
    return {"model":MODEL,"choices":[{"finish_reason":finish,"message":{"role":"assistant",**msg}}]}
def call(lot="LOT-A"):
    return {"id":"fixture","type":"function","function":{"name":"lookup_receipt","arguments":json.dumps({"lot":lot})}}
class QwenGateTests(unittest.TestCase):
    def test_exact_call(self):
        m,i=tool_call(response({"tool_calls":[call()],"content":None}),"LOT-A")
        self.assertEqual(i,"fixture")
        self.assertEqual(m["tool_calls"][0],call())
    def test_call_scope(self):
        for c in (call("LOT-C"),{"id":"fixture","type":"function","function":{"name":"shell","arguments":"{}"}}, {"id":"fixture","type":"function","function":{"name":"lookup_receipt","arguments":'{"lot":"LOT-A","lot":"LOT-C"}'}}):
            with self.subTest(c=c),self.assertRaises(Block):tool_call(response({"tool_calls":[c]}),"LOT-A")
    def test_multiple_calls_and_text(self):
        for m in ({"tool_calls":[call(),call()]},{"tool_calls":[call()],"content":"already done"}):
            with self.assertRaises(Block):tool_call(response(m),"LOT-A")
    def test_exact_final(self):
        final(response({"content":"PASS:"+SHA},"stop"),"PASS:"+SHA)
        final(response({"content":"PARK"},"stop"),"PARK")
    def test_false_success_and_truncation(self):
        for b in (response({"content":"PASS"},"stop"),response({"content":"BLOCK"},"length"),response({"content":"BLOCK","tool_calls":[call()]},"stop")):
            with self.assertRaises(Block):final(b,"BLOCK")
    def test_model_and_slot_identity(self):
        b=response({"content":"PARK"},"stop");b["model"]="wrong"
        with self.assertRaises(Block):final(b,"PARK")
        self.assertEqual(check_slots([{"n_ctx":65536}]),65536)
        for slots in ([],[{"n_ctx":32000}],[{"n_ctx":65536},{"n_ctx":65536}],[{"n_ctx":"65536"}]):
            with self.assertRaises(Block):check_slots(slots)
    def test_nonfinite_json(self):
        with self.assertRaises(Block):strict_json('{"value":NaN}')
if __name__=="__main__":unittest.main()
