# R07 — Hermes tool-worker / M03 SQLite lease-callback affinity challenge

**Disposition:** `PASS_SCOPE_SOURCE_TRACE_HERMES_WORKER_TO_SYNC_M06_HANDLER` / `PASS_SCOPE_REPRODUCED_SQLITE_CROSS_THREAD_REFUSAL_AND_M04_STICKY_LATCH` / `UNKNOWN_RUNTIME_STORE_OWNER_THREAD` / `BLOCK_R07_NATIVE_LEASE_CALLBACK_COMPOSITION_UNTIL_THREAD_CONTRACT` / `PARK_SUPERVISOR_CYCLE_INTEGRATION`.

## Question

Does the exact pinned Hermes tool-dispatch path invoke the synchronous M06 document handler on a worker thread, and, if that handler calls the M04 running latch backed by the M03 `LeaseScope.is_running()` callback, does the M03 SQLite connection remain usable?

## Canon and source identities

- Main at preparation: `e3162c785201a4610c94cd68aeb75e242cd52942`; `ETAT.md` blob `e0d30d6f0aeb8d8aa098908c1fc93306a6313f9b`.
- R07 role blob `0cf06cb40f7456ce5ca2d4ba09b0d61eb9e7addd`; mandate `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`; AGENTS `cc8adf9ab5ba620f242f64898aee50464778d1fc`.
- M03 producer `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`; `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`.
- M03 Supervisor bridge `m03/lease-backed-supervisor-bridge-dev-20261216` @ `5265c8c3e520ba7b9d5639aeebe05503b97afee4`; `jarvis/supervisor.py` blob `1abc6f00e0433c47b7ce999c20a2a374989b14cb`.
- M04 strict adapter `m04/controller-owned-registry-cas-composition-20261216` @ `04d7a8be4997b21ea7089a701b9daa876bc66405`; `jarvis/m04_controller.py` blob `066ddd668232ce908fad63fd4a716c544bed9034`.
- M06 binder `m06/f29-owned-entry-cas-fix-20261216` @ `2101663bb80de57fbfdabaffd86a992ddd7ced3f`; `jarvis/hermes_document.py` blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`; tool name `jarvis_document_page`.
- Hermes upstream is pinned at `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`. Exact file blobs and line locations are in `source-pins.json`.

## Source trace

1. `agent/tool_executor.py` documents the sequential path as a worker-thread execution. For a tool not in `_NEVER_PARALLEL_TOOLS`, it creates `DaemonThreadPoolExecutor(max_workers=1)` and submits `propagate_context_to_thread(_run)` (lines 913, 968–969).
2. `agent/tool_dispatch_helpers.py` pins `_NEVER_PARALLEL_TOOLS` to `clarify`, `manage_connections`, `manage_catalog`, `setup_beat`, and `set_theme`. `jarvis_document_page` is not in this inline-only set.
3. M06 registers a synchronous `handler` and does not set `is_async`; the pinned Hermes registry defaults `is_async=False` and calls `entry.handler(args, **kwargs)` directly in the current dispatch thread (registry lines 778, 1014, 1033).
4. `tools/context.py` propagates ContextVars into the worker. That preserves the profile/session tool scope but does not transfer a SQLite connection's thread ownership.
5. M03 `Store.__init__` calls `sqlite3.connect(path, timeout=10, isolation_level=None)` without `check_same_thread=False` (core line 108). `LeaseScope.is_running()` calls `Store._active()` through that same connection and catches `Refusal`, not `sqlite3.ProgrammingError` (core lines 51–68, 311–320).
6. M04 `running()` catches callback exceptions, sets a sticky `revoked` event, and thereafter returns false (controller lines 32–40). M06 `allowed()` calls that guard; its handler returns `DOCUMENT_READ_REFUSED` on false/exception and does not enter the reader (binder lines 317–339).
7. `tools.calls` routes the registry handler directly through `device_dispatch`; absent a `device` argument the call proceeds locally. The M06 schema does not expose a `device` argument.

## Test actually executed

Command:

```sh
python3 -I -S -B r07-hermes-worker-sqlite-affinity-witness.py
```

Runtime: CPython `3.13.5`, SQLite `3.46.1`; exit `0`; **8/8 PASS**.

The witness executes the exact source-derived M03 `Store._active` and `LeaseScope.is_running` methods, the exact M04 `running()` latch, and the exact M06 `allowed()` / `handler()` source slices. It uses a minimal in-memory SQLite schema, a synthetic grant/scope, and a worker thread carrying copied ContextVars.

Observed:

- Same-thread M03 callback and M04/M06 handler reach the synthetic reader: PASS.
- Worker thread differs from the SQLite connection's creator thread: PASS.
- Profile and session-scope ContextVars remain propagated: PASS.
- Cross-thread M03 callback raises `sqlite3.ProgrammingError`: PASS.
- M04 converts that exception to sticky revocation; M06 returns `DOCUMENT_READ_REFUSED`; reader call count remains zero: PASS.
- A later callback on the creator thread remains revoked for that context: PASS.

Primary artifacts:
- Witness SHA-256: `6b3b448c05ce9441e412ca070f980ecc8cfbde1305e7f4e762e95a27e5449065`.
- Terminal SHA-256: `1517582fdc48ec5780ed327686b65b5ab2cb7bb66eee635f01662f8c000af097`.
- Exact source pins: `source-pins.json`.

## Interpretation and limits

This establishes a concrete conditional incompatibility: **if** the M03 Store is created/owned by the Supervisor thread and `jarvis_document_page` executes through the pinned Hermes sequential worker, the first M06 authorization check reaches M03 SQLite from a different thread. The callback fails, M04 revokes the whole document context, M06 returns a refusal, and no document read occurs. This is fail-closed, not an unauthorized read or bypass.

The witness is source-derived, not a full package integration: it does not import the complete JARVIS package, actual Hermes `DaemonThreadPoolExecutor`, native `tools.registry`, GH transport, network, credential, model, project, Oracle, or Quant. The runtime identity of the actual Store creator thread remains `UNKNOWN`; the failure is conditional on it differing from the Hermes tool worker. The same-thread positive control passes.

No product source, main, M03/M04/M06 candidate branch, ETAT, permission, STOP, service, credential, cost, installation, deployment, or activation was changed. No existing M04/M06 tests were replayed.

## Decision and handoff

- Preserve the M04 sticky latch and M06 fail-closed handler; they prevent a false success.
- M03 owns the correction: define and prove a thread-safe lease-status check for the actual Supervisor/Hermes handoff, or marshal the check to the Store owner thread. Do not treat `check_same_thread=False` alone as a sufficient fix; concurrent Store access/transaction serialization would still need proof.
- M04/M06 retain their own ownership; R07 does not patch their code.
- R07 native composition remains `BLOCK` until M03 establishes the thread contract and the exact checkout/package can execute it. Then R07 can consume the new source and run the complete admitted composition.
- Keep C2 `STOP / NON_EXECUTED`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, and N4/N5 `BLOCK` unchanged.

No PR, merge, rebase, reviewer approval, or promotion is claimed.
