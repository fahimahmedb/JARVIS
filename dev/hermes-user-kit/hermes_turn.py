"""One in-process native Hermes turn for an independently admitted isolated DEV fixture.

No CLI, SSH, server lifecycle, environment changes, or permission changes. The caller owns
the clean profile (model.streaming: false), synthetic state, sandbox and pinned artifacts;
it passes the pinned run_agent.AIAgent class and its one-use private transport witness.
Using a test double proves the Python contract only. This never establishes model identity
or claims full historical tool-loop parity; evidence covers a single text round-trip.
"""
from client_witness import BASE, KEY, MODEL, Witness, bind_primary_client, require


def run_admitted_turn(agent_class, witness):
    require(isinstance(witness, Witness) and witness.attempts == 0 and not witness.invalid,
            "a fresh, single-use witness is required")
    bound = bind_primary_client(agent_class, witness)
    agent = bound(
        base_url=BASE, api_key=KEY, provider="custom", api_mode="chat_completions",
        model=MODEL, max_iterations=1, max_tokens=384, run_budget_seconds=120,
        enabled_toolsets=[], skip_context_files=True, load_soul_identity=False,
        skip_memory=True, skip_background_review=True, save_trajectories=False,
        quiet_mode=True, fallback_model={}, credential_pool=None, checkpoints_enabled=False,
        session_id="jv-fixture-" + witness.marker.removeprefix("JARVIS_"),
    )
    try:
        require(getattr(agent, "tools", None) == [] and
                getattr(agent, "valid_tool_names", None) in ([], set(), ()), "unexpected tool surface")
        require(getattr(agent, "_disable_streaming", None) is True,
                "fixture profile must set model.streaming: false")
        require(getattr(agent, "_fallback_chain", None) == [] and
                getattr(agent, "provider", None) == "custom" and
                getattr(agent, "api_mode", None) == "chat_completions" and
                getattr(agent, "model", None) == MODEL, "unexpected effective route")
        result = agent.run_conversation(witness.prompt, conversation_history=[])
        return witness.observe_hermes(agent, result)
    finally:
        agent.close()
