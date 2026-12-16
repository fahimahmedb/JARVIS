# Extraits et repères sources

Source upstream : [NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64](https://github.com/NousResearch/hermes-agent/tree/750c82d8c6ea29fe0d431cd71d4baef86692eb64).

- [routes.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/hermes_cli/dashboard_auth/routes.py) — `auth_logout`, lines 618–640: loops over `list_providers()`, passes the same access/refresh tokens to each, and only later reads `sess.provider` for audit.
- [registry.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/hermes_cli/dashboard_auth/registry.py) — `list_providers()` returns all registered providers; `list_session_providers()` is a distinct filtered view.
- [cookies.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/hermes_cli/dashboard_auth/cookies.py) — module contract says `hermes_session_provider` is a non-secret routing hint so an RT is not handed to the wrong provider; `read_session_provider()` exists.
- [Self-hosted OIDC provider](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/plugins/dashboard_auth/self_hosted/__init__.py) — `revoke_session()` sends `refresh_token` as `data["token"]` to the discovered OIDC revocation endpoint.
- [Basic provider](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/plugins/dashboard_auth/basic/__init__.py) — registration requires username + password/hash, independently of Self-hosted OIDC registration.
- [Webapp Authentication docs](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/apps/docs/content/en/user-guide/features/webapp-auth.md) — documents bundled providers and multi-account/self-hosted OIDC support.
