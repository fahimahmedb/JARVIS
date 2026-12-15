# R07 — M02 accounting projection → M01 short-projection reader (DEV)

**Decision:** `PASS_SCOPE_M02_ACCOUNTING_PROJECTION_TO_M01_SHORT_READER_COMPOSITION` / `PARK_OPTIONAL_READER_ADOPTION` / `NO_CHANGE_REQUIRED_MAIN`.

## Canon and source identities

- Support branch created from `main` `bc37582186ef960a522cfbd4a88152d8d9c680c1`.
- At final verification, `main` was `3ca202f508731063f6580431a487838f0d1e69df`. The two commits after the support-branch base changed only `ETAT.md`; the M01 consumer blobs below remained unchanged.
- M02 producer source: branch `m02/native-no-tool-count-fit-20261215`, HEAD `6363dfb29d6ca4ef441e497028a9c11c940dcce2`, file `native_no_tool_chat_dev.py` Git blob `b2579e42ad59577c5e5261ef749af1127ee5c689`.
- Executed M02 function: `accounting_observation`, extracted from that pinned source; executed function excerpt SHA256 `ad6902337044e434984adaba91fff54c09d5c525c4c1a3fc42a0c29c40d0829f`. The full M02 source blob pin is the GitHub-returned blob above; the witness separately pins the executed excerpt.
- M01 consumer candidate: `tools/m01_context_accounting.py`, PR84 branch `m01/short-projection-diagnostic-20261215`, HEAD `8d134385cd4d9f8c95a4b21c48eefc76e5f8d9ed`, Git blob `5c99007f563698e59205cdbd79e186a72dd911b0` (recomputed by the witness).
- PR84 remains OPEN/DRAFT and is 1 commit ahead / 7 behind current main. M02 source branch is 10 ahead / 224 behind current main. Neither candidate is on main.
- Current-main M01 baseline remains `tools/m01_context_accounting.py` blob `f2b8667124f32f1c7d41c69c6ca197f0e7837395`; static source inspection confirms it has no `inspect_short_projection`. The existing `inspect_chat` baseline path remains available; this optional reader is not a current-main requirement.

## Reuse boundary

- Reuse the earlier M02 accounting-observation receipt (blob `682a4eb1814a3051cb99758e012c919826a484e0`) and M01 baseline comparator `#7718287231` / receipt `57033c87951afc83cad679963255e410d3ff0303`; their tests were not replayed.
- PR84's own receipt (blob `7b956a73a1fbbd711eaf1388aa12fa634e633e1b`, claim `#7719847269`) covers the optional reader with synthetic fixtures and explicitly has no actual new producer execution. This R07 lot adds only the missing composition: the exact M02 projection function's output is passed to the exact PR84 candidate consumer and its CLI.
- The separate PR83 timing-reader path already has its own M01 witness; it is not the deliverable of this lot and is not included in the final reproducer.

## Test actually executed

- Python 3.13.5, PID 1128; command `python -I -S -B witness.py`; exit 0; stderr empty; elapsed 0.247800 s.
- M02 `accounting_observation` generated a fixture projection from a synthetic response (64 prompt tokens, 2 completion tokens, 384 output budget, 365 response bytes).
- M01 PR84 `inspect_short_projection` consumed that projection and returned `SHORT_PROJECTION_CONSISTENT_UNQUALIFIED`. It correctly retained `qualified=false`, `request_pin_verified=false`, `response_pin_verified=false`; nested baseline status was `INSUFFICIENT_CONTEXT`.
- Adversarial consumer cases refused: expected-prompt mismatch, output over budget, counter divergence, non-stop finish, malformed pin, altered scope, `qualified=true`, zero/oversized response bytes, boolean expected count and zero budget.
- A 64,000-token fixture remained unqualified; nested result was `BLOCK_CONTEXT_ORACLE_MISSING`. A large count is not a context oracle.
- CLI: `--short-projection` returned exit 0 with the unqualified status; default mode returned exit 2 / `BLOCK_ACCOUNTING_MISSING_OR_INVALID`; mixed mode flags returned 2; duplicate JSON keys and non-finite JSON returned 2 / `BLOCK_RESPONSE_INPUT`.

## Limits and disposition

This was a pure-function/CLI composition using synthetic response bytes. No model, socket, HTTP request, Oracle host, real project, credential, permission, cost, activation or production runtime was touched. It does not prove prompt provenance, absence of truncation, model context capacity, response authenticity, quality or real mission usefulness. The consumer deliberately reports both hashes as unverified.

**PASS** is limited to the DEV candidate-to-candidate interface. **PARK** adoption of the optional reader until PR84 is reconciled onto current main and independently reviewed, and the M02 producer source is similarly integrated. **NO_CHANGE_REQUIRED** for current main: its existing baseline reader remains unchanged and this receipt identifies no defect in that path. Do not merge either candidate from this receipt; do not modify `main` or `ETAT.md`.

Next R07 action, only after the candidate source reaches main: rerun this consumer against current-main source pins; do not replay the M02 producer tests already covered by its receipt.

## Reproducer and terminal

Archive `reproducer.json.gz.b64` is a deterministic gzip JSON map containing `witness.py` and `terminal.log`. Extract the map and run `python -I -S -B witness.py`.

- Witness: 16,484 bytes; SHA256 `eb36d5b0a1255ae2d2141c6a18726aa9f6e246abbb8363842399c429094c36d2`.
- Terminal: SHA256 `cad6259c2bf56a03e44196bc97e68adfc2eca131cd9d2ba041cf050a46b4ad33`.
- Gzip archive: 5,158 bytes; SHA256 `6fe71cef06c7fc48c234e5ab684bac42940746b3a4647dab6fcb4bf6e1079fed`.
- Base64 file Git blob: `fc5b441acce9465c62b62127f7f96a1151045e32` (6,880 characters).

An earlier broad draft archive was replaced before terminal publication; the final archive content blob above was fetched back and its exact length and Git blob SHA matched the local artifact.