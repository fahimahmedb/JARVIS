# M04 — composition candidate: controller-owned scope + Hermes entry CAS

**Verdict:** PASS_SCOPE_M04_M06_FRAGMENT_COMPOSITION_15_15 / PARK_NATIVE_REGISTRY_AND_PACKAGE_REGRESSION / BLOCK_TRUSTED_M03_ADMISSION / UNKNOWN_SAME_SCOPE_ACTOR_EXCLUSION.

## Canonical base and exact source pins

- New DEV composition branch: m04/controller-owned-registry-cas-composition-20261216.
- Branch base: main @ a40c9a76508f0b7defc8661a3606370dad1afe4b. At final verification main is 881833bdc61f3c2ba280eb3d455889241faa8d4d; composition branch snapshot is 836be464f27fc8e620ca9edb989538af1c6d64be, 27 ahead / 20 behind with merge-base a40c9a76508f0b7defc8661a3606370dad1afe4b. Main-side canonical updates remain separate; no rebase or merge was performed.
- M04 controller candidate: m04/controller-owned-registry-scope-20261216 @ 21f71a58bce9416c61afd181b92023476bfe75c3; jarvis/m04_controller.py blob be9c32b853a01f267f4903a2d2ca3217d53083fa; maintained lifecycle test blob 5dd42cf924c594c129e59500ac64426c13f14d71.
- M06 binder candidate: m06/f29-owned-entry-cas-fix-20261216 @ 2101663bb80de57fbfdabaffd86a992ddd7ced3f; jarvis/hermes_document.py blob c23e7d688a330862a7617a2e52765e6b1a83c19a; source receipt blob e83c00bf331d6d45978d60a8155d7594b480f09a.
- Pinned Hermes registry: NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64; tools/registry.py blob cdb33762d9fdf370ddba65d7f7445e7403ab9d7f. Static inspection confirms register writes under the registry lock and restore_registration performs an identity comparison under that lock.
- Main source before composition: m04_controller.py blob 044a820bccb84ff87db9744c21e6953feddf1538; hermes_document.py blob e77afaed5b0722eb708af82a577d1851cda19d8b.
- The M04 controller delta adds only the TemporaryDirectory/Path/binder imports and guarded_native_document_controller. The existing guarded_document_controller body is unchanged.
- The M06 binder delta adds CAS availability refusal, captures the exact ToolEntry after registration, checks handler/toolset/schema identity, and CAS-cleans only that exact entry. Its public signature and result_reader(grant,args) call shape are unchanged, so the M04 controller call is compatible.
- Combined branch copies these exact candidate files and the existing M04 lifecycle test. No main write, PR, rebase, merge or promotion.

## Composition witness actually executed

- Runtime: CPython 3.13.5, Linux 6.18.64 x86_64, UID/EUID 1000.
- Command: python3 -I -S -B /mnt/data/m04-registry-cas-composition-20261216.py.
- Exit 0; 15/15 PASS.
- Nominal registration and projection; live callback; CAS cleanup of the owned entry; temporary scope directory survives until binder cleanup and is then removed; escaped handler fails closed.
- Nested controller contexts generate distinct scopes, coexist in separate session overlays, clean the inner scope without deleting the outer, then clean the outer.
- A foreign replacement in the owned slot is preserved and reported as NATIVE_DOCUMENT_CLEANUP_CONFLICT.
- Missing CAS API refuses before registration; no registry entry remains.
- Witness SHA-256: b6a0e9ae920dbe6bae590f0bded4a59f4924b01100c2ee7ec497ce4311990f08.
- Terminal SHA-256: ab8d14a2402e23f7581e700fd8b845b86b74c7a9e0c8d7d87782d757f7e10093.

## Exact scope and limitations

The witness composes source-derived M04 controller and M06 binder fragments with a fake registry implementing the relevant scope-map, registration and identity-CAS semantics. The outer guarded_document_controller is stubbed to supply only a synthetic projection and a boolean callback. This is not an import of JARVIS or Hermes; the actual native registry, native session overlay, full package, maintained M04 test, and M06 regression suite were not executed in this composition lot. Existing M04 4/4 and M06 9/9 fragment receipts are reused, not rerun.

The exact pinned Hermes registry source confirms restore_registration exists and compares entry identity under its lock. That is source evidence, not proof of actual runtime import or behavior. The M06 receipt's same-scope actor limitation remains: a hostile in-process actor able to reuse the exact same scope/handler/schema before the first ownership snapshot is not ruled out by the fake registry test. The controller does not accept a scope parameter and does not yield the scope to the caller/model; TemporaryDirectory generates a fresh private path for each context. This narrows the caller-controlled collision path but does not prove isolation from arbitrary same-process code.

No M03 trusted lease source is wired; is_running in this witness is synthetic. Request origin and objective_version remain unbound. No real model, credential, GH_TOKEN, gh binary, network, process child, project, Oracle, Quant, service, permission, STOP, cost, deployment or activation was touched.

C2 remains STOP/NON_EXECUTED; T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION; N4/N5 remain BLOCK. The full ELF loader closure and credential handoff remain blocked.

## Next action

On an exact authorized checkout, run the combined branch's maintained M04 controller-scope tests, binder regression, and full M04 package suite against the exact pinned Hermes registry. Then prove trusted M03 lease wiring and request-origin/objective-version binding separately. Keep native execution, credential handoff, PR, merge and promotion parked until those proofs exist.
