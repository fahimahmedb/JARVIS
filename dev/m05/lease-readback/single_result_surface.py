"""Outer boundary for one native-authenticated private test result, not a tunnel."""

from urllib.parse import parse_qsl

from private_trial_window import PrivateTrialWindow


LANDING="/jarvis-lecture-test"
LOGIN_CSP=(
    b"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
    b"connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)
RESPONSE_HEADERS=((b"cache-control",b"private, no-store, max-age=0"),
                  (b"referrer-policy",b"no-referrer"))


class SingleResultSurface:
    """Expose just the result and the stock native Basic login/logout routes.

    The caller owns a real private listener, authorized identity, read grant
    and stop/cleanup of the listener. This wrapper grants none of them.
    """
    def __init__(self, app, window):
        if not callable(app) or type(window) is not PrivateTrialWindow:
            raise ValueError("the temporary route requires an explicit bounded trial")
        self.app,self.window=app,window

    @staticmethod
    def _allowed(scope):
        if scope.get("root_path"):
            return False
        path,method=scope.get("path"),scope.get("method")
        query=scope.get("query_string",b"")
        if type(path) is not str or not path.isascii() or type(query) is not bytes:
            return False
        if scope.get("raw_path",path.encode())!=path.encode():
            return False
        if path=="/login" and method=="GET":
            if not query:
                return True
            try:
                return (len(query)<=120 and parse_qsl(query.decode("ascii"),keep_blank_values=True,
                        strict_parsing=True,errors="strict",max_num_fields=1)==[("next",LANDING)])
            except (UnicodeError, ValueError):
                return False
        return not query and ((path==LANDING and method=="GET")
                              or (method=="POST" and path in {"/auth/password-login","/auth/logout"}))

    async def __call__(self,scope,receive,send):
        if scope["type"]=="websocket":
            return await send({"type":"websocket.close","code":1008})
        if scope["type"]!="http":
            raise RuntimeError("no lifecycle forwarding from the temporary HTTP listener")
        if not self.window.active() or not self._allowed(scope):
            await send({"type":"http.response.start","status":404,"headers":list(RESPONSE_HEADERS)})
            return await send({"type":"http.response.body","body":b""})

        async def send_scoped(message):
            if message["type"]=="http.response.start":
                headers=[(k,v) for k,v in message.get("headers",[]) if k.lower() not in
                         {b"cache-control",b"referrer-policy"}]
                headers.extend(RESPONSE_HEADERS)
                if scope["path"]=="/login":
                    headers.append((b"content-security-policy",LOGIN_CSP))
                message={**message,"headers":headers}
            await send(message)
        return await self.app(scope,receive,send_scoped)
