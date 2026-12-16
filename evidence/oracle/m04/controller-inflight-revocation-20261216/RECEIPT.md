# M04 DEV — in-flight callback revocation and reader lifetime

Date: 16 December 2026.

**Verdict:** `PASS_SCOPE_M04_INFLIGHT_REVOCATION_AND_REFERENCE_LIFETIME` / `NO_CHANGE_REQUIRED_TO_CONTROLLER_SOURCE` / `PARK_NATIVE_TRANSPORT_AND_PACKAGE`.

## Exact subject

- Evidence-only branch: `m04/controller-inflight-revocation-20261216`, based on current main HEAD `1bd73702ba8a622f3626773f309a7bc0490bb520`.
- Controller source: commit `818c6cec17eed67036c3ae216749eecbb2691e5f`, `jarvis/m04_controller.py`, Git blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`.
- Projection source: current main at `1bd73702ba8a622f3626773f309a7bc0490bb520`, `jarvis/hermes_document.py`, Git blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Controller candidate branch remains separate and unintegrated: `m04/controller-m03-project-binding-20261216`, recorded HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`; compare to current main is diverged, 16 ahead / 58 behind at the pre-M05 comparison. No rebase or merge performed.

## Executed witness

- Runtime: CPython 3.13.5, Linux x86_64, isolated scratch.
- Exact controller Git blob SHA-1 recomputed; exact `_request` and `document_result` function bodies extracted from the pinned projection source.
- Two synthetic in-flight cases:
  1. Reader attempts the next transport call after context exit: the shared revoked latch rejects it before any transport side effect.
  2. Reader returns a local synthetic document after context exit: the projection's post-read guard rejects it before page projection.
- In both cases: callback returns `Refusal(DOCUMENT_REVOKED)`, no data is returned, the escaped callback remains fail-closed, the closure's reader cell is `None` at context exit, and the active reader/transport are collectible after the in-flight callback unwinds.
- Mutation control: removing only `revoked.set()` from the controller's `finally` block allows the in-flight local-return case to return the synthetic page after context exit. This demonstrates that the witness discriminates the revocation latch.

## Limits

- Fake reader and fake transport; no actual `GhReadOnlyGet`, `Popen`, child-process cancellation, native Hermes registry, full package suite, real credential, GitHub request, network, real project, Oracle or Quant.
- No secure memory erasure, OS-level STOP/quiescence, credential isolation, admission, T03 or T04 qualification is established.
- No product source, permission, STOP, service, runtime, cost, activation or admission changed.
- `BLOCK_M04_SOURCE_READER_COMPATIBILITY` remains open; T03 remains `NON_EXECUTED`; T04 remains `BLOCK_REAL_M04_ADMISSION`.

**Next admissible step:** execute the maintained full M04 suite and native Hermes registry test only when the exact full checkout and authorized DEV environment are available. Keep the Hermes bridge and real-project access PARK.
