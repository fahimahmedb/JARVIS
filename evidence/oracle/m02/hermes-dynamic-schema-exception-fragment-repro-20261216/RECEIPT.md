# M02 — Hermes dynamic_schema_overrides exception fragment reproduction

Date: 2026-12-16  
Status: `PASS_SCOPE_M02_HERMES_DYNAMIC_SCHEMA_EXCEPTION_FRAGMENT_REPRODUCTION` / `FINDING_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN_REPRODUCED` / `PARK_FULL_HERMES_RUNTIME_AND_UPSTREAM_PATCH`

## Scope and authority

Evaluation-only, evidence-only follow-up to the M02 static source review in `m02/hermes-dynamic-schema-exception-review-20261216`. This lot tests the specific planned counterexample from that receipt. It does not modify Hermes, PR98, a JARVIS product source file, C2, a model, runtime, provider, Oracle, Quant, or any real project.

JARVIS base: `main@e19111e5f3bd258a8cf0d0000b50e94711a7d01f`. The branch was created from that exact main commit. No shared service, state, resource, permission, cost, or activation was touched.

## Exact source pins

Hermes source commit: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

| Source | Blob |
|---|---|
| `tools/arg_validation.py` | `d1084f91c1c7c5f24e129d0b8a407d164aa27288` |
| `tools/registry.py` | `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f` |

The reproducer carries source-derived fragments for `_closed_schema_refusal`, `_served_parameters`, `_closed_parameters`, `_missing_and_unknown`, and `check_tool_args`, plus the pinned `is_builtin` rule for direct function handlers and the corresponding dispatch refusal/handler decision. It uses a minimal `ToolEntry`/registry stub; it is not a full Hermes checkout or native dispatch test.

## Executed test

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.

Commands:
- `python3 -m py_compile repro.py` — exit 0.
- `python3 -I -S -B repro.py` — exit 0.

Observed cases:
1. Closed static schema, unknown argument, no dynamic override: `REFUSED_BEFORE_HANDLER` (control passes).
2. Same closed schema, raising `dynamic_schema_overrides()`: `HANDLER_INVOKED` (finding reproduced).
3. Dynamic override explicitly declares the argument: `HANDLER_INVOKED` (positive control passes).
4. Empty/non-dynamic override result: static schema is used and the unknown argument is `REFUSED_BEFORE_HANDLER` (fallback control passes).

Mechanism: the exception is caught by `_served_parameters()`, which returns `None`; `_closed_schema_refusal()` treats that as no refusal. The validator then allows the dispatch path to invoke the handler. Thus an exception in the dynamic override can bypass the generic closed-schema unknown-argument gate in this source-derived path.

## Decision and limits

- `FINDING_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN_REPRODUCED`: confirmed in the source-derived fragment with a handler-invocation witness.
- This does **not** show that a current stock MCP/plugin registration reaches the path. The preceding static review found no current stock `mcp/` or `plugins/` callsite for `dynamic_schema_overrides`; plugin registration authority remains a separate permission question.
- This is not a full Hermes `ToolRegistry.dispatch` test, plugin integration test, provider test, model/runtime test, or exploit claim. The registry stub covers the direct-function `is_builtin` classification used by this fixture; wrapper/partial handler resolution and real registration paths were not exercised.
- `PARK_FULL_HERMES_RUNTIME_AND_UPSTREAM_PATCH`: no Hermes or JARVIS source patch is made. A native regression test and upstream fix remain for the source owner/maintainer and an appropriately admitted full checkout.
- `C2 STOP / NON_EXECUTED` remains unchanged. No masked work, corpus, model, Hermes runtime, provider API, credential, network, Oracle, Quant, or real project was accessed or executed.
- No distinct human reviewer or formal approval is claimed.

## Evidence files

| File | Git blob | SHA-256 |
|---|---|---|
| `repro.py` | `b75b6c9e17b417e1f1db39d62b1c79131737662a` | `6be1e99ed5794fe9492812cba3d873451ef787c930113adfbec9663f62137d70` |
| `run.log` | `00aee7cd9c228951ff37d452e6e203e3f8119412` | `07eb57535a8265a62f3bcfdf3805e867636f2c3163d98291c64789eb75ea9562` |
| `SHA256SUMS` | `41b8dbe73047e3c99ce572585cefda426f2ce40e` | — |

The source pins, exact commands, environment, case outcomes, and limitations are recorded above. The test is a fragment-level reproduction only; no full-runtime qualification is implied.
