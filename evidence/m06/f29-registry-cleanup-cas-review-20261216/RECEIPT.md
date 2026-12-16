# M06 — F29 native registry cleanup CAS review

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_M06_F29_PINNED_REGISTRY_API_RECONCILIATION` / `FINDING_CONDITIONAL_NON_ATOMIC_SESSION_TOOL_CLEANUP` / `NO_CHANGE_REQUIRED_TO_F29_CANDIDATE_SKILL` / `PARK_NATIVE_BINDER_EXECUTION_PENDING_CAS_CORRECTION_AND_ADMITTED_DEV`.

## Scope and anti-overlap

Read-only M06 consumer review of the existing F29 `bind_document_tool` lifecycle. This is a new, narrow cleanup-concurrency check, not a replay of the prior R07 FIND_MANY composition witness, not a native Hermes test, and not a review of hidden corpus/holdout material.

No product source, active skill, main, ETAT, PR, model, runtime, project, credential, permission, STOP, cost, or activation state was changed. The previous M06 F29 consumer receipt remains the basis for the already-completed function-level FIND_MANY composition.

## Exact source identities

- JARVIS main immediately before this evidence branch: `96195db35b1f5fdc9ee4fe76880913005af80ae5`.
- JARVIS `jarvis/hermes_document.py`: blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, lines 291–368.
- Prior M06 R07 FIND_MANY consumer receipt: `evidence/m06/f29-find-many-r07-consumer-recheck-20261216/RECEIPT.md`, blob `440b917b3c443c2e6c7d1ab3569970d4fd69f6e3`.
- Pinned upstream Hermes commit: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Pinned upstream `tools/registry.py`: blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`, lines 778–955.

## Static source finding

JARVIS `bind_document_tool` currently performs this cleanup sequence in its `finally` block:

1. Set the local `active` flag to false.
2. Read `registry.snapshot_registration(TOOL_NAME, scope=scope)`.
3. If the returned entry's handler is this binder's handler, call `registry.deregister(TOOL_NAME, scope=scope)`.
4. Check whether any registration remains.

The pinned Hermes registry confirms:

- `snapshot_registration` returns the local slot entry under the registry lock.
- `deregister(name, scope=...)` obtains the lock and deletes the *current* `target[name]`; it accepts no expected-entry identity.
- `register(..., scope=...)` writes a new `ToolEntry` under the lock.
- `restore_registration(name, current, previous, scope=...)` is an available compare-and-swap operation: under the same lock it returns false unless `target.get(name) is current`; with `previous=None`, it removes only that exact entry.

The binder's docstring says the controller must provide a unique scope. The binder validates that the scope is an absolute normalized path and differs from the profile scope, but it does not itself establish a unique per-session lease or prevent another trusted registry caller from mutating the same scope. The M04 project-binding consumer receipt does not demonstrate the native binder/registry lifecycle or prove scope uniqueness.

## Conditional counterexample

If a same-scope registration can be replaced between the binder's snapshot and its later `deregister` call:

1. Binder snapshots its own entry A.
2. Another registry caller removes A.
3. That caller registers a newer entry B under the same name and scope.
4. Binder calls unconditional `deregister(name, scope)`; Hermes removes the current entry B, not the previously observed A.

This is a source-derived interleaving, not an observed production event. It is reachable only if the caller's unique-scope precondition is not maintained or another actor can mutate that same scope concurrently. If exclusive unique-scope ownership is proved for the entire context lifetime, this interleaving is excluded.

## Executed model check — not a native test

A minimal local state model reproducing the exact operation order and registry semantics was executed:

- Unconditional cleanup after A→B replacement: `unconditional_deregister_removed_replacement=True`.
- CAS cleanup with `restore_registration(current=A, previous=None)`: returned `False` and preserved B.

This model check validates the interleaving logic only. It did **not** import or execute the pinned Hermes registry, JARVIS package, `bind_document_tool`, a native handler, or a concurrent runtime. No native test is claimed.

## Minimal correction and next admissible verification

The minimal source-owner correction is to replace the snapshot-then-unconditional-`deregister` pair with the pinned registry's atomic `restore_registration(TOOL_NAME, current=entry, previous=None, scope=scope)`. If compare-and-swap returns false, preserve the current entry and surface a cleanup conflict when a replacement remains; never fall back to unconditional `deregister`.

When an admitted synthetic DEV environment with the exact pinned Hermes registry is available, test:
- normal and exceptional context exit remove the exact owned entry;
- a same-scope replacement between snapshot and cleanup is preserved and reported, not deleted;
- handler calls after `active=False` fail closed;
- session-scope propagation and cleanup are exercised through the real native registry.

The unique-scope ownership contract must be supplied by the trusted controller; this review does not grant that authority or establish it.

## Decision and limits

The finding does not change the F29 candidate skill or the prior R07 function-level result. Keep `PARK_NATIVE_BRIDGE_EXECUTION` and live-route adoption parked until the cleanup boundary is corrected or exclusive scope ownership is proven, and the exact native bridge test is run in an admitted synthetic DEV environment. No model admission, real project, M03 STOP authority, or production capability is inferred.

C2 remains STOP/NON_EXECUTED. N4/N5, F24 real restore, F29 gain, R8 and all existing gates remain unchanged. No independent formal QA review is claimed.

## Consolidation note

This evidence-only branch is intentionally not merged and does not update `ETAT.md`. The physical activity of the prior M06 chat remains UNKNOWN; avoiding a second concurrent M06 writer takes precedence over editing the shared canonical status. The receipt is available for the single active M06 holder to reconcile after the handoff is established.
