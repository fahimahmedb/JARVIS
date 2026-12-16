# M05 — logout cross-origin guard source-slice execution

Date: 2026-12-16  
Evidence branch: `dev/m05-independent-source-tests-20261216` (evidence-only; based on main `59d1374049d7d75dd9a47b2b3e3420bbeb46b508`)  
Verdict: `PASS_SCOPE_M05_LOGOUT_CROSS_ORIGIN_SOURCE_SLICE_13_13` / `NOT_RUNTIME_QUALIFICATION`.

## Exact pinned sources

Hermes repository: `NousResearch/hermes-agent` at `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

- `hermes_cli/web_server_surface.py`: blob `9d16817952d0e4e95a19bdcda94690bb17d2fabe`; policy values `webapp.own_origin_cookie_writes=true`, `dashboard=false`.
- `hermes_cli/dashboard_auth/middleware.py`: blob `d3178caf4a6073211e63bbca012712f6702227f9`; `/auth/logout` uses `_cookie_write_refusal` when required by policy or Fetch Metadata.
- `hermes_cli/dashboard_auth/request_utils.py`: blob `aa4085c9b64efb56fbdd04c62e28f38c44e7995c`; Host/Origin/Fetch Metadata helper.
- Existing upstream test file: `tests/hermes_cli/test_dashboard_auth_middleware.py`, blob `baad9f5bca4efa8252134f48630c9665836f5253`, relevant tests at lines 260–326. Those upstream tests were read, not executed here.

## Test actually executed

Executed harness: original blob `02e7cb3eaef4c8b860f88c338111645c5c776bb4`, SHA-256 `944d1d37b53de2dd72c56273d2e4dd16a52a4f89fc7a4ae1945019dbb20dbb4c`. After execution, only a comment was corrected to avoid asserting that the broader no-Fetch-Metadata admission is intentional. Published harness: blob `7b2cff830d22cda59d3d9fda07d5546b2d043e7f`, SHA-256 `48682de28821c49c135365d06467a0594ddb9f3c92484cebef39b2e177ebd027`; executable statements are unchanged and the test was not rerun.

Runtime: CPython 3.13.5, Linux 6.18.64 x86_64. Command:
`PYTHONDONTWRITEBYTECODE=1 python3 -I -B test_m05_logout_origin_guard.py`

Result: 13/13 PASS (0.002 s). The harness executes exact source bodies for `_http_origin`, `cookie_origin_is_allowed`, `_browser_says_other_page`, and `_cookie_write_refusal`. The test set covers Webapp same-origin acceptance, same-site/cross-site rejection, native `Sec-Fetch-Site: none`, public-origin fallback, malformed/duplicate Origin, host rejection, Dashboard same-origin acceptance, same-site/cross-site rejection, and no-cookie bypass.

## Challenge / known compatibility boundary

A counterexample was tested deliberately: with Dashboard policy (`own_origin_cookie_writes=false`) and no Fetch Metadata, a different Origin is not compared by `_cookie_write_refusal`; the request is admitted. The existing upstream proxy test establishes admission for a same-origin plain-HTTP Host-rewriting proxy, but does not test a different Origin without Fetch Metadata. Whether that broader admission is intended remains UNKNOWN; do not treat it as a strict same-origin guarantee or generalize the tested same-site/cross-site rejection to that case.

## Scope and limits

This is a source-slice test, not the upstream pytest suite or full FastAPI middleware integration. `resolve_public_url` and `_is_accepted_host` are import seams; the Host seam is a synthetic exact-host allow/reject stub. The harness uses the pinned policy values but does not instantiate the full Hermes app. No browser, Safari, iPhone, actual HTTP request, network, IdP, credential, service, runtime, or deployed configuration was used. Effective surface policy and actual browser headers remain UNKNOWN. No code, route, policy, permission, STOP, cost, service, or activation changed.
