# M06 — F29 owned-entry cleanup CAS correction

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_OWNED_ENTRY_CAS_SOURCE_FRAGMENT` / `PASS_SCOPE_9_SYNTHETIC_REGRESSION_TESTS` / `UNKNOWN_NATIVE_REGISTRY_SCOPE_EXCLUSIVITY` / `PARK_NATIVE_BINDER_EXECUTION`.

## Canonical base and exact source

- Main at branch creation: `f0c27834ae63bc7f685e2bde8942ed03d61c0b6e`; ETAT blob `0d623700e2e41e6c0e614b9c7da96c9fe708ac11`.
- DEV branch: `m06/f29-owned-entry-cas-fix-20261216`; no PR or merge.
- Source before correction: main blob `e77afaed5b0722eb708af82a577d1851cda19d8b`; prior CAS candidate blob `738cbe954f2a28173828926a903860081f22e3de`.
- Corrected source: `jarvis/hermes_document.py`, blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`.
- Corrected function-fragment SHA-256: `e7426c5d3c97bda5af41eeae7e74866390971ad46831926fb89896d5dcea8f80`.
- Prior M06 counterexample receipt commit: `67e0d3528e207921aacb7ea7309a04d138eac592`.
- Pinned Hermes registry: commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.

## Minimal correction

The candidate now retains the exact ToolEntry captured immediately after registration and a separate ownership-confirmed flag. It checks handler, toolset and schema object identity before marking the entry owned. At cleanup it refuses if the current slot is not that original object, then invokes CAS against the original object rather than a fresh snapshot.

A failed registration cannot cause cleanup of a foreign entry: if ownership was never confirmed, a non-empty slot raises a conflict and is preserved.

## Executed tests

Command actually executed: `python3 -I -B -S /tmp/m06_f29_owned_entry_cas_regression.py`.

Environment: CPython 3.13.5, Linux. Exit 0; 9 tests, 0 failures, 0 errors.

The test script embeds the corrected function fragment and asserts its SHA-256 before executing. The fake registry models only the pinned same-toolset re-registration and identity-CAS semantics; it does not import the native Hermes registry or JARVIS package.

Nine cases passed:
1. Normal cleanup removes the originally-owned entry.
2. Exceptional cleanup removes the originally-owned entry.
3. Same-handler/same-toolset replacement before cleanup is preserved and reported.
4. Same-handler replacement between cleanup snapshot and CAS is preserved and reported.
5. Different-handler replacement is preserved and reported.
6. Replacement inserted after CAS is not deleted; cleanup reports failure.
7. Missing CAS API refuses before registration.
8. Failed registration preserves a foreign entry even when it carries the same handler object but a different toolset.
9. An escaped handler fails closed after context exit.

Artifacts:
- Regression script SHA-256: `21fec1424ea1cd23fb7520038cd56c85b18abb8664c97dcbd25b12ca1133de21`.
- Run log SHA-256: `e25777433d96d49d01d98d47b70649feda9845e2953e5a3e019b76baf0c654f4`.
- Corrected function SHA-256: `e7426c5d3c97bda5af41eeae7e74866390971ad46831926fb89896d5dcea8f80`.

## Residual challenge and limits

The exact Hermes register implementation permits same-toolset re-registration and writes a new ToolEntry; restore_registration compares object identity under its lock. The correction protects replacements after the first owned-entry snapshot and checks the schema/toolset at acquisition.

The native registry API does not expose an atomic register-if-absent receipt. A same-scope actor able to reuse the exact same handler and schema objects between register and the first snapshot could still be indistinguishable from the binder's registration. Therefore trusted unique-scope exclusivity for the whole context lifetime remains a required controller precondition and is not proven here.

No native Hermes import, native session overlay, lock/alias behavior, real concurrent thread, package suite, model, network, credential, real project, Oracle, Quant or runtime was exercised. This is a DEV source-fragment correction, not native integration or F29 qualification.

No main, ETAT, PR, active skill, permission, STOP, cost, service, runtime, activation, Oracle or Quant state was changed. C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`. Prior M06 chat activity remains `UNKNOWN`; no quiescence is claimed and ETAT is not updated while a second shared M06 writer cannot be ruled out.

**Next useful action:** test this corrected source through the exact pinned Hermes registry in an admitted synthetic DEV environment and prove the controller's unique-scope exclusivity. Keep native bridge execution and adoption PARK until then.


## Final re-reconciliation

At the final canonical probe, main HEAD was `ff0c245efc52ba186ef590180c3d8ddd8d38bea1` and ETAT blob was `568b31ee2e0a3c9aac78de2378b07b3bd6ddc49d`. The evidence branch HEAD before this addendum was `ab7db8254ad991e5447f37de68452fdeaeff3bf2`.

Compare main HEAD → evidence branch: `diverged`, 7 commits ahead / 1 behind, merge base `f0c27834ae63bc7f685e2bde8942ed03d61c0b6e`. The single main-side commit after the branch base is the M05 R3 ingress-floor status update; the branch remains isolated. No rebase, merge, PR or main write was performed.

The previous M06 chat's physical activity remains `UNKNOWN`. The branch receipts are durable evidence, but no global quiescence is claimed. ETAT was deliberately left unchanged to avoid a second shared M06 writer while the prior thread cannot be observed.
