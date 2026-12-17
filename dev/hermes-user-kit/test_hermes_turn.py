"""Executable boundary contract (class double + HTTPX MockTransport; no native inference)."""
import unittest
import httpx
from client_witness import BASE, KEY, MODEL, Witness, WitnessError
from hermes_turn import run_admitted_turn


class AgentDouble:
    effective_stream_off = True
    tools = []
    valid_tool_names = set()
    fallback_chain = []
    closed = False
    turn_count = 0

    def __init__(self, *, base_url, api_key, provider, api_mode, model, max_iterations,
                 max_tokens, run_budget_seconds, enabled_toolsets, skip_context_files, load_soul_identity,
                 skip_memory, skip_background_review, save_trajectories, quiet_mode, fallback_model,
                 credential_pool, checkpoints_enabled, session_id):
        assert base_url == BASE and api_key == KEY and provider == "custom"
        assert api_mode == "chat_completions" and model == MODEL
        assert max_iterations == 1 and max_tokens == 384 and run_budget_seconds == 120
        assert enabled_toolsets == [] and skip_context_files and not load_soul_identity
        assert skip_memory and skip_background_review and not save_trajectories and quiet_mode
        assert fallback_model == {} and credential_pool is None and not checkpoints_enabled
        assert session_id.startswith("jv-fixture-")
        self.provider, self.api_mode, self.model = provider, api_mode, model
        self._disable_streaming = self.effective_stream_off
        self._fallback_chain = self.fallback_chain
        self.client = self._create_openai_client({"base_url":base_url, "api_key":api_key},
                                                reason="agent_init", shared=True)

    def _create_openai_client(self, kwargs, *, reason, shared):
        return kwargs["http_client"]

    def close(self):
        AgentDouble.closed = True
        self.client.close()

    def run_conversation(self, user_message, conversation_history):
        AgentDouble.turn_count += 1
        assert conversation_history == []
        request_client = self._create_openai_client({"base_url": BASE, "api_key": KEY},
                                                    reason="chat_completion_request", shared=False)
        with request_client:
            res = request_client.post(BASE+"/chat/completions",
                headers={"Authorization":"Bearer "+KEY},
                json={"model":self.model, "messages":[{"role":"user", "content":user_message}]})
        return {"completed":True, "api_calls":1, "final_response":res.json()["choices"][0]["message"]["content"]}


class TestTurn(unittest.TestCase):
    def setUp(self):
        AgentDouble.closed, AgentDouble.turn_count = False, 0
        self.network_calls = 0
        def server(request):
            self.network_calls += 1
            return httpx.Response(200, json={"model":MODEL, "choices":[{"finish_reason":"stop",
                "message":{"role":"assistant", "content":self.w.marker}}]})
        self.w = Witness(httpx.MockTransport(server))

    def test_roundtrip(self):
        out = run_admitted_turn(AgentDouble, self.w)
        self.assertTrue(out["final_equals_wire"])
        self.assertEqual((self.network_calls,AgentDouble.turn_count), (1,1))
        self.assertTrue(AgentDouble.closed)

    def assert_rejected_before_turn(self, cls):
        with self.assertRaises(WitnessError): run_admitted_turn(cls, self.w)
        self.assertEqual((self.network_calls,AgentDouble.turn_count), (0,0))
        self.assertTrue(AgentDouble.closed)

    def test_refuse_stream_profile(self):
        class Streaming(AgentDouble): effective_stream_off = False
        self.assert_rejected_before_turn(Streaming)

    def test_refuse_tools(self):
        class Tools(AgentDouble): valid_tool_names = {"tool"}
        self.assert_rejected_before_turn(Tools)

    def test_refuse_fallback(self):
        class Fallback(AgentDouble): fallback_chain = [{"model":"other"}]
        self.assert_rejected_before_turn(Fallback)

    def test_denies_second_request_client(self):
        class Duplicate(AgentDouble):
            def run_conversation(self, *args, **kwargs):
                super().run_conversation(*args, **kwargs)
                self._create_openai_client({"base_url": BASE, "api_key": KEY},
                                           reason="chat_completion_request", shared=False)
        with self.assertRaises(WitnessError):
            run_admitted_turn(Duplicate, self.w)
        self.assertEqual(self.network_calls, 1)
        self.assertTrue(AgentDouble.closed)

    def test_single_use(self):
        run_admitted_turn(AgentDouble, self.w)
        with self.assertRaises(WitnessError): run_admitted_turn(AgentDouble, self.w)
        self.assertEqual((self.network_calls,AgentDouble.turn_count), (1,1))


if __name__ == "__main__":
    unittest.main()
