# M06 — F29 registry cleanup CAS DEV candidate

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_F29_CAS_SOURCE_PATCH_AND_FRAGMENT_TEST_6_OF_6` / `PASS_SCOPE_PINNED_HERMES_CAS_API_RECONCILIATION` / `UNKNOWN_RUNTIME_NATIVE_REGISTRY_AND_SCOPE_EXCLUSIVITY` / `PARK_NATIVE_BRIDGE_EXECUTION_PENDING_ADMITTED_DEV`.

## Scope and permissions

Narrow M06 source-owner correction for the conditional same-scope cleanup race identified in the prior M06 review. The change is isolated to a new DEV branch. It does not register a tool in a live Hermes process, invoke a native handler, use Oracle/Quant, access a real project, or promote/integrate the candidate.

The M06 mandate covers the F29 expertise/tooling path. The correction uses an already-present API from the exact pinned Hermes registry and adds no dependency, privilege, service, credential, cost, or STOP exception. Native bridge execution remains parked until an admitted synthetic DEV environment with the exact registry is available.

## Canonical base and exact identities

- Main at branch creation: `31023f8ddf448fc22222b5a16a991926a0ac52c6`.
- ETAT blob at that base: `c4a4f3aaf5f8e4f37b74ea3fd48ecc5b7bef34b6`.
- Branch: `m06/f29-registry-cleanup-cas-dev-20261216`.
- Source before: `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Candidate source commit: `7fb7693982f252b522a795b29709da0689e1a9a9`; source blob `738cbe954f2a28173828926a903860081f22e3de`.
- Test harness commit: `6fa694937525967816e0fcdf8f7fd2b0158a0d0b`; test blob `700bcc642c2fe355678d2bdd8d627c0e7f204108`; test SHA-256 `a17d538e935403b80b9af4cb63ff6756303e86ac1fe608b578158f406e11337a`.
- Terminal commit: `405eedf9901acfe7ba54b16f23f0f06c550c8c2d`; terminal blob `92f43a56a4412bd68db1d30f9efe52a333b2452c`; terminal SHA-256 `513b2c2c434633ce6a5a5ea914e22ad04075522a493cad0213ee14fb3847e3d5`.
- Exact binder function fragment SHA-256 used by the harness: `78fb4783216a7617f5d6e137bbeb50f6ff591c36ddecf9e16f2523a7de6b5915`.
- Pinned Hermes commit: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`; upstream `tools/registry.py` blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`, method `restore_registration` lines 922–955.

Prior M06 review: commit `080ad972f9932dc0e380b4060d77609525622809`, receipt blob `a7165d8d082461342e138d4c037d815b56cc8ae4`.

## Minimal source correction

The prior code performed a non-atomic sequence: snapshot the scoped entry, then call unconditional `deregister(name, scope)`. In the pinned registry, `deregister` removes whichever entry is current at deletion time, not necessarily the object previously observed.

The candidate now:

1. Refuses before registration if `restore_registration` is unavailable (`NATIVE_DOCUMENT_CAS_UNAVAILABLE`).
2. On cleanup, does nothing if the slot is empty.
3. Raises `NATIVE_DOCUMENT_CLEANUP_CONFLICT` if the observed entry is not this binder's handler.
4. Calls `restore_registration(name, current=entry, previous=None, scope=scope)` and requires the exact boolean `True`; a failed compare-and-swap raises `NATIVE_DOCUMENT_CLEANUP_CONFLICT`.
5. Verifies the slot is empty after successful CAS; a remaining registration raises `NATIVE_DOCUMENT_CLEANUP_FAILED`.

There is no fallback to unconditional `deregister`. The local `active=False` latch is set before cleanup, so an escaped reference to this handler fails closed after context exit.

The upstream pinned implementation confirms that `restore_registration` compares `target.get(name) is current` under the registry lock and removes only that exact entry when `previous=None`. M06 inspected the source; it did not import or execute the native registry.

## Executed source-fragment DEV test

Command: `python -I -B -S tools/m06_f29_registry_cleanup_cas_dev.py`.

Environment: CPython 3.13.5, Linux. Exit 0; 6 tests, 0 failures, 0 errors.

The harness AST-extracts `bind_document_tool` and verifies the exact function-fragment SHA-256 above before executing it against a deterministic fake registry. The local scratch source file contained the exact extracted function fragment from candidate blob `738cbe...`; this is not a full package import.

Cases passed:

- normal exit removes the exact owned entry by CAS; the escaped old handler fails closed;
- exceptional exit still removes the owned entry;
- replacement B injected after snapshot A but before CAS is preserved and reported as cleanup conflict;
- replacement B already present at cleanup is preserved and reported;
- replacement B inserted after CAS is not deleted and the post-cleanup check reports failure;
- missing CAS API refuses before any registration.

The fake registry models the pinned method's identity-CAS contract but does not execute its lock, alias bookkeeping, native session overlay, or a real concurrent thread. These six tests qualify only the extracted binder source fragment and deterministic interleavings.

## Remaining limits and next action

- `PASS_SCOPE_M06_F29_CAS_SOURCE_PATCH_AND_FRAGMENT_TEST_6_OF_6`: source candidate and bounded fragment tests pass.
- `UNKNOWN_RUNTIME_NATIVE_REGISTRY_AND_SCOPE_EXCLUSIVITY`: no evidence that the actual runtime loaded this exact Hermes commit, and the trusted controller's unique-scope ownership for the entire context lifetime is not proven.
- `PARK_NATIVE_BRIDGE_EXECUTION_PENDING_ADMITTED_DEV`: next decisive test is the same cleanup matrix through the real pinned Hermes registry in an admitted synthetic DEV environment, including session-scope propagation and normal/exceptional exit. Do not use a real project or shared runtime.
- No native integration, F29 gain, live route, production, causal or expertise-transfer claim is made. The branch is not merged and no PR is opened.
- C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. F24 real restore and R8 admission remain unchanged.
- No main, ETAT, PR, skill, permission, model, runtime, Oracle, Quant, real project, credential, cost, activation or STOP state was changed. Evidence and candidate code are confined to this branch.
