# R07 — Hermes argument-validation dispatch composition

**Date:** 2026-12-16  
**Disposition:** `PASS_SCOPE_TOOLREGISTRY_DISPATCH_14_14` + `FINDING_DYNAMIC_SCHEMA_OVERRIDE_EXCEPTION_FAIL_OPEN`  
**Consumer:** M02 — Hermes tool runtime / handler-validation boundary  
**Branch:** `support/r07-hermes-arg-validation-20261216`  
**Base:** `main@1bd73702ba8a622f3626773f309a7bc0490bb520`

## Objective

Close one previously untested component boundary from R07's source-derived bridge: Hermes argument validation on the actual `ToolRegistry.dispatch` method. The prior R07 receipt explicitly limited its schema test to a valid-schema path.

## Sources and execution

- Upstream repository: `NousResearch/hermes-agent`, exact source commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Imported and executed the source text for `tools/registry.py` and `tools/arg_validation.py`; upstream Git blob IDs and local executed-copy SHA-256 values are in `source-pins.json`.
- Runtime: CPython 3.13.7 on the already-connected MacBook Air.
- Command: `python3 -I -B -S /tmp/jarvis-r07-hermes-arg-validation-20261216/run_tests.py`.
- Actual method executed: `ToolRegistry.dispatch`, using in-memory `ToolEntry` fixtures inserted directly into the registry map.
- Static call-path check: `tools/calls.py` delegates through `device_dispatch` to `registry.dispatch` (lines 353–354); `registry.py` runs `check_tool_args` before the handler and `flag_unknown_args` after it (lines 1023–1036). `agent/tool_executor.py` uses `call_with_arg_checks` for `delegate_task` (lines 1715–1723). These caller paths were inspected, not executed.
- Result: **14/14 assertions PASS**. The process finished; the process tool did not expose a numeric exit code. The expected stderr traceback is from the deliberate handler-exception test and is preserved in `terminal.log`.

## Executed cases

1. Built-in tool classification through the exact registry method.
2. Missing required built-in argument refused before handler invocation.
3. Unknown built-in argument forwarded unchanged and flagged afterward.
4. Compatibility arguments delegated to the handler.
5. Self-checked fields delegated to the handler.
6. `mcp-*` toolset classified as non-built-in.
7. Unknown argument rejected for a third-party closed schema before handler invocation.
8. Wrapped `arguments` object rejected with top-level-argument guidance.
9. Open third-party schema not over-rejected.
10. Dynamic served property accepted.
11. Union-shaped built-in schema not flattened into an unsound closed check.
12. Dynamic schema override exception reproduces the fail-open behavior below.
13. A returned hosted refusal blocks dispatch before the handler.
14. Handler exception returns an error result rather than a false success.

## Finding — dynamic schema override exception

A synthetic third-party entry with a closed schema and an unknown argument was given a `dynamic_schema_overrides` function that raises. In the exact pinned helper, the exception causes the generic schema check to be skipped; `ToolRegistry.dispatch` then invokes the handler.

This is an observed upstream fail-open branch, not a safety PASS. The test does **not** show that a real plugin uses such an override or that a real handler silently accepts the argument. M02 should inspect the actual dynamic-override providers and confirm that affected handlers validate their own inputs, or decide on a minimal owner-controlled correction. R07 has not patched upstream code.

## Limits

- This is a component-level dispatch test, not a full Hermes checkout or full-package import.
- `hermes_constants` and `tools.context` were import-only shims. The hosted refusal was synthetic. The handler-exception path used shims for `storage_user_copy.error_type_name` and `tools.results._sanitize_tool_error`.
- `ToolEntry` fixtures were inserted directly into the in-memory registry map; registration, discovery, toolset loading, `tools.calls`, `device_dispatch`, async execution, a live MCP server, and model behavior were not executed.
- No full JARVIS integration, M03 trusted request-origin proof, M04 binder, M06 reader, Oracle, Quant-Trade, real project, network, credential, service, or iPhone path was exercised.
- This does not satisfy `M04_NATIVE_REGISTRY_TEST`; `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, and C2 STOP remain unchanged.

## Decision and handoff

`PASS_SCOPE_TOOLREGISTRY_DISPATCH_14_14` is limited to the exact method and fixtures above. Preserve the finding for M02; do not infer provider-side JSON Schema enforcement, full-package readiness, admission, activation, or E2E success. R07 has made no product-code change and has not modified `ETAT.md`, main, a consumer branch, permissions, STOPs, services, or cost.

Next consumer action: M02 reviews the real dynamic schema overrides and handler-side validation contract. R07's next lot must remain distinct from that M02 follow-up and from M04's full-checkout/native-registry work.
