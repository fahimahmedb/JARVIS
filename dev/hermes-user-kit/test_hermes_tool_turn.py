"""Executable registry/SDK lifetime contract using doubles only."""
from types import SimpleNamespace
import json
import unittest
import httpx
from client_witness import BASE, KEY, MODEL, WitnessError
from tool_witness import NAME, TOOLSET, REFERENCE, ToolTurnWitness
from hermes_tool_turn import run_tool_fixture


class Registry:
    def __init__(self):
        self.tool = None
    def get_entry(self, name):
        assert name == NAME
        return self.tool
    def get_tool_names_for_toolset(self, name):
        assert name == TOOLSET
        return [NAME] if self.tool else []
    def register(self, name, set_name, schema, handler, max_result_size_chars):
        assert self.tool is None and (name, set_name) == (NAME, TOOLSET)
        assert max_result_size_chars == 2000
        self.tool = SimpleNamespace(schema=schema, handler=handler)
    def deregister(self, name):
        assert name == NAME and self.tool is not None
        self.tool = None


class TestToolTurn(unittest.TestCase):
    def setUp(self):
        self.wire = 0
        self.isolate_closed = False
        self.registry = registry = Registry()
        class UpstreamDouble:
            def __init__(self, **kwargs):
                assert kwargs["max_iterations"] == 2 and kwargs["enabled_toolsets"] == [TOOLSET]
                assert kwargs["base_url"] == BASE and kwargs["api_key"] == KEY
                assert kwargs["skip_memory"] and kwargs["skip_background_review"] and not kwargs["checkpoints_enabled"]
                self.provider, self.api_mode, self.model = kwargs["provider"],kwargs["api_mode"],kwargs["model"]
                self.tools = [{"type":"function", "function":registry.tool.schema}]
                self.valid_tool_names = {NAME}
                self._disable_streaming, self._fallback_chain = True, []
                self.primary = self._create_openai_client({"base_url": BASE,"api_key":KEY},
                                                          reason="agent_init", shared=True)
            def _create_openai_client(self, kwargs, *, reason, shared):
                assert kwargs["default_headers"]["Accept-Encoding"] == "identity" and kwargs["max_retries"] == 0
                return kwargs["http_client"]
            def req(self, msgs):
                with self._create_openai_client({"base_url":BASE,"api_key":KEY},
                                                reason="chat_completion_request", shared=False) as http:
                    return http.post(BASE+"/chat/completions",
                                     headers={"Authorization":"Bearer "+KEY},
                                     json={"model":MODEL,"tools":self.tools,"messages":msgs}).json()
            def run_conversation(self, prompt, conversation_history):
                assert conversation_history == []
                msgs = [{"role":"user","content":prompt}]
                reply = self.req(msgs)["choices"][0]["message"]
                call = reply["tool_calls"][0]
                value = registry.tool.handler(json.loads(call["function"]["arguments"]))
                final = self.req([*msgs, reply, {"role":"tool","tool_call_id":call["id"],"content":value}])
                return {"completed":True,"api_calls":2,"final_response":final["choices"][0]["message"]["content"]}
            def close(self):
                self.primary.close()
        self.cls = UpstreamDouble

        class CountClose(httpx.MockTransport):
            def close(_):
                self.isolate_closed = True
        self.w = ToolTurnWitness(CountClose(self.backend), count=8)

    def backend(self, req):
        self.wire += 1
        role = {"role":"assistant","content":None if self.wire == 1 else self.w.fixture["content"]}
        if self.wire == 1:
            role["tool_calls"] = [{"id":"call_realshape","type":"function",
                                   "function":{"name":NAME,"arguments":json.dumps({"reference":REFERENCE})}}]
        return httpx.Response(200, json={"model":MODEL,"choices":[{"message":role,
                           "finish_reason":"tool_calls" if self.wire == 1 else "stop"}]})

    def test_isolated_mock_with_two_request_clients(self):
        proof = run_tool_fixture(self.cls,self.registry,self.w)
        self.assertEqual(self.wire,2)
        self.assertTrue(proof["final_equals_tool_result"])
        self.assertIsNone(self.registry.tool)
        self.assertTrue(self.isolate_closed)

    def test_differential_run_does_not_accept_previous_fixture(self):
        class Replay(self.cls):
            def run_conversation(self, *args, **kwargs):
                fresh = super().run_conversation(*args, **kwargs)
                fresh["final_response"] = "VERIFIE=3 TEMOIN=00000000000000000000000000000000"
                return fresh
        with self.assertRaises(WitnessError): run_tool_fixture(Replay,self.registry,self.w)
        self.assertEqual(self.wire,2)
        self.assertIsNone(self.registry.tool)

    def test_never_overwrite_existing_tool(self):
        self.registry.tool = object()
        with self.assertRaises(WitnessError): run_tool_fixture(self.cls,self.registry,self.w)
        self.assertIsNotNone(self.registry.tool)
        self.assertEqual(self.wire,0)

    def test_deregisters_on_error(self):
        class Failed(self.cls):
            def run_conversation(self,*a,**k):
                raise RuntimeError("unit test: turn failed pre-wire")
        with self.assertRaises(RuntimeError): run_tool_fixture(Failed,self.registry,self.w)
        self.assertIsNone(self.registry.tool)
        self.assertTrue(self.isolate_closed)
        self.assertEqual(self.wire,0)

    def test_refuses_unexpected_native_surface(self):
        class Extra(self.cls):
            def __init__(self,**k):
                super().__init__(**k)
                self.valid_tool_names.add("terminal")
        with self.assertRaises(WitnessError): run_tool_fixture(Extra,self.registry,self.w)
        self.assertIsNone(self.registry.tool)
        self.assertEqual(self.wire,0)

    def test_refuses_foreign_sdk_setup(self):
        class Alternate(self.cls):
            def run_conversation(self,*a,**k):
                self._create_openai_client({"base_url":"https://other.invalid","api_key":KEY},
                                           reason="chat_completion_request", shared=False)
        with self.assertRaises(WitnessError): run_tool_fixture(Alternate,self.registry,self.w)
        self.assertEqual(self.wire,0)
        self.assertIsNone(self.registry.tool)


if __name__ == "__main__":
    unittest.main()
