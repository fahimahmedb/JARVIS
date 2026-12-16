# R07 — M04 `_checked_projection` → M05 parser/core source-slice integration

**Verdict:** `PASS_SCOPE_M04_PRODUCER_TO_PROJECTION_GUARD_2_FIXTURES` / `PASS_SCOPE_M05_PARSER_CORE_2_FIXTURES` / `PASS_SCOPE_M04_FAIL_CLOSED_GUARDS` / `PARK_NATIVE_BINDER_AND_LIVE_GITHUB_READ`

## Purpose and non-duplication

The existing R07 branch `support/r07-m04-m05-m06-ts-composition-20261216` @ `6cf1876800997dc9fec56ea0d3098064af949f84` already executes the M04 producer into the M05 parser/core and M06 transfer. Its exact `compose_m04.py` blob `f08edfb62077d342cf434aa0c86e5abdf7a97aa0` does **not** call M04 `_checked_projection`. This receipt is a narrow supplement: it executes the exact M04 projection guard on output from the exact M04 producer, then passes that guarded output to the exact M05 parser/core. It does not replace or repeat the M06 composition result.

## Exact source pins

Base at branch creation: `main@097fa35c2c1c24d3f07c9ee7faf857b186009b5a`; `ETAT.md` blob `8dbca6deb6e37e939c2cd754cd3de63955a7e0c7`.

Exact M04 main source blobs:

- `jarvis/hermes_document.py`: `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- `jarvis/memory.py`: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- `jarvis/core.py`: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- `jarvis/model.py`: `7bb5dae15b35432b3efdf552f57cdeb5cb0722b4`.

Exact M05 PR94 consumer snapshots:

- PR94 remains OPEN/DRAFT, not merged; head `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`.
- `m05-consultation-summary.ts`: `3731b4306767f8c4592f65c8c0a6f54d77aedb56`.
- `m05-consultation-core.ts`: `3199bb1029367c2a2d446aaf3c827e304f358c06`.

The local source snapshots were checked against these exact Git blob IDs before execution.

## Executed chain

`pinned_document_from_bytes` → `document_result` → `_checked_projection` → M05 `summarizeProjection` / `canDiscloseProjection` → M05 `parseConsultation`.

The Python runner imports the complete exact M04 `hermes_document.py`, `memory.py`, `core.py` and `model.py` modules. The `reader` supplied to `document_result` returns a `PinnedDocument` built by the exact M04 `pinned_document_from_bytes` function from synthetic bytes. No GitHub reader, network, real repository or credentials are used.

### Python producer execution

Command: `python3 run_m04_producer.py`.

Result: PASS. Two actual M04 `document_result` outputs were serialized through the actual `_checked_projection` guard:

- One segment, 177 bytes, four distinct queries: `alpha`, `bravo`, `charlie`, `delta`.
- Two segments, 16,442 bytes, queries `BLOCK_LATE`, `PASS_FIXTURE`, `ABSENT`; the `BLOCK_LATE` excerpt crosses the 16,384-byte boundary and carries pages `[0, 1]`.

Six guard counterexamples/assertions also passed:

1. Duplicate `find_many` query → `DOCUMENT_REQUEST_INVALID`, before reader call.
2. Revoked before read → `DOCUMENT_REVOKED`, before reader call.
3. Wrong commit scope → `DOCUMENT_REQUEST_SCOPE`, before reader call.
4. Revocation between `find_many` queries → `DOCUMENT_REVOKED`; no completed projection returned.
5. Unknown producer extension → `_checked_projection` refuses with `DOCUMENT_PROJECTION_INVALID`.
6. Altered source blob identity → `_checked_projection` refuses with `DOCUMENT_PROJECTION_INVALID`.

### M05 consumer execution

Command: `node --experimental-strip-types --test m04-m05-actual-producer.integration.test.mjs`.

Runtime: Node v22.16.0. Result: **7/7 passed**, 0 failed, exit 0. Both actual M04 outputs were accepted by the current M05 projection parser and core `parseConsultation`. The exact `searches` plural contract was observed. An unknown evaluator-only extension remains summarizable but closes raw-detail disclosure (`canDiscloseProjection=false`).

Python runtime: CPython 3.13.5. The experimental Node type-stripping warning is retained in `terminal-node.log`.

## Limits and decision

This PASS is limited to the exact M04 producer and `_checked_projection` source path, using synthetic pinned documents, composed with the exact M05 PR94 parser/core snapshots. It does not execute `bind_document_tool` registration/cleanup against the real Hermes native registry; it does not prove a live GitHub read, real-project admission, authenticated transport, M06 transfer in this supplement, React/Vitest, DOM, renderer, browser/WebKit/Safari/iPhone, normal app boot, authentication, model execution, Oracle, Quant, endurance, activation or production.

No product source, PR94, main, ETAT, permission, STOP, service, runtime, cost, activation or real project changed. C2 remains `STOP / NON_EXECUTED`. PR94 remains OPEN/DRAFT. No ETAT update was made because consolidation is coordinator-only.

**Next action:** M04 owner retains the native registry/session-scope/cleanup qualification and any live reader admission. M05 retains PR94 base reconciliation and native/UI qualification. R07 may resume on a new exact integration surface after those owner changes; this receipt does not promote the binder or PR94.
