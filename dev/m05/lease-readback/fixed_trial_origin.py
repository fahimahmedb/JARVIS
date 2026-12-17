"""Limit the one-result route to the configured direct TLS authority."""
import re


class FixedTrialOrigin:
    def __init__(self, app, host, https_port=443):
        if (type(host) is not str or len(host)>253 or not host.endswith(".ts.net")
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?",p) for p in host.split("."))
            or type(https_port) is not int or not 1<=https_port<=65535):
            raise ValueError("canonical trial TLS authority required")
        self.app=app
        self.authorities={f"{host}:{https_port}".encode()}
        if https_port==443:
            self.authorities.add(host.encode())

    async def __call__(self, scope, receive, send):
        if scope["type"]=="http":
            headers=scope.get("headers",())
            hosts=[v for k,v in headers if k.lower()==b"host"]
            if (scope.get("scheme")!="https" or len(hosts)!=1 or hosts[0] not in self.authorities
                or any(k.lower()==b"forwarded" or k.lower().startswith(b"x-forwarded-") for k,v in headers)):
                await send({"type":"http.response.start","status":421,"headers":[
                    (b"cache-control",b"private, no-store, max-age=0"),(b"content-length",b"0")]})
                return await send({"type":"http.response.body","body":b""})
        return await self.app(scope,receive,send)
