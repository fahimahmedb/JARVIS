# M05 consumption — Basic logout persistence restart challenge

Date: 2026-12-16  
Evidence branch: `dev/m05-independent-source-tests-20261216` (evidence-only; based on main `59d1374049d7d75dd9a47b2b3e3420bbeb46b508`)  
Verdict: `NO_CHANGE_REQUIRED_TO_VIEW_WIRING` / `BLOCK_R02_DURABLE_BASIC_REVOCATION_CLAIM_UNDER_CONDITION` / `PARK_RUNTIME_LOGOUT`.

## Transverse evidence consumed without replay

- Source challenge branch: `support/transverse-m05-basic-revocation-restart-challenge-20261216` @ `1b861a8c3c9878ccb99d3226479de24d760bceca`.
- Receipt blob: `77e6f591752a8ed5f6306dea50f7cca52dfb5fac`.
- Source-derived reproducer blob: `7b07671a41679be1ca578ad370a843be71593444`.
- Pinned source repository in that receipt: `rudrakshagrwal-maker/hermes-ra@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

The challenge narrows the persistence finding: the logout route attempts both Basic `revoke_session` and `revoke_access_session`; both call `_revoke`. One failed write is insufficient when the second write succeeds. Replay after restart requires both writes to fail before atomic replacement (or a caller invoking only one revoke method), an absent/stale revocation file, and stable signing secret plus unchanged credential binding across restart. The Transverse source-derived harness already tested the two-fail case and the one-fail/one-success counterexample (10 assertions); this M05 consumption did not rerun it.

## M05 consumer decision

The existing M05 candidate view `dev/m05-connectivity-hint-20261216` @ `7e2d73124d8aad465b837b07a46de1e8cb9fe6b3`, blob `79d24a044cc6791640375236f1c10d30be5fd625`, only POSTs `/auth/logout` and suspends the reader; it does not claim remote revocation succeeded. The new Basic finding does not provide a structured result to that client. No view wiring or copy change is justified until the backend returns an auditable `failed/pending/succeeded` outcome while preserving local logout and cookie clearing.

## Limits

This is consumption of an existing Transverse receipt, not a new provider test or runtime qualification. No Hermes/JARVIS code, view, route, auth state, token, IdP, network, browser, iPhone, service, runtime, permission, STOP, cost, Oracle, Quant, installation, deployment, or activation changed. Existing R02 and C2 boundaries remain unchanged.
