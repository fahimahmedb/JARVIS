# M02 — Qwen tool-gate guards reconciled to current main

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: `PASS_SCOPE_QWEN_TOOL_GATE_CURRENT_MAIN_RECONCILED_PATCH_14_OF_14` / `PASS_SCOPE_LOCAL_LOOPBACK_REGRESSION` / `PARK_PR95_OTHER_FINDINGS_AND_INTEGRATION` / `UNKNOWN_REAL_QWEN_RUNTIME`

## Exact base and candidate identities

- Base: `main@23c222c0f35469c5dc1853d95865d6403aeaaad7`.
- Base `tools/qwen_tool_gate.py` blob: `2af1b1073dba519e8b8397772f849052c594fd7d`.
- Base `tests/test_qwen_tool_gate.py` blob (unchanged): `cf6a7feeabaa506bb55e92cdfcf09a57acbbaf0f`.
- Candidate branch: `m02/qwen-current-main-reconciled-guard-20261216`.
- Candidate `tools/qwen_tool_gate.py` blob: `9bdafafe0aae5e95a4bcf35544f2454ac0a04842`, SHA-256 `75ba6c0dc3acacbb0e018bc2b625da6e9f1d1ae131227bff7d3f1dec36f7d04f`.
- `tests/test_qwen_tool_gate_run.py` blob: `86e371a80592246175d6e542531c9a80a7f8926a`, SHA-256 `6ef502d30be10bd611a718eddff9940ed482d46171e56dafbef0cf71fb4aa7aa`.
- `tests/test_qwen_tool_gate_recursion.py` blob: `e62b109eb141da8a1dfeb08b1c4e9d33c1c12c77`, SHA-256 `84386852d4ff3a66c2202e735d2ef4f0bd8c14a6982260597965920ce670ea6d`.
- Run summary: `run.log`, created on this branch.

The candidate source blob is byte-identical to the earlier DEV candidate's source, but this branch is newly based on the current main source blob `2af1...`; it does not carry the old PR95 branch history or its 254-commit divergence.

## Minimal source delta

The current-main source was changed only by the four guard additions represented in the candidate blob:

1. Validate that the sole `/slots` entry is a dictionary before `.get("n_ctx")`; malformed entry returns `BLOCK_QWEN_TOOL_CANARY` with reason `SLOT_ENTRY`.
2. Validate that `/v1/models` is a dictionary, `data` is a list and every item is a dictionary before iterating; malformed response returns a structured block `MODEL_LIST_SHAPE`.
3. Add `RecursionError` to the existing fail-closed exception tuple in `run()`.

Diff against the exact current-main source: **4 additions, 1 deletion** (the exception tuple line is replaced). The pre-existing `tests/test_qwen_tool_gate.py` remains unchanged. Two new regression test files were copied from the earlier candidate and are now attached to this current-main-based branch.

## Verification actually executed

Environment: CPython 3.13.5, Linux-6.18.64-x86_64-with-glibc2.41.

- `py_compile` on the source and all three test files: PASS.
- `unittest discover` after correcting the working directory and import path: **14 tests, 14 PASS, 0 failures, 0 errors, 3.553 s**.
- The first discovery attempt was a harness setup failure: the process was not in the temporary project root, so test-module imports failed. The run was not treated as a product PASS. The corrected run changed to the project root and added it to `sys.path`, then passed all 14 tests.

Test coverage:
- 7 existing tool-contract tests remain passing.
- 6 local HTTP-loopback run tests pass: nominal 3-case/5-completion flow; malformed model item; malformed slot item; wrong model alias; duplicate JSON key; no overwrite of an existing output file.
- 1 deep-JSON recursion test passes: 10,000 nested arrays in a valid JSON response yield one structured `BLOCK_QWEN_TOOL_CANARY` verdict, exit 2, and only `GET /v1/models`; no `/slots` request or completion POST occurs.
- All HTTP fixtures bind to `127.0.0.1`; `HOST`, `PORT` and memory measurement are patched by the tests. No real endpoint is used.

The prior candidate's test log was not treated as proof for this branch; the 14-test suite was executed against the reconstructed current-main source.

## Scope, residuals and decision

- This candidate closes the reconciliation gap for the narrow shape/recursion delta: it is now based on current main, not the old PR95 branch.
- It does **not** resolve the separate PR95 finding for exponent overflow (`1e9999`) or underflow/log fidelity (`1e-324`). Those remain open and are not claimed fixed.
- No real Qwen inference, Hermes integration, 64K context proof, provider call, Oracle, Quant, final/holdout corpus, permission, service, threshold, cost, activation or production effect was exercised.
- This is a candidate branch only. No PR, merge, promotion, main update or PR95 rewrite was performed.
- C2 remains **STOP / NON_EXECUTED**.

Decision: `PASS_SCOPE_QWEN_TOOL_GATE_CURRENT_MAIN_RECONCILED_PATCH_14_OF_14`; keep integration PARKED pending distinct review and resolution of the separate PR95 overflow/underflow findings. No real-model qualification is claimed.
