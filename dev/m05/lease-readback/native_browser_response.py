"""Adapt one authorized decision frame to HTTP. Explicit host registration only."""

from fastapi import Request
from fastapi.responses import Response

from native_browser_bridge import BROWSER_HEADERS, NativeBrowserBridge


def decision_response(bridge: NativeBrowserBridge, request: Request) -> Response:
    """No login, grant creation, status inference, write, refresh or retry here.

    The host owns authentication middleware, private ingress and the gate shared
    with authority writers. The completed bounded frame is local acceptance;
    ASGI sending it later is not revocable and does not attest browser receipt.
    """
    frame = bridge.serve(request)
    if frame is None:
        return Response(status_code=503, headers=dict(BROWSER_HEADERS))
    return Response(content=frame.body, status_code=frame.status, headers=dict(frame.headers))
