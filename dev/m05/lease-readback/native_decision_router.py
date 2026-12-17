"""Optional adapter for the ordinary Hermes dashboard plugin api hook.

No plugin installation, consent, live ingress or authority is created here.
The owner-controlled host must supply a fresh bridge scoped to this request.
"""

from fastapi import APIRouter, HTTPException, Request

from native_browser_bridge import NativeBrowserBridge
from native_browser_response import decision_response

PLUGIN_NAME = "jarvis-private-readback"
PLUGIN_PATH = f"/api/plugins/{PLUGIN_NAME}/decision"


def make_router(open_bridge):
    """Expose one GET; the caller must explicitly supply the trusted bridge."""
    if not callable(open_bridge):
        raise ValueError("the host must supply current request authority")
    router = APIRouter()

    @router.get("/decision", include_in_schema=False)
    def read_decision(request: Request):
        with open_bridge(request) as bridge:
            if type(bridge) is not NativeBrowserBridge or bridge.cfg.path != PLUGIN_PATH:
                raise HTTPException(404, "Decision unavailable")
            return decision_response(bridge, request)

    return router
