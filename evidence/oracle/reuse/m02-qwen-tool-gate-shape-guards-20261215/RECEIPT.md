# M02 — Qwen canary malformed metadata guards

Date: 2026-12-15  
Status: `PASS_SCOPE_M02_QWEN_CANARY_CONTROL_FLOW_DEV`  
Branch: `m02/qwen-tool-gate-shape-guards-20261215`  
Base main observed at branch creation: `a5d0bd61caae0767d4df9543defcf623883d0fc2`.

## Source identity

- Original `tools/qwen_tool_gate.py`: Git blob `2af1b1073dba519e8b8397772f849052c594fd7d`.
- Corrected `tools/qwen_tool_gate.py`: Git blob `91402a43d730c80a4c4a4aa6f157898a72b75329`, 7,224 bytes, SHA-256 `a31fb970b3429d0b8893ef1024c9959c9d01d959cdba79b28525b88b87adc50d`.
- New `tests/test_qwen_tool_gate_run.py`: Git blob `86e371a80592246175d6e542531c9a80a7f8926a`, 6,534 bytes, SHA-256 `6ef502d30be10bd611a718eddff9940ed482d46171e56dafbef0cf71fb4aa7aa`.
- Existing `tests/test_qwen_tool_gate.py` was re-read and verified locally against main blob `cf6a7feeabaa506bb55e92cdfcf09a57acbbaf0f`.

## Defect reproduced before correction

Two malformed but valid-JSON HTTP metadata shapes escaped the canary's structured BLOCK path and raised uncaught `AttributeError`:

1. `GET /v1/models` with `{"data":[7]}`: list comprehension called `.get` on an integer.
2. `GET /slots` with `[7]`: `check_slots` called `.get` on an integer.

Both RED cases were executed against the exact original source blob. They failed at the expected call sites (model list processing and `check_slots`), rather than emitting a durable `BLOCK_QWEN_TOOL_CANARY` JSONL verdict.

## Minimal correction

- Before reading model IDs, require the response to be a dictionary, `data` to be a list, and every list entry to be a dictionary; otherwise raise `MODEL_LIST_SHAPE`.
- Before reading `n_ctx`, require the single slot entry to be a dictionary; otherwise raise `SLOT_ENTRY`.

No model, prompt, threshold, timeout, network destination, resource guard, permission or tool allowlist was changed.

## Verification actually executed

Environment: local scratch container, Python 3.13.5. The test server binds only to `127.0.0.1` on an ephemeral port; the test patches the canary's host/port to that local fixture and patches `mem_available` to a fixed synthetic value. No external HTTP, Oracle, Hermes or Qwen process was contacted.

- `python3 -m py_compile tools/qwen_tool_gate.py tests/test_qwen_tool_gate.py tests/test_qwen_tool_gate_run.py` — PASS.
- `python3 -m unittest -v tests.test_qwen_tool_gate tests.test_qwen_tool_gate_run` — 13/13 PASS: 7 existing tests from the exact main blob plus 6 new end-to-end control-flow tests.
- Nominal fixture: 2 metadata GETs and 5 completion POSTs; proof, abstention and injection cases complete with expected synthetic verdicts.
- Malformed model entry: exit 2, structured `BLOCK_QWEN_TOOL_CANARY`, reason `MODEL_LIST_SHAPE`, no slot or completion request.
- Malformed slot entry: exit 2, structured `BLOCK_QWEN_TOOL_CANARY`, reason `SLOT_ENTRY`, no completion request.
- Wrong model alias: exit 2, structured `BLOCK_QWEN_TOOL_CANARY`, reason `MODEL_ALIAS`, no slot or completion request.
- Duplicate JSON key in the model metadata response: exit 2, structured `BLOCK_QWEN_TOOL_CANARY`, reason `DUPLICATE_JSON_KEY`, no slot or completion request.
- Existing output file: `FileExistsError`; bytes unchanged and no HTTP request.
- The two malformed-shape tests were first run against the original blob and failed with the uncaught exceptions above; after the minimal correction both pass.

## Scope and limits

This qualifies only the local DEV control flow of `tools/qwen_tool_gate.py`. The nominal server returns deterministic synthetic responses; it does not prove Qwen behavior, Hermes integration, 64K effective context, model performance, Oracle resources, C2, production security or end-to-end JARVIS operation. No model or runtime was started. No Oracle file, service, process, Quant state, shared resource, permission or production data was changed. No C2 action was attempted. The branch is not merged and main is unchanged.

## Commits

- Fix: `f17c3e6e9e7da9c24ae0b55086f786ad0c331521`.
- Tests: `9866187e9a4e2075fc40661c4e4dd15d87f91f2b`.
- Additional alias/duplicate-metadata tests: `e9510aff3f7392e13ec7f45b8df1d3e04c62c998`.
