# M02 — independent Hermes dynamic-schema served/dispatch consistency review

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: `PASS_SCOPE_HERMES_DYNAMIC_SCHEMA_STATIC_ASSERTIONS_7_OF_7` / `FINDING_DYNAMIC_SCHEMA_SERVE_DISPATCH_DRIFT` / `CONFIRMED_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN` / `PARK_UPSTREAM_PATCH_AND_REGRESSION_TEST` / `UNKNOWN_REAL_PROVIDER_RUNTIME_ENFORCEMENT`

## Scope and exact identities

- Review branch base: `main@f3f8aaa1a18ccf3ba9223aee825e87132dafcdc5`; ETAT blob `2549d6fff2fdcfbea99f8f57163e042268f3b391`.
- Hermes repository: `NousResearch/hermes-agent`.
- Exact Hermes source commit: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- `tools/registry.py` blob: `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.
- `tools/arg_validation.py` blob: `d1084f91c1c7c5f24e129d0b8a407d164aa27288`.
- Prior M02 static review: branch `m02/hermes-dynamic-schema-exception-review-20261216`, HEAD `e83eb09b8b86226e237c282708eab9c74026a9f7`, receipt blob `938981584a9ad570744a02a79acbedf205c993e0`.
- Prior isolated reproduction: branch `m02/hermes-dynamic-schema-exception-repro-20261216`, HEAD `f3fa669e4a1996b19546a7a0faef7eb95a5b0f3e`, receipt blob `dbf245808ae22500eb7fbb8d335b108496239443`.

This review is read-only and distinct from the earlier authoring/reproduction receipts. It does not alter Hermes, JARVIS source, PR98, a model, runtime, provider, Oracle, Quant or C2.

## Independent checks actually executed

A read-only exact-source review script fetched the two pinned Hermes files and executed seven assertions:

1. `ToolRegistry._definition()` invokes `entry.dynamic_schema_overrides()` — PASS.
2. Definition construction catches callback exceptions and falls back to the static schema — PASS.
3. `ToolRegistry.dispatch()` accepts tool name/arguments/scope/kwargs but no served-schema snapshot — PASS.
4. Dispatch calls `check_tool_args(entry, args)` — PASS.
5. Argument validation invokes the callback again through `_served_parameters()` — PASS.
6. A callback exception during validation maps to `None`, and the validator treats `params is None` as no refusal — PASS.
7. `ToolEntry` stores the callback but no served-schema snapshot field — PASS.

Result: **7/7 static assertions PASS**.

No Python test, Hermes runtime, provider callback, model, or handler was executed.

## Findings

### 1. Existing fail-open path independently confirmed

At the exact source pin, `_served_parameters()` catches an exception from `dynamic_schema_overrides()` and returns `None`. `check_tool_args()` then returns no refusal when `params is None`. `ToolRegistry.dispatch()` invokes the handler after checking only whether a refusal was returned.

This confirms the previously recorded source-level finding `FINDING_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN`. The earlier synthetic 14/14 dispatch reproduction is reused without rerun; this review does not claim a new runtime reproduction.

### 2. New finding: served schema and dispatch validator are not bound to one snapshot

The exact source has two independent callback evaluations:

- `ToolRegistry._definition(entry)` calls the callback while constructing the schema served to the model. On exception, it falls back to the static schema.
- `ToolRegistry.dispatch()` later calls `check_tool_args(entry, args)`; `_served_parameters()` invokes the callback again. The dispatch API receives no copy/hash of the schema that the model actually saw.

Therefore the validator may evaluate a different schema from the one served:

- **Case A:** definition construction succeeds and serves a dynamic required field; the callback fails at dispatch. The validator skips the required/unknown checks, potentially allowing a call that does not conform to the served schema.
- **Case B:** definition construction fails and serves the static schema; the callback succeeds at dispatch with an additional required field. The validator may reject an argument set that conformed to the schema the model actually received.
- A valid but changed callback result (for example after configuration changes) can produce the same mismatch without an exception.

These are source-derived control-flow counterexamples, not observed runtime events. No stateful-callback test was executed.

### 3. Reachability and practical impact remain scoped

The prior exact-source review searched 21 `dynamic_schema_overrides` occurrences and found no current stock `mcp/` or `plugins/` registration callsite; it inspected seven pinned native registration modules. The registration API exposes the callback, but this review does not claim a currently active third-party registration or a production exploit.

The native `delegate_task` handler has separate checks for task goals and maximum child count. The real callback's failure modes, handler effects and provider-runtime enforcement remain UNKNOWN. The finding is a generic extension-contract and schema-consistency defect, not proof of an effect against a current stock provider.

## Minimal correction direction

A fail-closed exception result is necessary but not sufficient to resolve schema drift. Bind validation to the exact dynamic schema snapshot served for that model call/session, or otherwise guarantee and test a frozen callback result through dispatch. Do not silently recompute a potentially different schema at dispatch. Preserve a structured refusal/UNKNOWN when a required snapshot is unavailable.

## Test status and decision

- Executed: seven exact-source static assertions, 7/7 PASS.
- Reused without rerun: earlier M02 source review and 14/14 synthetic dispatch reproduction.
- Planned but not executed: a stateful callback fixture alternating between success and exception/change across definition and dispatch.
- Runtime/provider enforcement: UNKNOWN.
- No patch, PR, merge, model, Hermes runtime, provider API, credential, Oracle, Quant, permission or shared effect was used.
- C2 remains **STOP / NON_EXECUTED**. No hidden or refused lot was accessed.

Decision: `FINDING_DYNAMIC_SCHEMA_SERVE_DISPATCH_DRIFT`; keep the upstream fix and regression suite PARKED pending an exact-snapshot design and distinct review.
