"""Fixture-only Hermes native entry contract. No launcher or changes to permissions.

Call it in a fresh isolated fixture process holding no user data, with model.streaming false
and no plugins, credentials, or external tools. Registry access uses the normal pinned
Hermes APIs and does not override account or runtime policies. No production enrollment.
"""
from copy import deepcopy
from threading import RLock
import httpx

from client_witness import BASE, KEY, MODEL, require
from tool_witness import NAME, SCHEMA, TOOLSET, ToolTurnWitness, validate_tool_schema


class _TransportView(httpx.BaseTransport):
    def __init__(self, witness):
        self.witness = witness

    def handle_request(self, request):
        return self.witness.handle_request(request)

    def close(self):
        # The fixture process owns the witness; Hermes closes each request-local SDK.
        pass


def _bind(agent_class, witness):
    phase_lock = RLock()
    counts = {"agent_init": 0, "chat_completion_request": 0}

    class FixtureAgent(agent_class):
        def _create_openai_client(self, kwargs, *, reason, shared):
            require(getattr(self, "provider", None) == "custom"
                    and (reason, shared) in (("agent_init", True), ("chat_completion_request", False))
                    and str(kwargs.get("base_url", "")).rstrip("/") == BASE
                    and kwargs.get("api_key") == KEY and "http_client" not in kwargs,
                    "invalid client phase or route")
            with phase_lock:
                if reason == "agent_init":
                    require(counts[reason] == 0, "second primary client denied")
                else:
                    require(counts["agent_init"] == 1 and counts[reason] < 2
                            and counts[reason] <= witness.attempts and witness.state in ("start", "handled"),
                            "request SDK opened outside a valid wire step")
                counts[reason] += 1
            client = httpx.Client(transport=_TransportView(witness), trust_env=False, follow_redirects=False,
                                  timeout=httpx.Timeout(120, connect=5))
            headers = dict(kwargs.get("default_headers") or {})
            headers["Accept-Encoding"] = "identity"
            try:
                return super()._create_openai_client(
                    {**kwargs, "http_client": client, "max_retries": 0, "default_headers": headers},
                    reason=reason, shared=shared)
            except BaseException:
                client.close()
                raise

    return FixtureAgent


def run_tool_fixture(agent_class, registry, witness):
    require(type(witness) is ToolTurnWitness and witness.attempts == 0 and witness.state == "start",
            "expected one clean, unopened fixture")
    require(registry.get_entry(NAME) is None and not registry.get_tool_names_for_toolset(TOOLSET),
            "fixture process already uses the reserved tool name/set; do not override")
    handler = witness.lookup
    registry.register(NAME, TOOLSET, deepcopy(SCHEMA), handler, max_result_size_chars=2000)
    agent = None
    try:
        require(getattr(registry.get_entry(NAME), "handler", None) is handler,
                "registration disallowed by runtime")
        bound = _bind(agent_class, witness)
        agent = bound(base_url=BASE, api_key=KEY, provider="custom", api_mode="chat_completions",
                      model=MODEL, max_iterations=2, max_tokens=192, run_budget_seconds=240,
                      enabled_toolsets=[TOOLSET], skip_context_files=True, load_soul_identity=False,
                      skip_memory=True, skip_background_review=True, save_trajectories=False,
                      quiet_mode=True, fallback_model={}, credential_pool=None, checkpoints_enabled=False,
                      session_id="jv-tool-fixture-" + witness.fixture["sha256"][:24])
        validate_tool_schema(agent.tools)
        require(agent.valid_tool_names == {NAME} and agent._disable_streaming is True and
                agent._fallback_chain == [] and agent.provider == "custom" and
                agent.api_mode == "chat_completions" and agent.model == MODEL, "unexpected effective route/surface")
        output = agent.run_conversation(witness.prompt, conversation_history=[])
        return witness.observe(output)
    finally:
        try:
            if agent is not None:
                agent.close()
        finally:
            try:
                if getattr(registry.get_entry(NAME), "handler", None) is handler:
                    registry.deregister(NAME)
            finally:
                witness.close()
