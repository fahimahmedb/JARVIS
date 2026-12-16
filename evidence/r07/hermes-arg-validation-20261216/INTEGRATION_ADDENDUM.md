# R07 — exact Hermes registry integration addendum

**Related evidence branch:** `support/r07-hermes-arg-validation-20261216`  
**Related receipt:** `evidence/r07/hermes-arg-validation-20261216/RECEIPT.md`  
**Disposition:** `PASS_SCOPE_EXACT_HERMES_REGISTRY_M04_M06_COMPOSITION`  
**Date:** 2026-12-16  
**Consumer:** M02 (Hermes runtime), with component evidence relevant to M04 and M06.

## Why this addendum exists

The original R07 source-derived bridge and the later 14/14 dispatch test established the request-boundary behavior, but the earlier bridge used a source-derived ToolRegistry method slice. This addendum does not replay that test. It replaces that slice and its reduced validator with the exact pinned Hermes `tools/registry.py` and `tools/arg_validation.py` modules, then re-executes the M03-fixture → M04-controller/binder → Hermes → M06 composition.

The prior R07 request-boundary receipt `support/r07-hermes-dispatch-argument-boundary-20261216` remains valid for its 26/26 source-derived assertions; this addendum upgrades the registry execution fidelity and does not claim a full Hermes package import.

## Exact modules and source identity

- Hermes: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- `tools/registry.py`: upstream blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`; executed local-copy SHA-256 `0c4a43375329ef0d6dcb4702376846e314fcd4a8189e668807ada4e2d9b824fc`.
- `tools/arg_validation.py`: upstream blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288`; executed local-copy SHA-256 `e3b7d42c69927fb93dad3025298be28ebb317f87ee0ea79fa3ff7f04e9ae3293`.
- M04 controller candidate: `m04/controller-m03-project-binding-20261216:jarvis/m04_controller.py`, blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`.
- M04 binder: current-main `jarvis/hermes_document.py`, blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- M06 verifier source: current-main `tools/m06_l10_native_find_dev.py`, blob `b378c99e4814f1982f9f681756fd27730f98653a`.

## Execution

- Runtime: CPython 3.13.7 on the already-connected MacBook Air.
- Command: `python3 -I -B -S /tmp/jarvis-r07-hermes-arg-validation-20261216/integrated_exact_registry.py`.
- Actual Hermes methods: exact `ToolRegistry.register`, `snapshot_registration`, `deregister`, `get_entry`, `session_tool_scope`, and `dispatch`; dispatch uses the exact imported argument validator.
- The M04 controller and binder and M06 verifier remain bounded source-derived functions; M03 scope, GitHub transport, and reader remain synthetic fixtures/doubles.
- Process 86376 finished in 265 ms; stdout was 1872 bytes and stderr empty. The process tool did not expose a numeric exit code.
- Full output is in `integrated_terminal.log`; the executable witness is `integrated_exact_registry.py`.

## Observed composition

- Direct reader signature mismatch: `REFUSED_TYPE_MISMATCH_BEFORE_READ`.
- Correct `functools.partial(controller_read, grant)` adapter: nominal composition passed.
- Bare thread without context: refused.
- Thread with copied context: passed.
- Project mismatch and unknown M03 guard: refused before transport.
- Escaped callback after close: refused.
- Sticky revocation: no read.
- Revocation during read: refused, no projection.
- M06 final revocation: `REFUSED_AT_FINAL_GATE`.
- Transport construction and reader reads were each exactly one in the synthetic doubles.
- Receipt still records `claim_status=UNKNOWN` and `authority_granted=false`.

## Findings retained

1. Hermes dispatch provides name/closed-object checks, not general JSON Schema type/range validation. The M04 `_request(grant, args)` boundary enforces the request's exact key set, path/commit binding, exact integer type/range, query bounds, and batch size/uniqueness before the reader callback.
2. The separate 14/14 component test reproduced `dynamic_schema_overrides` exception → generic refusal skipped → handler invoked. This finding remains open for M02; the integrated nominal path did not exercise or resolve it.

## Limits

- No full Hermes package import or complete JARVIS package import.
- Import-only shims for `hermes_constants` and `tools.context`; no full toolset module (toolset-selection methods remain source-derived/monkeypatched).
- No actual M03 trusted request-origin guard, real controller construction, GitHub GET, network, credentials, real project, model, Oracle, Quant service, or iPhone route.
- M06 verifier and M04 controller/binder remain source-derived slices, not full package imports.
- This does not satisfy `M04_NATIVE_REGISTRY_TEST`, does not clear `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED`, T04 `BLOCK_REAL_M04_ADMISSION`, C2 STOP, or any production admission.
- No product code, main, ETAT, consumer branch, permission, STOP, service, activation, or cost was changed.

## Decision

`PASS_SCOPE_EXACT_HERMES_REGISTRY_M04_M06_COMPOSITION` is limited to the exact modules and synthetic perimeter above. Keep the prior fail-open finding with M02. Preserve all M03/M04 admission blockers and STOPs. No rebase is required for this evidence branch: since base `1bd73702ba8a622f3626773f309a7bc0490bb520`, current main `8bf43621f2197ae21243095cba33465b35ec1de2` has changed only `ETAT.md`; the seven pinned JARVIS source blobs still match.
