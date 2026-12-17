"""Run with: python -m unittest -v test_client_witness (httpx 0.28.1). Never touches a socket."""
from types import SimpleNamespace
import unittest
import httpx
from client_witness import BASE, KEY, MODEL, Witness, WitnessError, bind_primary_client


class TestClientWitness(unittest.TestCase):
    def setUp(self):
        self.body_change = lambda b: None
        self.response_change = lambda b: None
        self.status = 200
        self.seen = 0

        def backend(req):
            self.seen += 1
            reply = {"model": MODEL, "choices": [{"index": 0, "finish_reason": "stop",
                       "message": {"role": "assistant", "content": self.w.marker}}]}
            self.response_change(reply)
            return httpx.Response(self.status, json=reply)

        self.w = Witness(httpx.MockTransport(backend))
        class Skeleton:
            provider = "custom"
            tools = []
            valid_tool_names = set()
            def _create_openai_client(self, kwargs, *, reason, shared):
                assert kwargs["max_retries"] == 0
                return kwargs["http_client"]
        self.agent = bind_primary_client(Skeleton, self.w)()
        self.c = self.agent._create_openai_client({"base_url": BASE, "api_key": KEY}, reason="agent_init", shared=True)
        self.addCleanup(self.c.close)

    def send(self):
        b = {"model": MODEL, "messages": [{"role": "system", "content": "Fixture."},
             {"role": "user", "content": self.w.prompt}]}
        self.body_change(b)
        return self.c.post(BASE + "/chat/completions", json=b, headers={"Authorization": "Bearer " + KEY})

    def result(self):
        return {"completed": True, "api_calls": 1, "final_response": self.w.marker}

    def test_one(self):
        self.assertEqual(self.send().json()["choices"][0]["message"]["content"], self.w.marker)
        result = self.w.observe_hermes(self.agent, self.result())
        self.assertEqual(result["scope"], "client observations only")
        self.assertEqual(self.seen, 1)
        self.assertRegex(result["response_sha256"], r"^[0-9a-f]{64}$")

    def test_duplicate_invalidates_receipt(self):
        self.send()
        with self.assertRaises(WitnessError): self.send()
        with self.assertRaises(WitnessError): self.w.observe_hermes(self.agent, self.result())
        self.assertEqual(self.seen, 1)

    def test_tools_not_dispatched(self):
        self.body_change = lambda b: b.update(tools=[{"type": "function"}])
        with self.assertRaises(WitnessError): self.send()
        self.assertEqual(self.seen, 0)

    def test_bad_prompt_not_dispatched(self):
        self.body_change = lambda b: b["messages"][-1].update(content="previous run")
        with self.assertRaises(WitnessError): self.send()
        self.assertEqual(self.seen, 0)

    def test_response_model(self):
        self.response_change = lambda b: b.update(model="different")
        with self.assertRaises(WitnessError): self.send()

    def test_no_hidden_wire_tool(self):
        self.response_change = lambda b: b["choices"][0]["message"].update(tool_calls=[{}])
        with self.assertRaises(WitnessError): self.send()

    def test_actual_wire_marker(self):
        self.response_change = lambda b: b["choices"][0]["message"].update(content="something else")
        with self.assertRaises(WitnessError): self.send()

    def test_http_failure(self):
        self.status = 503
        with self.assertRaises(WitnessError): self.send()

    def test_no_unobserved_final(self):
        with self.assertRaises(WitnessError): self.w.observe_hermes(self.agent, self.result())

    def test_no_disagreement_with_final(self):
        self.send()
        with self.assertRaises(WitnessError): self.w.observe_hermes(self.agent, {**self.result(), "final_response": "false"})

    def test_sdk_rebuild_denied(self):
        with self.assertRaises(WitnessError):
            self.agent._create_openai_client({"base_url": BASE, "api_key": KEY}, reason="retry", shared=True)

    def test_agency_disabled(self):
        self.send()
        with self.assertRaises(WitnessError):
            self.w.observe_hermes(SimpleNamespace(tools=["example"], valid_tool_names={"example"}), self.result())

    def test_nonfixture_key_denied(self):
        with self.assertRaises(WitnessError):
            self.agent._create_openai_client({"base_url": BASE, "api_key": "other"}, reason="agent_init", shared=True)

    def test_private_context_disallowed(self):
        self.body_change = lambda b: b["messages"].insert(0, {"role":"assistant", "content":"other task"})
        with self.assertRaises(WitnessError): self.send()
        self.assertEqual(self.seen, 0)

    def test_stream_not_misclassified(self):
        self.body_change = lambda b: b.update(stream=True)
        with self.assertRaises(WitnessError): self.send()
        self.assertEqual(self.seen, 0)


if __name__ == "__main__":
    unittest.main()
