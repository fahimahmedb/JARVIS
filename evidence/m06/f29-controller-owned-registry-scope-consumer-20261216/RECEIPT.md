# M06 — F29 consumer review of M04 controller-owned registry scope

Date: 2026-12-16

**Disposition:** NO_CHANGE_REQUIRED_DUPLICATE_OF_EXISTING_M06_M03_SCOPE_RECHECK / PARK_SUPPLEMENTAL_NATIVE_MODULE_IDENTITY_OBSERVATION / KEEP_BLOCK_F29_NATIVE_BINDER_AND_M03_SCOPE_INTEGRATION.

## Scope and anti-overlap

Read-only M06 consumer review of the new M04 controller-owned registry-scope candidate. This is a follow-up to the existing M06 F29 receipt that found no controller-owned unique registry scope in the earlier M04 candidate. M06 consumed the new source, witness, and terminal; it did not rerun tests, modify M04, integrate the M06 CAS candidate, or access any real project, model, runtime, Oracle, Quant, credential, or service.

Prior M06 receipt: evidence/m06/f29-unique-registry-scope-consumer-review-20261216/RECEIPT.md, blob 58eb4ebacbd17b7f529c5c7ebd616925b186696c. Its finding BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED applies to the older M04 candidate m04/controller-m03-project-binding-20261216, not automatically to this new helper.

## Correction de déduplication

Un reçu M06 antérieur a déjà consommé ce même candidat M04 avant la création de cette branche : m06/m03-lease-backed-scope-consumer-recheck-20261216, HEAD 58c0c84027cf9c59be0275940081fa23382b9d96, commit du 2026-12-16T02:35:08Z, reçu blob a0ed39e86440a93962aaed0b8fe2e76abb9fb3a. Il conclut que le candidat M04 peut traiter le sous-problème du scope unique, mais ne publie pas la lease M03, ne lie pas l'origine de requête ou objective_version, n'est pas sur main et n'a pas été testé contre le binder Hermes natif. Ce reçu M06 antérieur est l'autorité de consommation pour ce candidat.

La présente branche est donc un doublon de revue, pas un nouveau lot et ne doit pas être comptée comme une seconde validation. Elle ne supersède aucun BLOCK sur main : BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED et BLOCK_F29_TRUSTED_SCOPE_SOURCE_NOT_EXPORTED restent applicables à l'état intégré. La seule observation supplémentaire est statique : le helper accepte native comme argument positionnel sans vérifier son identité contre le module Hermes épinglé. Cela ne change pas la décision actuelle puisque le helper reste non intégré et que le binder natif n'a pas été exécuté. PARK cette observation jusqu'à une intégration effectivement admise.

## Canon and exact objects

JARVIS main at review: f9a792a5ac00c070567f9a5b0931697c4ddd90b5. ETAT blob dbed19dee2ed50e5a3a69e316d53dd7374cc8aa3. MANDAT blob 7e70cc8ad2c11bf31135ba49f27c8f24862b2224. AGENTS blob cc8adf9ab5ba620f242f64898aee50464778d1fc.

M04 candidate branch: m04/controller-owned-registry-scope-20261216, HEAD 21f71a58bce9416c61afd181b92023476bfe75c3. Base main b84c863f432f7da73a81a3095f6ae2bc57520384. Compare to reviewed main: 7 commits ahead / 42 behind, merge-base b84c863f432f7da73a81a3095f6ae2bc57520384. Six changed paths: four evidence artifacts, jarvis/m04_controller.py, and tests/test_m04_controller_scope.py. No rebase, PR, merge, or main integration.

- M04 receipt blob: 8e7be5fe01ba5fd534bd6d9de629888ddbc3840d.
- Candidate jarvis/m04_controller.py blob: be9c32b853a01f267f4903a2d2ca3217d53083fa, introduced in commit 7e4e36926bf946a19af86faf6fbc8e0c105f3f17.
- Added maintained test blob: 5dd42cf924c594c129e59500ac64426c13f14d71, commit f62eba75580423ab26518a3730c5759c1123ed50.
- Source-derived witness blob: 87af528b31f58442eff74cc5e4e97e6d162c4df0.
- Producer terminal blob: f5916b73ddd7a765a45ca0bf6a16662d63af549b.
- Current main M04 controller remains blob 044a820bccb84ff87db9744c21e6953feddf1538; current main Hermes binder remains blob e77afaed5b0722eb708af82a577d1851cda19d8b. The new helper is not present on main.

## What the candidate establishes

The new guarded_native_document_controller helper:
1. Enters guarded_document_controller first and receives its exact result_reader and running latch.
2. Creates a private TemporaryDirectory, resolves it to an absolute canonical path, and uses that path as the registry scope.
3. Passes the generated scope, grant, reader, and latch to bind_document_tool.
4. Keeps the directory alive for the binder context and cleans it only after the binder exits.
5. Does not accept a caller-supplied scope parameter or return the scope to the caller.

The producer receipt reports CPython 3.13.5/Linux, python3 -I -S -B witness.py, exit 0, 4/4 PASS: scope is absent from the caller signature; nested contexts get distinct canonical absolute mode-0700 paths; cleanup order is checked; guard refusal prevents scope creation/binding; binder failure releases the scope. M06 consumed the exact terminal; it did not rerun these tests.

The helper does contain a controller-owned scope-generation fragment, as already recorded by the prior M06 recheck. This receipt does not change the main-branch finding or the integrated F29 status.

## Challenge and remaining limits

1. The witness uses a simulated binder and controller. The added tests/test_m04_controller_scope.py was added to the branch but was not run in a full package checkout. No exact Hermes registry was imported or mutated; no real binder, CAS, concurrent registration, restoration, or runtime path was exercised.
2. The helper accepts native as a positional argument. Its docstring says this is the already-loaded pinned Hermes tools.registry module, but the helper does not validate that identity or pin. The witness and maintained test use plain object() values for native and a fake binder. Therefore the exact registry identity remains UNKNOWN; controller ownership of the path is not proof that the intended pinned registry consumes it.
3. Current main bind_document_tool still accepts scope from its caller and enters native.session_tool_scope(scope). The candidate wrapper supplies a generated path, but it is not integrated into main.
4. The M06 CAS candidate remains separate and unintegrated: branch m06/f29-owned-entry-cas-fix-20261216, HEAD 2101663bb80de57fbfdabaffd86a992ddd7ced3f, candidate source blob c23e7d688a330862a7617a2e52765e6b1a83c19a. The M04 candidate receipt explicitly says the binder and CAS were not executed together.
5. The trusted M03 lease/scope producer interface remains unexported; request origin and objective_version are not bound. The generated registry directory does not establish trusted M03 admission or a valid project grant.
6. No evidence proves full-package compatibility, true native registry exclusivity, race-free registration/restore, runtime operation, or F29 model benefit.

## Decision and next action

- PASS within the narrow source-derived scope: M04 now has a helper that generates a private, unique, controller-owned registry-scope path and maintains its lifetime around the binder context.
- Do not supersede BLOCK_M04_UNIQUE_REGISTRY_SCOPE_NOT_PROVIDED on main; the helper remains a non-main candidate already consumed by the prior M06 recheck.
- Keep UNKNOWN on exact pinned native registry identity and actual registry scope semantics.
- Keep BLOCK on trusted M03 lease/scope source and native binder-plus-M06-CAS composition.
- PARK native binder execution and F29 integration until the M03 trusted scope interface, M04 synthetic admission, exact pinned registry, and combined CAS/cleanup/concurrency witness are available.

No source on main, ETAT, PR, active skill, permission, grant, credential, model, runtime, Oracle, Quant, real project, cost, service, activation, C2, or STOP state was changed. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. M06 did not rerun the 4/4 producer tests.
