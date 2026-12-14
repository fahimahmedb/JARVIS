"""Optional caller-side bridge for the pinned Hermes non-streaming dispatcher.

The existing caller owns the dispatcher, client factory, admission, endpoint,
watchdog, close and exchange provenance. The bridge adds no dispatch, client,
transport or retry. It returns the original result and an optional observation
for the scoped evaluator, never a new authority or execution verdict.
"""
from contextlib import ExitStack
from exchange_capture import observe_one_http_exchange


def dispatch_with_observation(dispatch, agent, api_kwargs, *, make_client,
                              endpoint, dedicated=False, feedback_identity=None):
    observation = None
    factory_calls = 0
    with ExitStack() as stack:
        def observed_make(*args, **kwargs):
            nonlocal observation, factory_calls
            factory_calls += 1
            # Preserve the caller's factory invocation and exception semantics.
            client = make_client(*args, **kwargs)
            if (factory_calls == 1 and dedicated is True
                    and args == ("chat_completion_request",) and not kwargs):
                try:
                    http_client = getattr(client, "_client", None)
                except Exception:
                    http_client = None
                observation = stack.enter_context(observe_one_http_exchange(
                    http_client, endpoint=endpoint, dedicated=True,
                    feedback_identity=feedback_identity))
            return client

        result = dispatch(agent, api_kwargs, make_client=observed_make)
    # No observation from a different branch, factory or extra client.
    capture = observation.take() if observation is not None else None
    if factory_calls != 1 or capture is None:
        capture = {"status": "UNKNOWN", "reason": "NATIVE_REQUEST_CLIENT_UNBOUND"}
    return result, capture
