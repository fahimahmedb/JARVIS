# R07 — M04 GitHub transport → M06 transferred receipt (DEV)

**Verdict:** `PASS_SCOPE_R07_M04_GH_TRANSPORT_TO_M06_TRANSFER_DEV_ONLY`  
**Adoption:** `PARK_ADOPTION` — no product change or promotion.

## Lot and isolation

A new R07 composition lot, distinct from the parked R07 M02→M01 accounting-projection lot (#7737681160). It consumes the M04 candidate transport interface without modifying PR93, M04 source, M06 source, `main`, or `ETAT.md`.

- Base `main`: `18377efba072ab86415e91659278559b4da1b136` (2026-12-15 14:48:34Z).
- M04 candidate: PR93 remains OPEN/DRAFT/non-merged; branch `m04/gh-executable-integrity-20261215`, HEAD `d5a59d6c21efc32f4fc1f8f014e8419e19528838`.
- M04 candidate source blob: `jarvis/github_document.py` `201bf543f07f6ecaa1555d3f6cbc095ae30ecdda`.
- Other source pins are recorded in `source-pins.json` inside `witness.tar.gz`.

## Test actually executed

Fresh process: `python3 -I -S -B witness.py`, Python 3.13.5, Linux Chat runtime; exit 0, stderr empty. The scratch directory was explicitly removed and absence asserted.

Observed output:
- Nominal composition: source-pinned M04 `GhReadOnlyGet` candidate → `GitHubDocumentReader` → M04 Git page contract → M06 `inspect_transferred_receipt`; exact synthetic blob and quote accepted; `controller_coverage=COMPLETE_VERIFIED`, `claim_status=UNKNOWN`, `authority_granted=false`.
- Same-length page mutation rejected: `DOCUMENT_COVERAGE_SEGMENT_HASH`.
- Revocation at the final M06 freshness check rejected: `TRANSFER_AUTHORITY_NOT_CURRENT` after four callback checks.
- Unsupported GitHub API endpoint rejected: `GH_ENDPOINT_NOT_GRANTED` before child spawn.
- 9 fake child GET calls in the nominal path; 14 total across nominal and counterexamples.

## Exact scope and limitations

This is a **function-level composition witness from source-pinned excerpts**, not a full package import, full-checkout test, native Hermes registry run, authenticated GitHub read, or product E2E. The relevant M04/M06 functions and page contract were transcribed into the isolated witness from the recorded blobs; dependency contracts are local. The upstream `_load("citations")` loader was not run: its `quote_in_evidence` helper was replaced by the exact helper excerpt from the pinned upstream `sources.py` blob.

The GitHub boundary is a local fake `gh` executable returning one synthetic ref/commit/tree/blob graph. The `GH_TOKEN` value is the literal `SYNTHETIC-ONLY-NOT-A-REAL-CREDENTIAL`; the child verifies that value and performs no network request. The current/STOP callback is a fixture, not a real controller or authority source.

Therefore this PASS is limited to the composition contract and the tested refusal cases. It does **not** qualify PR93 globally, prove the complete package wiring, authenticate a real source, admit a credential, or change M04 T03/T04. M04's full-checkout regression and independent review remain with their owners. No M06 adoption, activation, merge, or runtime use is inferred.

## Reproduction and integrity

- Witness: `witness.py`, 29,459 bytes, SHA-256 `2bf04c5fd1d64593027d171ac75b01907d89a537e1a33a101121e8d875b0b9db`.
- Terminal: `terminal.log`, 578 bytes, SHA-256 `83f5967a5a70966e7c189049346e1bdc331c4cf0b47808afe9a0f37d950f2dc6`.
- Evidence archive: `witness.tar.gz`, 9,736 bytes, SHA-256 `17703c40514e17592798f5db02becabbd5f9a3e6e72e279bb22471d548be6072`. Contains the witness, terminal output and source/limitation manifest.

No real network, real credential, Oracle, model, real project, service, or activation was used; no additional cost incurred. No product code, PR, `main`, or `ETAT.md` changed. No STOP was lifted and no blocked or masked request was replayed.

**Next consumer action:** M04 completes its own full-checkout regression and review of PR93. R07/M06 may consume this bounded evidence only as a function-level composition result; any real route remains blocked until its own admission and exact permissions exist.
