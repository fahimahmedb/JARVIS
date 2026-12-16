# M05 DEV — path contract counterexample and correction (2026-12-16)

Decision: `FIXED_DEV_ONLY` / `BLOCK_FULL_MODULE_SUITE` / `NOT_NATIVE_DOM_QUALIFICATION`.

## Exact sources inspected

- M04 producer `jarvis/memory.py` blob: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M04 `SAFE_NAME` definition in `jarvis/core.py` blob: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- M05 candidate PR [#94](https://github.com/fahimahmedb/JARVIS/pull/94), OPEN/DRAFT, base `dev/m05-native-terminal-boundary-20261213` @ `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Before correction: PR head `a3ad687f4aa13044a0423ad173d0680d9429dc24`, parser blob `52728b0d74aa43760636970346a125f04741cfd2`.
- After correction: PR head `f32e0d388da4791db02c70da07659f62b798b318`, parser blob `3731b4306767f8c4592f65c8c0a6f54d77aedb56`; new integration test `path-contract.test.mjs` blob `b987bf081fc69e0f15547f0f7fac106290346374`.

## Finding and correction

M04 `_document_path` requires a non-empty path of at most 512 characters and every slash-delimited segment to match `SAFE_NAME = [A-Za-z0-9][A-Za-z0-9_.-]{0,100}`.

The previous M05 parser only required a non-empty string. The candidate now uses `validDocumentPath` before summary generation; this also makes `canDiscloseProjection` fail closed because it first calls `summarizeProjection`. The client does not attempt to verify grant membership; that remains a producer/authorization responsibility.

## Tests actually executed

- Python 3.13.5: `python3 -I path-contract-counterexample.py`, 6/6 predicate cases passed, exit 0. The 513-character counterexample uses individually valid segments; the 512-character positive boundary is also tested.
- Python syntax: `python3 -I -m py_compile path-contract-counterexample.py`, exit 0.
- Node.js 22.16.0: `node --experimental-strip-types --test path-guard-helper.test.mjs`, 3/3 helper tests passed, exit 0. This executes the extracted TypeScript helper module, not the full parser.
- TypeScript 5.8.3: `tsc --noEmit --strict --target ES2022 path-guard-helper.ts`, exit 0.
- `node --check path-contract.test.mjs`, exit 0. This checks syntax only; it does not execute the integration test.

## Remaining qualification

The new `path-contract.test.mjs` integration tests are added to PR #94 but have **not** been executed against the full `m05-consultation-summary.ts` module. The complete TypeScript module suite, React/Vitest, DOM, renderer, WebKit/Safari, simulator and physical iPhone remain unqualified. PR #94 remains OPEN/DRAFT and unmerged.

## Scope and limits

- Evidence-only branch. No native build, mobile environment, browser, renderer, runtime, service, auth, permission, STOP, cost, installation, deployment, activation, Oracle or Quant state changed.
- The four existing M05 blocks remain unchanged: `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`.
- No prior staging, R3, or nested-allowlist test was replayed.
