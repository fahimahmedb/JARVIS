# M02 — independent Hermes dynamic-schema exception review

Date: 2026-12-16  
Role: M02 — Intelligence, independent reviewer  
Status: `PASS_SCOPE_GENERIC_DYNAMIC_SCHEMA_FAIL_OPEN` / `UNKNOWN_NATIVE_CALLBACK_FAILURE_AND_HANDLER_ACCEPTANCE` / `PARK_UPSTREAM_PATCH_AND_RUNTIME_EVIDENCE`

## Exact identities

- JARVIS review branch base: `main@3a151ae8f0a443856cd196977e95da43531126d8`; ETAT blob `d1dfec85abfdfdbcb85b4b66a3a20f21042f78f0`.
- Prior M02 reproduction branch: `m02/hermes-dynamic-schema-exception-repro-20261216`, HEAD `f3fa669e4a1996b19546a7a0faef7eb95a5b0f3e`.
- Prior reproduction receipt blob: `dbf245808ae22500eb7fbb8d335b108496239443`.
- Prior reproduction script blob: `b773ea9189879076fdb2ded5b678023dcd0afa1d`.
- Prior reproduction run log blob: `452348c30b3513762405c510277514b32f08f68f`.
- Upstream repository: `NousResearch/hermes-agent`.
- Pinned source commit: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Current upstream main checked: `f62d4c15b75469fa7724beeb0172493f7a120845`.

Current upstream blobs:
- `tools/arg_validation.py`: `4773fda4e4ffc64889585cb905bd3aefefa65309`.
- `tools/registry.py`: `2872fb9fe3a507764a0684dee209e6cdabde3b5f`.
- `tools/delegate_task_tool.py`: `20076fe02256e9c99d597086df70a6050823c857`.
- `agent/subagents/config.py`: `181dd0bfc81691d9bce1065f1d0fefc2de591727`.
- `agent/subagents/routes.py`: `eef5dc335be2c8cbb702702edf22c397e42df725`.
- `agent/delegation_registry.py`: `e236447502539ded882a550e7553e1b26f266ae3`.
- `agent/subagents/spawn.py`: `94c7ed534a98b3317473286eb445cdee16d91223`.
- `tools/delegate_tool_tasks.py`: `f57ef569dcc976ff862e60b975470ece2c08b545`.

## Independent current-source review

Fourteen literal source assertions passed against current upstream main:

1. `_served_parameters()` catches a dynamic override exception and returns `None`.
2. The closed-schema path treats a `None` served schema as no refusal.
3. The generic `check_tool_args()` path returns `(None, [], "")` when the dynamic schema is unavailable.
4. `ToolRegistry.dispatch()` returns early only when `refusal is not None`; `None` proceeds to the handler.
5. The native `delegate_task` entry is wired to `_build_dynamic_schema_overrides`.
6. The native `delegate_task` handler independently rechecks `max_concurrent_children`.
7. `_normalize_task_list()` rejects a task list longer than `max_children`.
8. The route layer independently rejects undeclared provider-specific task parameters and checks declared enums.
9. `agent.subagents.config._load_config()` returns the `delegation` section.
10. `get_active_provider()` reads `backend` from that delegation section.
11. The native callback passes the expected delegation-section shape to `schema_extension()`.
12. Provider `description()` exceptions are contained.
13. Provider `task_parameters()` exceptions are contained.
14. The native callback itself has no outer fail-closed wrapper around its complete construction path.

Result: **14/14 static source assertions PASS**.

The first regex-based check attempt matched only 3/7 assertions because the expressions did not fit current source formatting. It was replaced with literal source assertions; no product behavior was inferred from the failed regex attempt.

## Scope clarification

The generic API-level reproduction remains valid: when a dynamic-schema callback raises, the validator returns `None`, and the dispatcher interprets `None` as no refusal. This skips the argument gates that depend on the served dynamic schema. Current upstream main still contains this behavior; it has not been closed by the source changes checked here.

The stock `delegate_task` handler has additional protections:
- task count is independently checked against `_get_max_concurrent_children()`;
- task list normalization validates its own shape and limits;
- provider-specific task parameters are independently checked for undeclared names and declared enums in `resolve_task_routes()`.

These checks reduce the impact of the generic validator bypass for this particular built-in tool. They do not prove that every dynamic-schema consumer has equivalent handler-side validation.

A potential config-shape mismatch was explicitly challenged and rejected: `_load_config()` returns the delegation section, and `get_active_provider()` expects that section's `backend` key. The native callback's argument shape is therefore consistent.

The native callback's actual exception path was **not executed**. The reproduction's synthetic raising callback does not prove that the stock `delegate_task` callback raises under real configuration, nor that a handler accepts an argument that the full handler would reject. Those remain UNKNOWN. The previous M02 source search found no separate stock MCP-plugin callback site; that search was not repeated here.

## Decision

- `PASS_SCOPE_GENERIC_DYNAMIC_SCHEMA_FAIL_OPEN`: the generic callback-failure bypass is confirmed and remains present upstream.
- `UNKNOWN_NATIVE_CALLBACK_FAILURE_AND_HANDLER_ACCEPTANCE`: no real native callback failure or handler acceptance was executed.
- `PARK_UPSTREAM_PATCH_AND_RUNTIME_EVIDENCE`: an upstream fail-closed change still needs a distinct upstream author/reviewer and a regression test that proves invalid/unknown arguments are refused when the dynamic callback fails. Any native integration test must remain isolated and must not invoke a real tool side effect.

No upstream code, JARVIS source, PR, merge, runtime, real callback, MCP provider, project, secret, token, endpoint, network service, Oracle, Quant, permission, threshold, cost or activation was changed or exercised. C2 remains **STOP / NON_EXECUTED**.
