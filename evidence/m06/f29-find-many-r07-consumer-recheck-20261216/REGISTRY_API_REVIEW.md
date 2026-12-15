# M06 — static compatibility of M04 document bridge with pinned Hermes registry

Date: 2026-12-16

**Verdict:** `PASS_SCOPE_STATIC_NATIVE_REGISTRY_API_COMPATIBILITY` / `NO_API_REPAIR_INDICATED` / `PARK_ACTUAL_M04_BRIDGE_EXECUTION`.

## Exact source identities

- JARVIS main at recheck: `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`.
- M04 `jarvis/hermes_document.py`: blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Hermes pin: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Hermes `tools/registry.py`: blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.
- Hermes `hermes_constants.py`: blob `6440f9a8d3b7b474a4adb17c48a1272b184ee1ac`.
- Prior M03 native registry/DB fixture receipt: blob `5e1d50e43448b41a93e58ebb423c7193194d9213`; its Oracle terminal blob `094776eb9b52a9c0b11fb0e6a603c449354b62ed`.

## Static API crosswalk

The exact M04 `bind_document_tool` call sites match the pinned Hermes registry API:

| M04 call | Hermes pin | Static result |
|---|---|---|
| `native.session_tool_scope(scope)` | `session_tool_scope(scope)` context manager | MATCH |
| `native.current_session_tool_scope()` | `current_session_tool_scope()` ContextVar reader | MATCH |
| `registry.current_scope_key()` | static method returns `hermes_home_key()` | MATCH |
| `registry.get_entry(name[, scope=...])` | `get_entry(name, *, scope=None)` | MATCH |
| `registry.get_tool_names_for_toolset(toolset)` | same signature; snapshot includes active session overlay | MATCH |
| `registry.register(..., scope, override, max_result_size_chars, execution_timeout)` | exact keyword parameters present | MATCH |
| `registry.snapshot_registration(name, scope=...)` | exact local-slot snapshot method | MATCH |
| `registry.deregister(name, scope=...)` | exact keyword scope parameter | MATCH |
| `registry.dispatch(name, args)` | exact synchronous dispatch entry point | MATCH |

The M04 binder registers with the registry's default `is_async=False`, so the pinned `dispatch` path invokes the handler synchronously in the caller's context. The binder's `allowed()` predicate requires the exact active session scope and a true controller callback; the registry exposes that session scope through the ContextVar API above.

Hermes `normalize_scope` preserves `None` for the process-global slot and normalizes non-None scopes through `hermes_home_key`. `hermes_home_key` resolves the path and applies `normcase`; M04 requires `scope` to be an already-resolved absolute path. This is consistent for the target POSIX runtime. Windows path behavior was not tested and is outside this JARVIS runtime check.

The registry's `snapshot_registration` reads only the local slot, which matches M04's exact-handler identity check before cleanup. The `deregister` implementation normalizes the supplied scope and removes only that scoped registration. No signature mismatch or missing method was found.

## Reuse and limits

M03's earlier Oracle fixture used the same pinned `tools/registry.py` blob and demonstrated native registry dispatch/DB completion in its own synthetic Kanban path. That is reusable evidence that the pinned registry implementation was exercised on Oracle, not evidence that M04's `bind_document_tool` was executed there.

No M04 bridge invocation, Hermes registry instance, schema dispatch, real tool registration, or cleanup test was executed by M06 in this lot. Static compatibility cannot prove import order, host-specific session context propagation, registry collision behavior under concurrent registration, result-size enforcement in the full dispatcher, or real M03 controller binding.

**Decision:** do not change M04 or M06 source on the basis of this review. Keep `PARK_ACTUAL_M04_BRIDGE_EXECUTION` until the existing pinned native registry is available in an admitted synthetic DEV execution context. The next test should exercise the exact M04 binder through that registry with a synthetic grant, verify the `find_many` schema/dispatch path and final deregistration, and keep M03 scope/STOP review separate. Do not substitute a mock registry and call it native integration.

No product source, active skill, main, ETAT, PR, model, runtime, Oracle, Quant, real project, permission, STOP, cost or activation was changed.
