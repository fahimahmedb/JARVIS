# M05 — R02 logout provider binding and OIDC revocation outcome

Date: 2026-12-16  
Verdict: `FINDING_CROSS_PROVIDER_LOGOUT_TOKEN_FANOUT_IF_MULTI_PROVIDER_CONFIGURED` / `FINDING_OIDC_REVOCATION_NON2XX_STATUS_IGNORED` / `FINDING_BASIC_REVOCATION_PROCESS_LOCAL_FALLBACK_IF_STABLE_SECRET_AND_WRITE_FAILURE` / `UNKNOWN_ACTIVE_PROVIDER_SET` / `UNKNOWN_BASIC_SECRET_MODE` / `BLOCK_PROVIDER_SCOPE_CONFIDENTIALITY_GUARANTEE` / `BLOCK_R02_EFFECTIVE_REMOTE_REVOCATION_CLAIM` / `BLOCK_R02_DURABLE_BASIC_REVOCATION_CLAIM` / `PARK_RUNTIME_LOGOUT`.

## Identity and scope

- Evidence-only branch: `m05/logout-r02-provider-bound-revocation-20261216`.
- Base: current JARVIS main observed at `4fbbea2cc2ca43ab8af93a67d1c401add810330d`.
- M05 functional contract: `docs/lot-09/05_M05_IPHONE_CONTRAT.md`, blob `b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d`, requirement R02.
- Prior M05 logout receipt: branch `m05/logout-revocation-semantics-20261216` @ `3f2fbaa9c6b7a441d1fc2a8dcc1ee640b1b49a66`, receipt blob `f2b0b49f0df3db49d8c2f831b40c23b348422108`.
- Hermes source pin: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Exact source blobs: routes `309d84f4c723cc3a838b028af668f71062c55705`; SelfHosted OIDC provider `20102c313721a5127245a24c132fae0ea9341e88`; provider base contract `c976323d003411f00ce95d2be9e392a94c80565d`; registry `082f3731e315bc20f5331aec175af8bac34d17c5`; cookies `4e3bfee0f5e090f0f502ac2e079e9f633a1a6a5e`; middleware `d3178caf4a6073211e63bbca012712f6702227f9`.

## Reused independent evidence

- Transverse provider-fanout receipt blob `59e9b998d9a1cc14879b289dd3557dee2c439f43`, branch `support/transverse-m05-logout-token-provider-fanout-20261216`.
- Transverse OIDC HTTP-status receipt blob `0c5bfad4a7426c2582c156960c4fc69e0ba5b1a6`, branch `support/transverse-m05-oidc-revocation-http-status-20261216`.
- These are targeted source reviews and a synthetic HTTP mock challenge, not a formal GitHub approval, live provider test, or evidence that the actual M05 provider set contains multiple providers.

## Source-derived facts

1. `auth_logout` reads access/refresh cookies and iterates `list_providers()` (all registered providers), passing the same refresh token to each provider's `revoke_session` and the same access token to each `revoke_access_session`. The route then forgets the local refresh cache, audits logout, redirects, and clears cookies.
2. The cookie-logout path in the pinned middleware returns to the route before verified-session processing. Therefore `request.state.session` is not guaranteed on this path; the route's later `sess.provider` lookup does not establish a provider binding for cookie logout.
3. `hermes_session_provider` is explicitly documented as a **non-secret routing hint**. The cookie helper stores/reads the provider name; no integrity binding between that hint and the refresh token is established by the inspected source. The logout route does not read this hint.
4. The registry exposes `get_provider(name)`, `list_providers()` (all providers), and `list_session_providers()`. The logout route currently uses the all-provider list.
5. `SelfHostedOIDCProvider.revoke_session` posts the refresh token to the discovered revocation endpoint but discards the returned HTTP response. It catches Python exceptions and returns `None`; HTTP 503/302 responses do not raise by default in HTTPX.
6. The base provider contract says `revoke_session` is best-effort and must not raise. Its default `revoke_access_session` is a no-op. The OIDC implementation's session construction stores an ID token in `Session.access_token`; no remote access-token revocation is demonstrated by the inspected method.

## Findings and limits

- **Conditional confidentiality finding:** if Basic and SelfHostedOIDC are both registered and the user session belongs to Basic, the same refresh token is sent to the OIDC revocation endpoint. This is a source-level counterexample to provider-scoped token handling; it does not prove that multiple providers are configured in the actual pilot.
- **OIDC outcome finding:** a non-2xx response such as HTTP 503 or 302 can be treated as a completed method call because the response status is ignored. The reused Transverse synthetic test reports HTTPX 0.28.1 / CPython 3.13.5, one mocked POST, method result `None` for both 503 and 302; no real network or credential was used.
- `UNKNOWN_ACTIVE_PROVIDER_SET`: no current runtime/configuration inspection was performed or admitted. No actual token disclosure, failed IdP revocation, or production incident is asserted.
- R02 requires effective expiration/revocation and no resurrection of a revoked session after restoration. The inspected source cannot support a claim of effective remote revocation when the provider is not reliably identified or when a non-2xx response is ignored.

## M05 decision

- Do not fan out refresh/access tokens to every registered provider.
- Use a provider identity bound to the session by a verified session or a trusted server-side / integrity-protected association. The plain non-secret routing hint alone is not sufficient evidence of that binding.
- If no trusted binding is available on cookie logout, complete local logout and cookie clearing, but record remote revocation as `unknown/pending`; do not send the token to all providers and do not claim remote revocation succeeded.
- Make the provider revocation outcome observable and classify HTTP non-2xx as failure while keeping local logout non-blocking. The provider interface impact must be checked across implementations before changing its return contract; do not violate the current no-raise contract by assumption.
- Do not claim remote access-token revocation for SelfHostedOIDC from the default no-op method.

## Execution and exclusions

- No new test was executed by M05 in this batch; the Transverse HTTP mock result is reused, not replayed.
- Source readback was performed against the exact pinned commit and blob identities above.
- No Hermes/JARVIS product code, runtime, browser, iPhone, provider configuration, real token, real IdP, network, service, Oracle, Quant-Trade, permission, STOP, cost, installation, deployment, or activation was changed or accessed.
- No PR, merge, or main/ETAT update was made. This receipt is evidence-only and does not qualify R02 or native iPhone behavior.

## Provider interface matrix and additional persistence challenge

Exact provider implementation blobs at the same Hermes pin:

| Provider | `revoke_session` behavior | `revoke_access_session` behavior | Result contract |
|---|---|---|---|
| Basic | Local session-ID revocation persisted to the revocation file; on `OSError`, keeps an in-process unsaved entry | Overrides and locally revokes access-token session ID | Both return `None` |
| SelfHostedOIDC | Remote RFC 7009 POST; response status ignored | Inherits base no-op | Returns `None` |
| Nous | No token-endpoint revocation grant; no-op | Inherits base no-op | Returns `None` |
| Drain | No-op | Inherits base no-op | Returns `None` |
| SessionToken | Stateless credential; comment says revocation is credential rotation/redeployment | Inherits base no-op | Returns `None` |

- Basic implementation blob `5e430a38fb680b2d18b9e849af1c408bccadb51e`.
- SelfHostedOIDC implementation blob `20102c313721a5127245a24c132fae0ea9341e88`.
- Nous implementation blob `fccddb0f279d80cbe32b98adf3f9d2ed73bbcac8`.
- Drain implementation blob `3e0cb6638d08ffb7b934c970de6e293f08bc8efe`.
- SessionToken implementation blob `f87bc1e295faad3f9a55a20cb1e9b7606620dac4`.
- Shared provider helpers blob `fbdeecb7005061120c9b47d875d0d121630423ca`.

### Conditional Basic persistence finding

The Basic provider derives its token-signing key from the configured secret and a stable credential binding. When a stable `HERMES_DASHBOARD_BASIC_AUTH_SECRET` / `dashboard.basic_auth.secret` is configured, the same signed session token can remain verifiable across process restarts.

If the revocation-file write raises `OSError`, `BasicAuthProvider._revoke` stores the revocation in `process_unsaved_revocations(hermes_home_key())`. That store is a module-level, in-process dictionary in `plugins/dashboard_auth/_shared.py`; it is not persisted. `_load_revoked` merges this store into memory but does not write it to disk. A process restart clears that unsaved entry. If the stable signing secret remains configured and the revocation file was never successfully written, the old signed token can be accepted again until its token expiry.

The existing test `test_forced_discover_plugins_preserves_unsaved_logout_after_write_failure` (test blob `96dca2658b3e01905e8a2e8a4a7d7c39ae127833`) exercises provider rediscovery within the same process and verifies a later successful write flushes the entry. It does not exercise a process restart between failed and successful persistence. This is a source-derived conditional counterexample, not an executed restart test or observed runtime incident.

- Basic `_resolve_secret` blob `5e430a38fb680b2d18b9e849af1c408bccadb51e`: configured secret gives a stable key; when unset or rejected as unexpanded shell text, the fallback is random per process and sessions do not survive restart. Therefore the finding is conditional on stable-secret mode.
- Shared helper `process_unsaved_revocations` blob `fbdeecb7005061120c9b47d875d0d121630423ca`: the unsaved store is held in `_PROCESS_UNSAVED_REVOCATIONS`, a process-local module dictionary.
- Active Basic secret mode and revocation-file writeability are unknown; neither was inspected in a live installation.

### Contract impact

All provider implementations currently expose `revoke_session(...) -> None`; the base contract says best-effort and must not raise. Only Basic overrides `revoke_access_session`; the base implementation is a no-op. A truthful caller-visible revocation result therefore requires an explicit protocol decision and coordinated updates/tests across these implementations, not merely an HTTPX status check in SelfHostedOIDC.

## Next action

Prepare a DEV-only correction/test candidate only after establishing a trusted provider-to-session binding and mapping the revocation-result contract across all provider implementations. Until then, keep `BLOCK_PROVIDER_SCOPE_CONFIDENTIALITY_GUARANTEE` and `BLOCK_R02_EFFECTIVE_REMOTE_REVOCATION_CLAIM`; runtime logout and real IdP qualification remain parked.
