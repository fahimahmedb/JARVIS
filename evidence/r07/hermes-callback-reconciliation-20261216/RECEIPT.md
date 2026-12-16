# R07 — callback-contract reconciliation for the exact Hermes addendum

Date: 2026-12-16  
Disposition: `SUPERSEDE_CALLBACK_SEAM_ONLY` / `REUSE_CORRECTED_SOURCE_DERIVED_RECEIPT` / `NO_CHANGE_REQUIRED_PRODUCT_CODE`

## Question

Does the later exact-Hermes integration addendum correctly compose the pinned M04 binder with the M04 candidate controller callback, or does it retain the earlier false signature mismatch?

## Fresh source evidence

- Current main at publication: `ff0c245efc52ba186ef590180c3d8ddd8d38bea1`; ETAT blob: `568b31ee2e0a3c9aac78de2378b07b3bd6ddc49d`.
- Exact M04 binder on that main: `jarvis/hermes_document.py`, blob `e77afaed5b0722eb708af82a577d1851cda19d8b`. At line 326, the binder calls `row=result_reader(grant,args)`.
- M04 candidate controller remains owned by M04: branch `m04/controller-m03-project-binding-20261216`, HEAD `5ae667f920f9b87b2d24045b61520e4eb854ec7d`; `jarvis/m04_controller.py`, blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`. At line 53, its callback is `def result_reader(request_grant, args)`.
- The R07 exact-Hermes addendum branch remains `support/r07-hermes-arg-validation-20261216` at `553c8faa8163406d484a23be68ff46e0001fd911`. Its addendum blob is `186387f96b20d1d29b9971cb105970623077ce5e`; its integrated witness blob is `80164d90e548bc7be9cd533b1003aea91e11ac77`.

## Material inconsistency

The exact-Hermes witness does not contain the pinned binder call:

- Its reduced `bind_document_tool` at line 521 calls `row=result_reader(args)`.
- Its controller callback at line 923 accepts two arguments: `(request_grant, args)`.
- It then reports direct wiring as `REFUSED_TYPE_MISMATCH_BEFORE_READ` and uses `partial(controller_read, grant)` for the nominal chain (lines 984 onward).

That is inconsistent with the exact pinned binder. The real binder supplies `grant,args`, which matches the controller callback directly. Pre-binding `grant` with `partial` would instead supply the grant twice.

Therefore the addendum's direct-mismatch result and its partial-adapted nominal callback composition are invalid for the actual M04 binder/controller seam. The addendum's exact Hermes registry component observations are not erased by this finding, but they do not prove the full callback composition as claimed.

## Existing corrective execution reused — not replayed

The separate R07 correction branch is `support/r07-m03-m04-m06-binder-signature-correction-20261216`, HEAD `de22db9053a4e42748c3603a2c392eb21fe7329c`.

- Corrective receipt: blob `0334833ad1f1db90b27a5418f6491e7163a54c29`.
- Minimal correction patch: blob `21bde28b5fba713034dcff709ff0bdf37c77d5e2`.
- The receipt records an executed CPython 3.13.5 source-derived retest: direct `result_reader(grant,args)` passed with one reader call; `partial(controller_read,grant)` was refused before reader access; the corrected synthetic M03-fixture → M04 controller → binder → Hermes ToolRegistry slice → M06 verifier composition passed in scope.
- That run was in isolated ChatGPT scratch, not a JARVIS checkout or authorized JARVIS DEV runtime. It used synthetic M03 scope, transport and reader fixtures; it did not import the full Hermes/JARVIS packages.
- M06 separately consumed the correction in issue comment #7755990042 and recorded `SUPERSEDE_PRIOR_FALSE_BINDER_SIGNATURE_MISMATCH_FOR_THIS_SEAM`; no full-checkout qualification was claimed.

No test was executed during this reconciliation. The correction's prior test was reused by exact receipt identity; the exact binder, candidate callback and contradictory addendum lines were freshly re-read from GitHub.

## Decision and limits

- Supersede only the callback-signature mismatch and the nominal callback-composition claim in the exact-Hermes addendum.
- Retain the exact Hermes `ToolRegistry` component execution only within its recorded scope.
- Retain the separate `dynamic_schema_overrides` exception finding for M02; it is not resolved by this callback correction.
- Keep full Hermes/JARVIS package import, real M03 trusted-origin provenance, real M04 controller/transport/reader, network, M06 full verifier import, T03, T04, C2 STOP and all admission gates unchanged.
- No product source, main, ETAT, PR, M04 owner branch, permission, service, STOP, cost, project, merge, activation or deployment was changed.

**Consumer:** M06 may reuse the corrected callback contract; M02 retains the separate dynamic-schema finding. M04 remains owner of its controller candidate. R07 does not promote or merge any candidate.

**Concurrency:** the latest observed R07 activity on the separate M04→M05 producer/consumer lot is issue comment #7756301054. This reconciliation does not claim the previous R07 chat has stopped and does not touch that active branch.
