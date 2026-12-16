# M06 — F29 same-handler replacement CAS counterexample

Date: 2026-12-16

**Disposition:** `FINDING_SAME_HANDLER_REPLACEMENT_NOT_PROTECTED` / `FINDING_F29_CAS_TEST_MODEL_INCOMPLETE` / `PARK_NATIVE_BINDER_EXECUTION_PENDING_OWNED_ENTRY_CAS_AND_ADMITTED_DEV`.

## Canonical base and scope

- Main at branch creation: `f0c27834ae63bc7f685e2bde8942ed03d61c0b6e`.
- ETAT at that base: blob `0d623700e2e41e6c0e614b9c7da96c9fe708ac11`.
- Evidence-only branch: `m06/f29-same-handler-cas-counterexample-20261216`, created from that exact main commit.
- Prior M06 F29 candidate branch: `m06/f29-registry-cleanup-cas-dev-20261216`.
- Candidate source: `jarvis/hermes_document.py`, blob `738cbe954f2a28173828926a903860081f22e3de`.
- Exact candidate function fragment SHA-256: `78fb4783216a7617f5d6e137bbeb50f6ff591c36ddecf9e16f2523a7de6b5915`.
- Prior candidate test harness: blob `700bcc642c2fe355678d2bdd8d627c0e7f204108`.
- Pinned Hermes: commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, registry blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.

## Primary source facts

In the candidate binder, the registration snapshot is first captured after register, but the variable is overwritten in the cleanup finally block with a fresh snapshot. Cleanup checks only `entry.handler is handler`, then calls `restore_registration(current=entry)`. Therefore the CAS is against whichever ToolEntry is current at cleanup time, not necessarily the ToolEntry originally registered by this binder.

The exact pinned Hermes registry makes this distinction material:

- `register` lines 822–845 rejects a different toolset when override is false, but permits same-toolset re-registration and assigns a new `ToolEntry` to the slot.
- `restore_registration` lines 922–934 compares `target.get(name) is current` and removes only that exact entry when previous is None.
- Thus a caller that re-registers the same tool name and toolset with the same handler object but a changed schema creates a new ToolEntry B. The candidate binder snapshots B, passes its handler-identity check, then successfully CAS-removes B.

This is a conditional source-derived interleaving, not an observed production event. It requires another caller to mutate the same scope during the binder lifetime. The trusted controller's unique-scope exclusivity is still unproven; if it is enforced for the entire lifetime, the interleaving is excluded. The candidate itself does not establish that exclusivity.

Pinned source: https://github.com/NousResearch/hermes-agent/blob/750c82d8c6ea29fe0d431cd71d4baef86692eb64/tools/registry.py

## Executed counterexample

Command actually executed: `python3 -I -B -S /tmp/m06_f29_same_handler_cas_counterexample.py`.

Environment: CPython 3.13.5, Linux. Exit 0; 2 tests, 0 failures, 0 errors.

The test script embeds the exact candidate function fragment and checks its SHA-256 before execution. Its source-derived fake registry models only the pinned same-toolset re-registration and identity-CAS semantics; it is not a native Hermes import or runtime test.

Results:

1. Same handler + same toolset + new ToolEntry/schema: candidate cleanup removes the replacement. Counterexample reproduced.
2. CAS against the originally-owned ToolEntry: returns false and preserves the replacement. Expected safe identity behavior confirmed.

Artifacts:
- `counterexample.py` SHA-256: `2316d6f527cdbd14753de1734bd7cd3048de31f12bd87090ae24be6e9146a904`.
- `run.log` SHA-256: `deb5f760628f1db134076befe84fe4c7d6a1d92fcb5f866817c3b161394b4f47`.
- Exact source fragment SHA-256: `78fb4783216a7617f5d6e137bbeb50f6ff591c36ddecf9e16f2523a7de6b5915`.

## Challenge to the prior candidate test

The prior candidate harness blob `700bcc642c2fe355678d2bdd8d627c0e7f204108` has two fidelity gaps for this scenario:

- It sets `TOOLSET = "jarvis_document"`, while the candidate source sets `TOOLSET = "jarvis_m04_document"`.
- Its FakeRegistry.register rejects any existing same-scope name instead of modelling the pinned registry's allowed same-toolset re-registration.

These gaps do not invalidate the six reported tests for their covered cases. They explain why the same-handler replacement interleaving was not exercised.

## Minimal correction

Retain the original ToolEntry object captured immediately after registration (for example, `owned_entry`). During cleanup, snapshot the current slot only to detect absence/conflict; require that it is the exact `owned_entry`, then call `restore_registration(current=owned_entry)`. If the current slot contains any other ToolEntry, including one with the same handler object, preserve it and raise a cleanup conflict. Never replace the original ownership identity with a later snapshot.

Add regression coverage for same-handler/same-toolset re-registration, both before cleanup snapshot and between cleanup snapshot and CAS. Keep the existing six tests. No product-source patch was made in this evidence branch.

## Decision and limits

- `FINDING_SAME_HANDLER_REPLACEMENT_NOT_PROTECTED`: the candidate's CAS is not bound to the originally-owned ToolEntry.
- `FINDING_F29_CAS_TEST_MODEL_INCOMPLETE`: the current test fake does not model exact same-toolset re-registration or the source's toolset constant.
- `PARK_NATIVE_BINDER_EXECUTION_PENDING_OWNED_ENTRY_CAS_AND_ADMITTED_DEV`: native registry lock, alias bookkeeping, session overlay, concurrent thread behavior and trusted scope exclusivity remain untested.
- No native Hermes/JARVIS package import, network, credential, real project, Oracle, Quant, runtime, permission, STOP, cost, install, deployment, activation, main, ETAT, PR or active skill was changed.
- C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`.
- Physical activity of the prior M06 chat remains `UNKNOWN`; no quiescence is claimed. ETAT was not updated to avoid a second shared M06 writer while that activity is unknown.

**Next useful action:** implement the owned-entry identity check on a separate DEV branch, then test the candidate against the exact pinned registry in an admitted synthetic environment. Do not merge or activate it.
