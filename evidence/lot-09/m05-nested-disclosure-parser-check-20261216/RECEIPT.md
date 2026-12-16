# M05 DEV — nested projection allowlist parser test (2026-12-16)

Decision: `PASS_SCOPE_M05_NESTED_ALLOWLIST_PARSER_ONLY` / `NOT_NATIVE_DOM_QUALIFICATION` / `PARK_NATIVE_DOM_EXECUTION`.

## Identity and isolation

- Evidence-only branch: `dev/m05-nested-disclosure-parser-check-20261216`.
- Base: current `main` observed at `9fab1e3595730b6a4aa22f0b73afe411f3c2c236`.
- Exact parser source copied from the M05 reconciliation evidence at commit `57444148e919ea0986ab1c29e8a028b7d867da3c`, local `git hash-object` verified as `52728b0d74aa43760636970346a125f04741cfd2`.
- Exact fixture copied from the same evidence commit, local `git hash-object` verified as `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.
- Test file: `nested-allowlist.test.mjs`, blob `5999b02c2b6b693506687dbfe5c94e829fd755ec`.
- Raw TAP output: `run.log`, SHA-256 `5bba79450c4bab5617ce7a5227523c0b79eb0a6379afd79d4e2941a21e80c92a`.
- No product, parser, core, view, fixture, PR94, workflow or permission file was changed. Only this evidence directory is added on the branch.

## Test actually executed

Environment: Node.js `v22.16.0`, Node built-in test runner, isolated local scratch. No package installation, download, network request, service, host project or privileged access.

Command:

```sh
node --experimental-strip-types --test nested-allowlist.test.mjs
```

Result: exit 0; 4 tests, 4 passed, 0 failed, 0 skipped, 0 cancelled, 0 todo. TAP duration: 291.873968 ms.

Cases:
1. Exact pinned fixture remains reportable and raw-detail eligible (positive control).
2. An unknown enumerable `capture` field on a search object leaves the sanitized summary reportable but makes `canDiscloseProjection` false; the sentinel is absent from the summary.
3. An unknown enumerable `capture` field on a match object has the same fail-closed raw-detail result; the sentinel is absent from the summary.
4. An own enumerable JSON-style `__proto__` key on a nested match cannot bypass the exact-field allowlist; the sanitized summary remains reportable and raw-detail disclosure is false.

The test exercises the exact parser module and exact fixture blobs above. The core import in the parser is type-only and is removed by Node's type stripping; this is not a full TypeScript build.

## Limits and next action

- This proves parser-level summary sanitization and raw-detail eligibility only. It does **not** execute React, Vitest, DOM, renderer build, WebKit/Safari, simulator or physical iPhone.
- It does not prove that the rendered host text or raw-detail button is hidden; those remain native UI assertions.
- The existing nested-disclosure DOM candidate remains `NOT_EXECUTED`; the approved renderer/fixture handoff and mobile-environment admission remain BLOCK. Do not execute the evidence directory directly or rename a fixture to force a test pass.
- PR94 remains a separate OPEN/DRAFT candidate; no rebase, merge, integration or promotion was attempted. The previous 34/34 exact-parser suite and 10/10 M04 witness cross-check were reused as existing evidence, not rerun.

No STOP changed or lifted; no access, permission, auth, runtime, service, cost, deployment, activation, real-project access or Oracle/Quant operation was changed.

Next action: run the actual React/Vitest/DOM suite only after the distinct review, approved renderer/fixture handoff and mobile-environment admission are in place; keep WebKit/Safari, simulator and physical-iPhone qualification separate.
