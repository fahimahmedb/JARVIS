# Transverse — Qwen busy-slot guard review

Date: 2026-12-16
Role: Ingénieur transverse
Disposition: `FINDING_QWEN_TOOL_GATE_ACCEPTS_BUSY_SLOT` / `BLOCK_SLOT_BUSY_STATE_NOT_GUARDED` / `PARK_REAL_RUNTIME_AND_INTEGRATION`

## Exact subject and reconciliation

- Evidence branch base: `main@d74c6419e160170af6c64847ea28f0296b097237`.
- Current main at final reconciliation, confirmed by the repository commit list: `ae25b54853aacdf1358b1e760df16dea86d2c007`.
- Main advanced eleven commits after the evidence branch base; compare shows changes confined to `ETAT.md` (+58 / -1) and one separate M05 evidence receipt. Neither overlaps this branch's four files under `evidence/transverse/m02-qwen-slot-idle-check-20261216/`.
- Current main `ETAT.md` blob: `509b9d6d3f8c3111c2dde022fad9f24ef0214cd8`.
- Current main `tools/qwen_tool_gate.py` remains blob `2af1b1073dba519e8b8397772f849052c594fd7d`.
- M02 candidate: `m02/qwen-current-main-reconciled-guard-20261216` @ `59e965afa5d1cf06c60555d3804304b017b27295`.
- Candidate source blob: `9bdafafe0aae5e95a4bcf35544f2454ac0a04842`; exact `check_slots` source function fetched at lines 69–74.
- No rebase, PR, merge, or main write was performed.
- M02's candidate review comment #7758601850 is scoped to the four-addition/one-deletion patch; this finding concerns an unchanged helper behavior outside that diff.

## Finding

The exact `check_slots` helper validates list shape, one dictionary entry, and `n_ctx >= 64000`, but never reads `is_processing`. The caller `run()` proceeds from `check_slots(slots)` to its completion loop without another slot-busy check.

Official llama.cpp server documentation describes `GET /slots` as returning per-slot processing state and includes `is_processing` in the response example. It also documents `?fail_on_no_slot=1` as returning HTTP 503 when no slot is available:
https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md

## Test actually executed

- Environment: CPython 3.13.5, Linux 6.18.64 x86_64.
- Command: `python3 -I -S -B witness.py`, run from the isolated directory containing the exact committed witness; Git blob readback matches `149b55bc003fa7c21909e95177524544af3baf23`.
- Fixture A: one slot, `n_ctx=65536`, `is_processing=false` → ACCEPTED.
- Fixture B: one slot, `n_ctx=65536`, `is_processing=true` → ACCEPTED.
- Exit: 0. No HTTP, local model, Qwen inference, Hermes, process, service, Oracle, Quant, credential, or project runtime was touched.
- Witness SHA-256: `cd8f9c9a7f813d81a618b8566b42ca8ab21f7892a69c8e482f9157ec932f9d9d`.
- Terminal SHA-256: `afd5655f263ef9f8c506c5ff004fd25ffebe8d9c4f8a6a74e75b8f7c215125ad`.
- `sha256sum -c SHA256SUMS`: 2/2 OK; local Git blob IDs for witness and terminal match the exact remote blob readback.

## Scope and limits

This is a pre-existing guard gap, not a regression introduced by M02's narrow shape/recursion patch. It establishes that the helper accepts a busy-slot fixture; it does not establish that a real slot was busy or that a live collision occurred. The exact deployed llama.cpp version was not pinned in this review, so confirm that version's `/slots` contract before adopting the check.

Minimal handoff to M02: decide whether the canary must fail closed unless `is_processing` is exactly `false`; use `fail_on_no_slot=1` if supported as an additional observation. Neither a status snapshot nor that query is an atomic exclusion against a later caller, so any real run still requires its already-admitted external reservation/coordination. Do not create a new lock or change runtime admission from this review.

No M02 source/test, main, ETAT, PR, service, permission, STOP, C2, Oracle, Quant, runtime, threshold, cost, activation, merge, or promotion was changed. C2 remains `STOP / NON_EXECUTED`.
