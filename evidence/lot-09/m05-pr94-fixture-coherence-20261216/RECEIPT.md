# M05 — PR94 current-parser qualification and fixture-coherence correction

Date: 16 December 2026

Verdict: `PASS_SCOPE_M05_CURRENT_PARSER_STRICT_TYPESCRIPT_AND_64_SOURCE_TESTS`.
Separate disposition: `NO_CHANGE_REQUIRED_TO_PARSER_FOR_THE_SEVEN_PREEXISTING_FIXTURE_FAILURES`.
This receipt is not a native, browser, runtime or production qualification.

## Subject and source identity

- PR #94 remains OPEN/DRAFT and unmerged.
- PR head used as the immutable starting point: `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c`.
- PR branch: `support/m05-projection-contract-bounds-20261215`.
- PR base: `dev/m05-native-terminal-boundary-20261213` (historical; not reconciled or rebased).
- This isolated candidate branch was created from that exact PR head: `m05/pr94-fixture-coherence-20261216`. PR #94 itself was not updated.
- Current parser: `evidence/lot-09/m05-native-terminal-boundary-20261213/consultation-native-test-reconciliation-dev/m05-consultation-summary.ts`, blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`.
- Type source: `m05-consultation-core.ts`, blob `3199bb1029367c2a2d446aaf3c827e304f358c06`.
- Fixture: `fixture.json`, blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`.
- R07 fixture: `r07-projection.json`, blob `23ceecb840435bb2d10b76d58b74192d1b6ac917`.
- Test blobs on this candidate:
  - `bounds.test.mjs`: `7e5cd2bf4f41d5c4aacefdd8aa8c95cca9d1a9e3`
  - `producer-contract.test.mjs`: `c29ccbd295c0e8bb570a4ead1732a4b611b109cd`
  - `summary.test.mjs`: `ee3998b4483f6bfae130e4043579077d929c224c`
  - `segment-geometry.test.mjs`: `e52522c7fe4de47d22d1c492994cbfcffa690e7e`
  - `excerpt-window-lines.test.mjs`: `74e71ae6dbc3700212dfa94b749969d059b0b238`
- The separate `path-contract.test.mjs` blob `b987bf081fc69e0f15547f0f7fac106290346374` was not included in this run; its full-parser integration test remains NOT_EXECUTED in the existing M05 state.

## Initial failure and counterexample

The five unmodified test files (original blobs: bounds `e0f38cef6163f52fba709ffb5fa17ad0ae3dd828`, producer `6815e9bc4d076b4642914da38b3ef1b7bfadc4ba`, summary `de618301e577cae837b9857fb9e57ea4a79ea9ad`, segment geometry `e52522c7fe4de47d22d1c492994cbfcffa690e7e`, excerpt-window-lines `74e71ae6dbc3700212dfa94b749969d059b0b238`) produced 56/63 PASS and 7 FAIL against the current parser.

The exact same seven named failures were reproduced against the historical parser blob `52728b0d74aa43760636970346a125f04741cfd2`. That historical blob was reconstructed from the current parser by reversing only the path-guard delta; its local `git hash-object` exactly matched the historical remote blob. The compare from `a3ad687f4aa13044a0423ad173d0680d9429dc24` to `5c10589d4ce4f1b090fd0d11d3ca7a5db040137c` confirms the parser change is only the path-segment guard (17 additions / 1 deletion); it does not modify the cross-query geometry logic that rejects those fixtures.

The seven failures therefore predate the current path-guard change. Inspection identified inconsistent synthetic fixtures: tests mutated one query while retaining unrelated matches whose line/byte coordinates contradicted the mutated query, and one hostile-string positive fixture retained a stale truncated flag. This is a test-fixture defect, not evidence that the path guard introduced a parser regression.

## Minimal correction

Only test fixtures and test descriptions changed; no parser or core source changed.

- Bounds tests now use internally coherent byte/line positions for four distinct queries, three returned matches, and the five-query negative case. They distinguish four returned matches (invalid) from four total matching lines with only the last three shown (valid).
- Producer-contract tests isolate the single query under test instead of retaining unrelated matches from the multi-query base fixture. Query-length, page-span and UTF-8 limits are unchanged.
- Summary tests use consecutive line/byte positions for the omitted-prefix case, isolate the hostile-string query, and explicitly mark its complete short excerpt as not truncated.
- No acceptance threshold, producer limit, parser predicate or expected fail-closed behavior was weakened.

## Executed strict TypeScript check

Scratch: `/tmp/jarvis-m05-pr94` in the Chat-classic local tool environment.

Observed environment:
- Node.js `v22.16.0`
- TypeScript `5.8.3`

Exact command:

```sh
tsc --noEmit --target ES2022 --module ESNext --moduleResolution Bundler --lib ES2022,DOM --strict --skipLibCheck m05-consultation-core.ts m05-consultation-summary.ts
```

Actual result:
- Exit code: `0`
- Diagnostics: none
- stdout/stderr: empty
- SHA-256 of empty stdout/stderr: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`

Before execution, local `git hash-object` values matched the exact remote parser and core blobs above. No dependencies were installed.

## Executed source-test suite

Exact command:

```sh
node --experimental-strip-types --test summary.test.mjs bounds.test.mjs producer-contract.test.mjs segment-geometry.test.mjs excerpt-window-lines.test.mjs
```

Actual result:
- Exit code: `0`
- Tests: `64`
- Passed: `64`
- Failed: `0`
- Duration: `595.604412 ms`
- Full stdout/stderr SHA-256: `abe2d4df654408f1e162bdffbc3e6c5b29c7cdab97ddcf3cc9c848ed22ea6afa`
- Reproducible summary artifact: `suite-summary.log`, blob `9b1deab1376520d0723c1a3078318a4badd82ef7`, SHA-256 `93ed01cc03770c79c5a2f13528ea5a0eccff81c03809b8146af01b63d43012da`.

The run uses the exact current parser/core and the exact fixture/R07 fixture blobs above. The five test files were fetched from the PR head, corrected locally without changing assertions or limits, committed to this isolated branch, then the suite was run again against those exact candidate test contents.

## Scope and limits

- This is a strict no-emit TypeScript check and a five-file source-level Node test suite only.
- It is not a full repository build, React/Vitest suite, DOM/rendered hit-area test, renderer build, browser/WebKit/Safari test, simulator test or physical iPhone test.
- It does not qualify transport, authentication, logout/revocation, STOP/reprise, grant membership, runtime, native installation, endurance or production behavior.
- No project source other than the three test files was modified. No service, workflow, permission, credential, network call, Oracle, Quant-Trade state, cost, installation, deployment, activation, merge or promotion was touched.
- PR #94 remains OPEN/DRAFT and unmerged. This branch is a test-only candidate from the historical PR head; no rebase, merge or PR update was attempted.
- Existing M05 blocks remain: `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`. C2 remains `STOP / NON_EXECUTED`.

## Decision and next action

Keep the parser unchanged for this finding. The seven original failures are pre-existing fixture inconsistencies; the corrected fixtures preserve the original contract and produce 64/64 PASS on the exact current parser.

PARK integration until the PR base and M04 producer contract are reconciled and the independent review/admission steps are satisfied. The next integration decision belongs to the authorized PR owner/reviewer; this receipt does not authorize native build, renderer handoff, mobile-environment admission or activation.
