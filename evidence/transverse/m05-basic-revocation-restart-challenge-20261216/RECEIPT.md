# Receipt — transverse Basic logout persistence restart challenge

Date: 2026-12-16  
Base: `main@e747b168e375970b2ff10c4e395107b1122ea8f5`  
Branch: `support/transverse-m05-basic-revocation-restart-challenge-20261216`  
Scope: evidence-only, source-derived challenge; no product patch, no main/ETAT update.

## Verdict

`PASS_SCOPE_SOURCE_DERIVED_BASIC_REVOCATION_RESTART_WITNESS`  
`REFINE_FINDING_BASIC_REVOCATION_REPLAY_IF_BOTH_WRITES_FAIL_WITH_STABLE_BINDING`  
`BLOCK_R02_DURABLE_BASIC_REVOCATION_CLAIM_UNDER_CONDITION`  
`PARK_RUNTIME_LOGOUT`

The M05 finding is materially plausible, but its precondition must be narrower: the `/auth/logout` route invokes both Basic `revoke_session` and `revoke_access_session`. Both map to `_revoke`; an `OSError` is caught inside that method, so the second attempt still occurs. A single failed write is therefore not sufficient if the second write succeeds.

The replay condition is: **both** writes fail before a successful atomic replacement (or a caller invokes only one revoke method), the revocation file remains absent/stale, and the signing secret plus credential binding remain stable across restart.

## Exact primary sources

Hermes source pin: `rudrakshagrwal-maker/hermes-ra@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

- Basic provider blob `5e430a38fb680b2d18b9e849af1c408bccadb51e`: key derivation and process store binding, lines 183–190; both revoke methods, 220–227; write-failure handling and local merge, 231–267; token minting, 269–281; stable secret resolution, 306–342; credential binding inputs, 371–398.
- Shared helper blob `fbdeecb7005061120c9b47d875d0d121630423ca`: process-local `_UnsavedRevocationStore` and registry, lines 81–117.
- Logout route blob `309d84f4c723cc3a838b028af668f71062c55705`: both revoke calls are attempted in the same provider loop, lines 618–640.
- Existing same-process rediscovery test blob `96dca2658b3e01905e8a2e8a4a7d7c39ae127833`: lines 283–334.
- Existing stable-secret restart test blob `677cddc661b960537796ba7ec4babde03840e5c1`: lines 23–39.
- M05 synthesis reviewed: branch `m05/logout-r02-provider-bound-revocation-20261216` @ `a467b381bbd0900aedb0d323ca71e4a6e5776995`, receipt blob `b7c908650b5a5501f9604edd2af96d1a0f8fbf53`.

## Challenge and test actually executed

The pinned route calls both provider methods. Basic `revoke_session` unsigns the refresh token and `revoke_access_session` unsigns the access token; both call the same `_revoke`. `_revoke` catches `OSError`, records the revocation only in `process_unsaved_revocations(hermes_home_key())`, and returns normally. The shared store is a module-level dictionary; a process restart resets it. With an explicitly configured stable secret and unchanged credential binding, the derived HMAC key is stable across restart.

A stdlib-only source-derived harness was executed in an isolated Python environment:

- Runtime: CPython 3.13.5, Linux 6.18.64 x86_64, PID 317.
- Ten assertions passed.
- Both writes fail: access and refresh are denied in-process, but accepted after process-store reset with the same derived key and no persisted revocation file.
- Counterexample/control: first write fails and second succeeds; after restart, both access and refresh remain denied because the revocation file contains the session ID.

The test uses the source-derived method/control flow and real local temporary files, but it does **not** import the full Hermes package, inject a real disk-full/read-only fault, or execute the production route/provider.

## Existing-test coverage gap

- `test_forced_discover_plugins_preserves_unsaved_logout_after_write_failure` exercises forced plugin rediscovery in the same process and does not set a stable `HERMES_DASHBOARD_BASIC_AUTH_SECRET`; the fallback key is process-scoped. It does not prove behavior after a process restart with a stable signing key.
- `test_logout_ends_the_login_and_its_renewals_in_this_and_a_restarted_process` uses a stable secret and a restart, but only after successful persistence. It does not combine stable key + failed persistence + restart.

## Required next step for M05 owner

Add a maintained regression for the exact combined condition: stable secret and unchanged credential binding; both route-level Basic revocation writes fail; restart/recreate the provider with a fresh process store; assert both old access and refresh tokens remain rejected. Keep the positive control where at least one write succeeds. M05 retains ownership of provider code, interface contract, integration and qualification.

## Boundaries

No Hermes/JARVIS product code, M05 branch, PR, main, ETAT, permission, STOP, service, runtime, Oracle, Quant-Trade, real provider configuration, token, IdP, network, installation, deployment, cost or activation was changed or accessed. No full package test, live logout, or native iPhone qualification is claimed. This is not a formal PR approval and does not authorize runtime testing.
