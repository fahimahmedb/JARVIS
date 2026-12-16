# M05 — path contract integration test

Date : 2026-12-16  
Verdict : `PASS_SCOPE_M05_PATH_CONTRACT_INTEGRATION_TEST` / `PARK_PR94_FULL_RECONCILIATION_AND_NATIVE_DOM`.

## Identity

- Evidence branch : `dev/m05-path-contract-integration-receipt-20261216`.
- Parent evidence branch : `dev/m05-path-contract-guard-review-20261216` @ `7267c6b263fe907c1076352d1c8485e5bcdb7b66`.
- Subject PR : #94, OPEN / DRAFT / NOT MERGED.
- Exact subject branch : `support/m05-projection-contract-bounds-20261215` @ `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`.
- Parser blob : `3731b4306767f8c4592f65c8c0a6f54d77aedb56`.
- Test blob : `b987bf081fc69e0f15547f0f7fac106290346374`.
- Fixture blob : `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.
- All three local scratch Git blob IDs were recomputed and matched the GitHub values before execution.

## Test actually executed

Command : `node --experimental-strip-types --test path-contract.test.mjs`  
Runtime : Node `v22.16.0`  
Exit : `0`  
Result : 3 tests, 3 pass, 0 fail, 0 skipped.

- Nominal path and maximum valid 512-character path accepted.
- 513-character path rejected even though each segment is individually valid.
- 102-character segment, `../secret`, empty segment, absolute path, non-ASCII segment and newline segment rejected.

Raw TAP output is preserved in `result.log`. SHA-256 : `ade60abf5090565392e64c34e0732b8c354d9478f4cc04d9ee2da328a41e165c`.

## Scope and limits

- This closes only the previously unexecuted path-contract test for the exact parser/test/fixture blobs above.
- Node's built-in TypeScript stripping was used; this is not a TypeScript static typecheck.
- No full package test, PR merge/rebase, React/Vitest, DOM, renderer, WebKit/Safari, simulator or iPhone test.
- No path was opened; no server authorization or grant membership was tested.
- PR94 remains OPEN/DRAFT and unmerged. `PARK_PR94_FULL_RECONCILIATION_AND_NATIVE_DOM` remains.
- No main/ETAT, PR94 code, runtime, service, auth, permission, STOP, cost, installation, deployment or activation was modified.
- All four M05 BLOCKs remain unchanged. C2 remains STOP / NON_EXECUTED.

## Next action

The coordinator may reconcile this receipt into ETAT. Any PR94 integration/review remains separate from this source-slice test; native renderer and iPhone qualification still require their existing admissions.
