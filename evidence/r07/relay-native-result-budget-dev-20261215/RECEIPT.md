# R07 — native result-budget seam on synthetic document wire (DEV only)

**PASS_SCOPE_R07_DOCUMENT_WIRE_NATIVE_RESULT_BUDGET_FUNCTIONS_DEV_ONLY.** Relais OWNER #7717598261, distinct from active R07 native PR76 integration #7717582526. REUSE R09 #7717500521 and #7717519602, D02 #7699298807 and existing M04 projection. No previous benchmark, subset sweep, evaluator or registry/controller test replay. Main observed 9a2d96a4353186d96521db0a35dd71fbed760723. New isolated evidence branch only; no product delta.

## Exact executed subject
- Hermes upstream `NousResearch/hermes-agent` pin `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, full `tools/results.py` Git blob `2796527c54b66dcafc82e917ca5df4aa5d57b0e0` verified before/after. Actual budget_for_context_window, maybe_persist_tool_result, enforce_turn_budget and local spill/write/readback helpers executed unchanged.
- JARVIS baseline `5e723114073d46a4735ad7523f5f43154d8b7de7`, memory.py `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, hermes_document.py `09840d87ebce6ae7e8c70d9ace38b5295a768e92`; R09 exact source excerpts SHA1 (plain, not Git blob) memory-prefix.py `0184d212296d78b3f2a8a79d3cdefa28eeae6fc4`, bridge-excerpt.py `e4a66f29462284256098961c74911802653816c5`, checker.py `a50bf70aa2fb3ffe8ec9ee015d88597fcc7625b8`, pre/post exact. R09 primary archive at `e84ab15d01e4d8d5a8137355c7329f5b61448e9f`, blob `8b1ad6a302a825b3500699d4803caf1708528abc`, gzip SHA256 `b1f99ccbf3d6762c678706376451d7b5e6e793f896053c87518db6ffe00e4169`; benchmark.py SHA256 `94311d4da6f842824a2da4ad6be3caa9b07bed3f189278c3ffebeb6d06131368`, only setup prefix executed (not benchmark).
- Actual synthetic document_result/_checked_projection fragments and full results module; explicit R09 core/model facades; environment facades: registry returns pinned tool cap 104857, CHARS_PER_TOKEN=4, empty config, private synthetic home, no hosted sandbox, identity redaction on synthetic data, unused registry error constant, empty reference extractor. No actual Hermes runtime, registered dispatcher, tool_executor, model body capture, inference or production admission in this lot. Process-local audit hook rejects network/process and non-scratch file writes; not an OS sandbox proof.

## Executed observations
Mac Python 3.13.7 x86_64 PID 61916, PROCESS_EXIT=0, connector runtime 0.97s, PASS_OWN_SCRATCH_REMOVED. One test script, three scenario families, not a count of unrelated tests. Exact native budget values under hypothetical context 8192: per-result 8000, turn 16000; context 65536: 39321/78643.

| Case | Raw | Actual result functions, low context |
|---|---:|---|
| R09 escaped q128 grouped | 12561 chars | preview 2213 chars, synthetic own archive exact 12561 bytes |
| Same q128 singles | 13760 chars aggregate | all four inline, unchanged |
| R09 escaped q1 singles | 20872 chars aggregate, each <= 8000 | two largest replaced by previews, aggregate 14859 chars |
| Same q1 fixed 2+2 | 10032 / 10046 chars | both replaced by 2214-char previews |
| Intentional scratch-only write failure | 12561 chars | inline truncation 1589 chars, no archive pointer |

At hypothetical 65536, q128 grouped and q1 singles were unchanged. Five own synthetic archives read back byte-for-byte identical to source wires; raw/archived SHA256 per response in log. The write-failure challenge used a regular file in this test's own scratch as the synthetic home, produced native Errno 20 and fallback; not a real permission refusal or bypass. Scratch removed on successful return. No existing spill, actual project, credential or real read_file recovery accessed.

**Decision:** REUSE actual per-result and turn budget semantics; do not infer integral model visibility from a valid native document wire, individual size fit, a receipt callback or a persisted pointer. No fixed split policy, cap raise, retry or recovery admission. M04/M02/M06/R09 can consume this exact DEV witness; no new gate or product correction in scope. Actual next model body, observed visibility, context/config, end-to-end authority and mission gain UNKNOWN. T04 BLOCK_REAL_M04_ADMISSION, T03 NON_EXECUTED. Separate reviewer required; no self-approval. No Oracle/model/real project/permission/activation/merge/main/ETAT mutation; no additional resource purchased.

## Primary archive / reproduction
`native-result-budget-evidence.json.gz.b64` is base64(gzip(JSON map filename -> exact UTF-8 content)); gzip SHA256 `bfc8fa670cf44a7a729958f581967921f8303e6e994a3515b99c9280b38883b6`. Contains exact `r07_native_result_budget.py` and terminal.log (raw process stdout/stderr + PROCESS_EXIT). To reproduce in an independent private scratch without touching existing storage, fetch exact full upstream results.py and R09 primary archive and construct PAYLOAD mapping: results=full UTF-8 results.py, primary=archive base64 text, fragments mapping as follows:
- memory-prefix.py: memory.py from start to immediately before the two LF preceding `@dataclass(frozen=True)\nclass SourceTask`;
- bridge-excerpt.py: hermes_document.py from `def _request` to immediately before the two LF preceding `def _checked_projection`;
- checker.py: from `def _checked_projection` to immediately before the two LF preceding `@contextmanager`.
Execute test script with PAYLOAD as global, python3 -I -B; pins must pass before any module execution. Test uses its own TemporaryDirectory only. No replay needed to consume this receipt.
