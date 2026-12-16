# M02 — Hermes dynamic schema exception review

Date: 2026-12-16  
Status: `PASS_SCOPE_M02_STATIC_SOURCE_REVIEW` / `FINDING_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN` / `NO_CURRENT_STOCK_MCP_PLUGIN_CALLSITE_FOUND` / `PARK_UPSTREAM_FIX_AND_REGRESSION_TEST` / `UNKNOWN_PROVIDER_RUNTIME_ENFORCEMENT`

## Scope and authority

Independent, read-only M02 evaluation of the R07 handoff in issue [#21 comment 7756012253](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7756012253). This lot is separate from the active M02 TI07 candidate review and does not modify PR98, C2, a model, runtime, provider, Oracle, Quant, or any real project.

JARVIS base observed before this receipt: `main@e420efe665f51d82172257ed97c5cf03d3ac821c`; ETAT blob `c221556791e3039927ec742f589cca67d64dbe62`. No source code or permission was changed.

## Exact source pins

Hermes source commit: [`750c82d8c6ea29fe0d431cd71d4baef86692eb64`](https://github.com/NousResearch/hermes-agent/commit/750c82d8c6ea29fe0d431cd71d4baef86692eb64).

| Source | Blob |
|---|---|
| [tools/arg_validation.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/arg_validation.py) | `d1084f91c1c7c5f24e129d0b8a407d164aa27288` |
| [tools/registry.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/registry.py) | `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f` |
| [tests/tools/test_arg_validation.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tests/tools/test_arg_validation.py) | `2c4e54665cffdc36def49a17d899ebdcf46d05ff` |
| [tools/delegate_task_tool.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/delegate_task_tool.py) | `20076fe02256e9c99d597086df70a6050823c857` |
| [tools/memory_tool.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/memory_tool.py) | `4de9814df1449113d7344445c740febade5440f1` |
| [tools/tts_tool.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/tts_tool.py) | `dab2de13cde06aa4bb6e0d4f97711ac571ef780d` |
| [tools/browser_use_cli.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/browser_use_cli.py) | `52958f8df8c68872383ed434175fc3560f08f05a` |
| [browser/session_real_profile.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/browser/session_real_profile.py) | `a68ea1fb3ce0dc0430e59f2c56342f6d4623a1d8` |
| [tools/skill_manager_tool.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/skill_manager_tool.py) | `ff9bdf825c98a0c5725a904030468cc2a5f9d87e` |
| [tools/video_generation_tool.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/video_generation_tool.py) | `5913cf298595a248f2ba05e9ab1607c95caa1d73` |
| [tools/image_generation_tool.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/image_generation_tool.py) | `ced7c2d79c717d339d7f4b0ee5e92f3b21562f60` |
| [agent/subagents/spawn.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/agent/subagents/spawn.py) | `94c7ed534a98b3317473286eb445cdee16d91223` |
| [agent/subagents/routes.py](https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/agent/subagents/routes.py) | `eef5dc335be2c8cbb702702edf22c397e42df725` |

## Findings

### 1. Exception path is fail-open at the generic argument-check boundary

Source facts:

- `_served_parameters()` catches every exception from `entry.dynamic_schema_overrides()`, logs at debug level, and returns `None`.
- For a non-built-in entry with a closed object schema, `_closed_schema_refusal()` treats `served is None` as no refusal.
- For a built-in entry, `check_tool_args()` treats `params is None` as `(None, [], "")`: no generic refusal and no unknown-argument warning.
- `ToolRegistry.dispatch()` invokes the handler whenever the returned refusal is `None`.

Therefore a raising callback can suppress the generic required/unknown argument gate. This is a source-derived control-flow fact, not a runtime exploit claim.

### 2. Reachability in the stock source is narrower than the generic branch

`ToolRegistry.register()` exposes `dynamic_schema_overrides` as a registration argument; the field is not intrinsically restricted to built-ins. `is_builtin()` explicitly excludes `mcp-*` toolsets and handlers outside the `tools` package.

The upstream code-search index returned 21 matches for `dynamic_schema_overrides`; the matches were in `tools/` and tests, with no `mcp/` or `plugins/` registration path. Seven exact pinned built-in registration modules were inspected (delegate, memory, TTS, browser, skill management, video, image). The search-only `tools/builtin/files/tool.py` result was not present at this exact pin (fetch returned 404), so it is not counted as a pinned callsite.

Conclusion: the specific third-party closed-schema case in the R07 handoff is not demonstrated for a current stock MCP/plugin registration. The public registration API exposes this field to callers of `register()`; a future plugin that is otherwise permitted to register a handler could supply such a callback, so the branch remains a latent extension-contract weakness. Plugin registration authority is a separate permission question.

### 3. Handler-side checks are heterogeneous

- `delegate_task`: the handler checks parent context, host refusal, pause, depth, task normalization, route selection and spawn budget. Provider schema extension is separate from the registry's generic argument check.
- `memory`: the handler checks target availability and validates action/operation shape before applying writes.
- `text_to_speech`: non-search synthesis requires non-empty text; voice search has its own branch.
- `browser_exec`: `local` is a compatibility argument, but real-profile use is checked again by `real_profile_cdp()` through `use_real_profile()` at execution time. A stale or absent schema does not itself grant real-profile consent.
- `skill_manage`: write gate, operation-shape checks, name validation and per-action handlers remain in the handler path.
- `image_generate` and `video_generate`: prompt and source-confinement checks are visible; provider-specific capability enforcement is delegated to the provider and was not proven by this static review.

This is not a complete qualification of any provider, model, or runtime.

### 4. Regression coverage gap

The pinned `tests/tools/test_arg_validation.py` covers missing required arguments and the warn-and-run behavior for unknown arguments. It contains no case where `dynamic_schema_overrides` raises for a built-in or non-built-in closed schema.

The R07 exact-registry integration witness (branch `support/r07-hermes-arg-validation-20261216`, HEAD `553c8faa8163406d484a23be68ff46e0001fd911`) was read and reused as context, not re-executed. Its terminal demonstrates a different M03→M04→Hermes→M06 composition; it does not assert the raising-callback case and is not evidence that this exception path is safe.

## Decision

- `FINDING_DYNAMIC_SCHEMA_EXCEPTION_FAIL_OPEN`: confirmed in the pinned source.
- `NO_CURRENT_STOCK_MCP_PLUGIN_CALLSITE_FOUND`: no current stock third-party registration using the callback was found in the inspected source/search.
- `PARK_UPSTREAM_FIX_AND_REGRESSION_TEST`: no Hermes upstream patch or JARVIS adapter patch is made in this M02 evaluation-only lot. If a current external registration adopts the callback, require a regression that proves a raising override falls back to the static closed schema or refuses before handler invocation.
- `UNKNOWN_PROVIDER_RUNTIME_ENFORCEMENT`: image/video provider enforcement remains outside this static review.
- `C2 NON_EXECUTED`: unchanged. No masked work, model, Hermes runtime, provider/model API, credential, Oracle, Quant, or real project was accessed or executed. GitHub source and metadata reads were the only external access.

Test planned: a synthetic non-built-in handler with `additionalProperties: false` and a raising override; assert the handler is not called.  
Test executed in this lot: none. This receipt is a static exact-source review only.
