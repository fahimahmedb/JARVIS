from __future__ import annotations
import sys, types, unittest
from urllib.parse import urlsplit

# Minimal import seams for the exact Hermes source functions below.
hermes_cli = types.ModuleType("hermes_cli")
hermes_cli.__path__ = []
dashboard_auth = types.ModuleType("hermes_cli.dashboard_auth")
dashboard_auth.__path__ = []
prefix = types.ModuleType("hermes_cli.dashboard_auth.prefix")
prefix.resolve_public_url = lambda state: getattr(state, "listener_public_url", "")
web_server = types.ModuleType("hermes_cli.web_server")
def _is_accepted_host(host, bound_host, trusted_public_hosts, loopback_companion):
    return host.lower() == bound_host.lower() or host.lower() in trusted_public_hosts
web_server._is_accepted_host = _is_accepted_host
sys.modules.update({
    "hermes_cli": hermes_cli,
    "hermes_cli.dashboard_auth": dashboard_auth,
    "hermes_cli.dashboard_auth.prefix": prefix,
    "hermes_cli.web_server": web_server,
})

class Request: pass
class Response: pass
class JSONResponse:
    def __init__(self, *, status_code, content):
        self.status_code = status_code
        self.content = content

# Exact source fragment: hermes_cli/dashboard_auth/request_utils.py @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64

def _http_origin(value: str) -> tuple[str, str, int] | None:
    if not value or any(ord(c) <= 32 or ord(c) >= 127 or c in "\\,?#%" for c in value):
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username is not None or parsed.password is not None or parsed.path
                or parsed.netloc.endswith(":")):
            return None
        port = parsed.port
        effective_port = port if port is not None else (443 if parsed.scheme == "https" else 80)
        return parsed.scheme, parsed.hostname, effective_port
    except ValueError:
        return None

def cookie_origin_is_allowed(request: Request) -> bool:
    from hermes_cli.dashboard_auth.prefix import resolve_public_url
    from hermes_cli.web_server import _is_accepted_host
    bound_host = getattr(request.app.state, "bound_host", None)
    if bound_host and not _is_accepted_host(
        request.headers.get("host", ""), bound_host,
        getattr(request.app.state, "trusted_public_hosts", frozenset()),
        bool(getattr(request.app.state, "loopback_companion", None)),
    ):
        return False
    origins = request.headers.getlist("origin")
    fetch_sites = request.headers.getlist("sec-fetch-site")
    if not origins:
        return fetch_sites in ([], ["none"])
    origin = _http_origin(origins[0]) if len(origins) == 1 else None
    if origin is None:
        return False
    if fetch_sites:
        return fetch_sites == ["same-origin"]
    target = urlsplit(resolve_public_url(request.app.state) or str(request.url))
    return origin == _http_origin(f"{target.scheme}://{target.netloc}")

# Exact source fragment: hermes_cli/dashboard_auth/middleware.py @ pinned Hermes commit
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
_OTHER_PAGE_REFUSED_READS = frozenset({"/api/git/review/list", "/api/git/review/diff", "/api/git/review/rev-parse"})
_OTHER_PAGE_WRITE_DETAIL = "Cookie-authenticated writes must come from this dashboard's own page."
_CROSS_ORIGIN_WRITE_DETAIL = "Cookie-authenticated writes must come from the Webapp's own origin."
_OTHER_PAGE_FETCH_SITES = frozenset({"same-site", "cross-site"})

def _browser_says_other_page(request: Request) -> bool:
    return any(value.strip().lower() in _OTHER_PAGE_FETCH_SITES
               for value in request.headers.getlist("sec-fetch-site"))

def _cookie_write_refusal(
        request: Request, *, own_origin: bool, other_page: bool, has_cookies: bool) -> Response | None:
    if not has_cookies:
        return None
    if request.method in _SAFE_METHODS:
        if request.url.path in _OTHER_PAGE_REFUSED_READS and _browser_says_other_page(request):
            return JSONResponse(status_code=403, content={"detail": _OTHER_PAGE_WRITE_DETAIL})
        return None
    if own_origin and not cookie_origin_is_allowed(request):
        return JSONResponse(status_code=403, content={"detail": _CROSS_ORIGIN_WRITE_DETAIL})
    if other_page:
        return JSONResponse(status_code=403, content={"detail": _OTHER_PAGE_WRITE_DETAIL})
    return None

class Headers:
    def __init__(self, values): self.values = values
    def getlist(self, key):
        value = self.values.get(key.lower(), [])
        return value if isinstance(value, list) else ([value] if value else [])
    def get(self, key, default=""):
        values = self.getlist(key)
        return values[0] if values else default

class Obj: pass
class URL:
    def __init__(self, path): self.path = path
    def __str__(self): return "https://dash.example.com" + self.path

def make_request(surface, values, path="/auth/logout", bound_host=None, public_url="https://dash.example.com"):
    req = Request()
    req.method = "POST"
    req.url = URL(path)
    req.headers = Headers({k.lower():v for k,v in values.items()})
    req.app = Obj(); req.app.state = Obj()
    req.app.state.bound_host = bound_host
    req.app.state.trusted_public_hosts = frozenset()
    req.app.state.loopback_companion = None
    req.app.state.listener_public_url = public_url
    # Pinned SurfacePolicy values: webapp=True; dashboard=False.
    own_origin = surface == "webapp"
    other_page = (not own_origin) and _browser_says_other_page(req)
    return req, own_origin, other_page

def result(surface, values, **kwargs):
    req, own_origin, other_page = make_request(surface, values, **kwargs)
    return _cookie_write_refusal(req, own_origin=own_origin, other_page=other_page, has_cookies=True)

class LogoutOriginGuardSourceSliceTests(unittest.TestCase):
    def assertAllowed(self, response): self.assertIsNone(response)
    def assertRefused(self, response): self.assertEqual(response.status_code, 403)

    def test_webapp_same_origin_browser_write_allowed(self):
        self.assertAllowed(result("webapp", {"host":"dash.example.com", "origin":"https://dash.example.com", "sec-fetch-site":"same-origin"}, bound_host="dash.example.com"))

    def test_webapp_same_site_sibling_refused(self):
        self.assertRefused(result("webapp", {"host":"dash.example.com", "origin":"https://blog.example.com", "sec-fetch-site":"same-site"}, bound_host="dash.example.com"))

    def test_webapp_cross_site_refused(self):
        self.assertRefused(result("webapp", {"host":"dash.example.com", "origin":"https://evil.example", "sec-fetch-site":"cross-site"}, bound_host="dash.example.com"))

    def test_webapp_native_client_without_origin_and_fetch_site_none_allowed(self):
        self.assertAllowed(result("webapp", {"host":"dash.example.com", "sec-fetch-site":"none"}, bound_host="dash.example.com"))

    def test_webapp_without_fetch_metadata_falls_back_to_public_origin(self):
        self.assertAllowed(result("webapp", {"host":"dash.example.com", "origin":"https://dash.example.com"}, bound_host="dash.example.com"))
        self.assertRefused(result("webapp", {"host":"dash.example.com", "origin":"https://blog.example.com"}, bound_host="dash.example.com"))

    def test_webapp_malformed_or_duplicate_origin_refused(self):
        self.assertRefused(result("webapp", {"origin":"null", "sec-fetch-site":"same-origin"}))
        self.assertRefused(result("webapp", {"origin":["https://dash.example.com","https://dash.example.com"], "sec-fetch-site":"same-origin"}))

    def test_webapp_unaccepted_host_refused(self):
        self.assertRefused(result("webapp", {"host":"evil.example", "origin":"https://dash.example.com", "sec-fetch-site":"same-origin"}, bound_host="dash.example.com"))

    def test_dashboard_same_origin_browser_write_allowed(self):
        self.assertAllowed(result("dashboard", {"origin":"https://dash.example.com", "sec-fetch-site":"same-origin"}))

    def test_dashboard_same_site_sibling_refused(self):
        self.assertRefused(result("dashboard", {"origin":"https://blog.example.com", "sec-fetch-site":"same-site"}))

    def test_dashboard_cross_site_refused(self):
        self.assertRefused(result("dashboard", {"origin":"https://evil.example", "sec-fetch-site":"cross-site"}))

    def test_dashboard_plain_http_proxy_without_fetch_metadata_allowed(self):
        self.assertAllowed(result("dashboard", {"origin":"http://dash.lan"}, public_url="http://dash.lan"))

    def test_dashboard_without_fetch_metadata_does_not_compare_other_origin(self):
        # Observed source behavior; whether this broader no-Fetch-Metadata admission is intended remains UNKNOWN.
        self.assertAllowed(result("dashboard", {"origin":"https://blog.example.com"}))

    def test_no_session_cookie_skips_cookie_write_refusal(self):
        req, own_origin, other_page = make_request("dashboard", {"origin":"https://evil.example", "sec-fetch-site":"cross-site"})
        self.assertIsNone(_cookie_write_refusal(req, own_origin=own_origin, other_page=other_page, has_cookies=False))

if __name__ == "__main__": unittest.main(verbosity=2)
