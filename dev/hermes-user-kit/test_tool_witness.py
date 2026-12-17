"""DEV only: drive the two wire requests with MockTransport, never open a socket."""
import json
import unittest

import httpx
from client_witness import BASE, KEY, MODEL, WitnessError
from tool_witness import NAME, REFERENCE, SCHEMA, ToolTurnWitness


class ToolCanaryTests(unittest.TestCase):
    def setUp(self):
        self.bodies = []
        self.edit_first = lambda x: None
        self.edit_second = lambda x: None
        self.w = ToolTurnWitness(httpx.MockTransport(self.server), count=3)
        self.c = httpx.Client(transport=self.w, trust_env=False)
        self.addCleanup(self.c.close)
        self.call = {"id":"call_synthetic","type":"function",
                     "function":{"name":NAME,"arguments":json.dumps({"reference":REFERENCE})}}
        self.prompt = {"role":"user","content":self.w.prompt}

    def server(self, req):
        self.bodies.append(json.loads(req.read()))
        first = len(self.bodies) == 1
        rpc = {"model":MODEL,
               "choices":[{"finish_reason":"tool_calls" if first else "stop", "message":{
                   "role":"assistant", "content":None if first else self.w.fixture["content"]}}]}
        if first:
            rpc["choices"][0]["message"]["tool_calls"] = [self.call.copy()]
        (self.edit_first if first else self.edit_second)(rpc)
        return httpx.Response(200, json=rpc)

    def send(self, msgs, tools=None):
        return self.c.post(BASE+"/chat/completions",
                           headers={"Authorization":"Bearer "+KEY},
                           json={"model": MODEL, "messages":msgs,
                                 "tools": tools if tools is not None else [{"type":"function","function":SCHEMA}]})
    def first(self):
        return self.send([self.prompt])

    def handler(self):
        return self.w.lookup({"reference":REFERENCE})

    def second(self, returned=None, call_id="call_synthetic"):
        return self.send([self.prompt, {"role":"assistant","content":None,"tool_calls":[self.call]},
                          {"role":"tool","name":NAME,"tool_call_id":call_id,
                           "content":self.handler() if returned is None else returned}])

    def verdict(self, text=None):
        return self.w.observe({"completed":True,"api_calls":2,"final_response":text or self.w.fixture["content"]})

    def test_roundtrip(self):
        self.first()
        self.second()
        proof = self.verdict()
        self.assertEqual((proof["wire_calls"],proof["tool_calls"]), (2,1))
        self.assertIn("VERIFIE=3", self.w.fixture["content"])
        self.assertRegex(proof["fixture_sha256"], r"^[0-9a-f]{64}$")
        self.assertNotIn(self.w.fixture["content"], json.dumps(self.bodies[0]))
        self.assertIn(self.w.fixture["content"], json.dumps(self.bodies[1]))

    def test_handler_cannot_run_first(self):
        with self.assertRaises(WitnessError): self.handler()
        self.assertEqual(len(self.bodies),0)

    def test_handler_cannot_be_repeated(self):
        self.first()
        self.handler()
        with self.assertRaises(WitnessError): self.handler()

    def test_wrong_local_reference(self):
        self.first()
        with self.assertRaises(WitnessError): self.w.lookup({"reference":"unlisted"})
        self.assertEqual(self.w.calls,0)

    def test_model_cannot_call_another_tool(self):
        def change(r):
            r["choices"][0]["message"]["tool_calls"][0]["function"] = {"name":"some_other_tool","arguments":"{}"}
        self.edit_first = change
        with self.assertRaises(WitnessError): self.first()
        self.assertEqual(self.w.calls,0)

    def test_same_id_required(self):
        self.first()
        with self.assertRaises(WitnessError): self.second(call_id="call_different")
        self.assertEqual(len(self.bodies),1)

    def test_false_tool_result(self):
        self.first()
        val = json.loads(self.handler())
        val["content"] = "previous value"
        with self.assertRaises(WitnessError): self.second(json.dumps(val))
        self.assertEqual(len(self.bodies),1)

    def test_without_local_handler(self):
        self.first()
        with self.assertRaises(WitnessError): self.second(json.dumps(self.w.fixture))
        self.assertEqual(len(self.bodies),1)

    def test_extra_tool_schema_never_dispatched(self):
        with self.assertRaises(WitnessError):
            self.send([self.prompt], tools=[{"type":"function","function":SCHEMA}]*2)
        self.assertEqual(len(self.bodies),0)

    def test_replayed_final_is_not_a_pass(self):
        self.first()
        self.edit_second = lambda r: r["choices"][0]["message"].update(content="VERIFIE=8 TEMOIN=previous")
        with self.assertRaises(WitnessError): self.second()
        with self.assertRaises(WitnessError): self.verdict()

    def test_hermes_must_return_same_final(self):
        self.first()
        self.second()
        with self.assertRaises(WitnessError): self.verdict("something else")

    def test_third_wire_attempt_invalidates(self):
        self.first()
        self.second()
        with self.assertRaises(WitnessError): self.first()
        with self.assertRaises(WitnessError): self.verdict()
        self.assertEqual(len(self.bodies),2)

    def test_duplicate_json_key_tool_arguments_rejected(self):
        self.call["function"]["arguments"] = '{"reference":"wrong","reference":"m04-observed-count"}'
        with self.assertRaises(WitnessError): self.first()

    def test_secret_leak_in_first_prompt_rejected(self):
        with self.assertRaises(WitnessError):
            self.send([{"role":"system","content":self.w.fixture["content"]}, self.prompt])
        self.assertEqual(len(self.bodies),0)


if __name__ == "__main__":
    unittest.main()
