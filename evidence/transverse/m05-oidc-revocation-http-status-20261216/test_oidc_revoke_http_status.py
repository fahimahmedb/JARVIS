import io
import logging
import httpx
from unittest.mock import patch

ENDPOINT = "https://idp.invalid/revoke"
JSON_HEADERS = {"Accept": "application/json"}
_TOKEN_ENDPOINT_TIMEOUT_SEC = 5.0
class ProviderError(Exception):
    pass

logger = logging.getLogger("source-fragment-revoke")
logger.setLevel(logging.DEBUG)

class FakeSelfHostedOIDCProvider:
    _client_id = "synthetic-client"

    def _get_discovery(self):
        return {"revocation_endpoint": ENDPOINT}

    def _token_endpoint_auth(self, disco):
        return {}, {}

    # Exact method body from plugins/dashboard_auth/self_hosted/__init__.py
    # at commit 750c82d8c6ea29fe0d431cd71d4baef86692eb64, blob
    # 20102c313721a5127245a24c132fae0ea9341e88.
    def revoke_session(self, *, refresh_token: str) -> None:
        if not refresh_token:
            return
        try:
            disco = self._get_discovery()
        except ProviderError:
            return
        endpoint = str(disco.get("revocation_endpoint") or "").strip()
        if not endpoint:
            return
        extra_data, extra_headers = self._token_endpoint_auth(disco)
        data = {"token": refresh_token, "token_type_hint": "refresh_token", "client_id": self._client_id, **extra_data}
        try:
            httpx.post(endpoint, data=data, headers={**JSON_HEADERS, **extra_headers}, timeout=_TOKEN_ENDPOINT_TIMEOUT_SEC)
        except Exception as exc:
            logger.debug("self-hosted OIDC: revoke failed (ignored): %s", exc)
        return

provider = FakeSelfHostedOIDCProvider()
print("PYTHON", __import__("sys").version.split()[0], "HTTPX", httpx.__version__)
for status in (503, 302):
    response = httpx.Response(status, request=httpx.Request("POST", ENDPOINT))
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    logger.addHandler(handler)
    try:
        with patch.object(httpx, "post", return_value=response) as post:
            result = provider.revoke_session(refresh_token="SYNTHETIC_REFRESH_TOKEN")
            assert post.call_count == 1
            assert result is None
            assert stream.getvalue() == ""
            print("HTTP_STATUS", status, "IS_ERROR", response.is_error, "METHOD_RETURN", repr(result), "POST_CALLS", post.call_count, "LOGGED", bool(stream.getvalue()))
            if status == 503:
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError:
                    print("RAISE_FOR_STATUS_503=WOULD_RAISE")
    finally:
        logger.removeHandler(handler)
print("PASS_OIDC_REVOCATION_NON2XX_STATUS_IGNORED")
