# M05 DEV — path contract counterexample (2026-12-16)

Decision: `FINDING_M05_PATH_CONTRACT_GAP` / `PARK_PR94_CONTRACT_COMPLETION` / `NOT_NATIVE_DOM_QUALIFICATION`.

## Exact sources inspected

- Evidence branch created from `main` @ `e39d028587001fe3d127dddc77b7f9c504c0f224`.
- M04 producer `jarvis/memory.py` blob: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M04 `SAFE_NAME` definition in `jarvis/core.py` blob: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- M05 candidate PR: [#94](https://github.com/fahimahmedb/JARVIS/pull/94), OPEN/DRAFT, base `dev/m05-native-terminal-boundary-20261213` @ `cd93b92726967176acaf8b21e164db1eb5bcfa2e`, head `support/m05-projection-contract-bounds-20261215` @ `a3ad687f4aa13044a0423ad173d0680d9429dc24`.
- M05 consumer `m05-consultation-summary.ts` blob at that head: `52728b0d74aa43760636970346a125f04741cfd2`.
- M05 existing exact-parser receipt: commit `ac8b21f4a912e161a0d69fbf65e62a559753d55e`; its 4/4 nested-allowlist run remains reused, not repeated.

## Finding

M04 `_document_path` requires a non-empty path of at most 512 characters and requires every slash-delimited segment to match `SAFE_NAME = [A-Za-z0-9][A-Za-z0-9_.-]{0,100}`.

M05 `summarizeProjection` currently checks only that `path` is a non-empty string. `canDiscloseProjection` enforces exact field names but does not add a path length or segment check. Therefore the consumer accepts path values that the producer contract rejects. This finding does not establish a filesystem traversal primitive: the current M05 code is a presentation parser, and no path-opening action was tested.

## Test actually executed

Environment: Python 3.13.5, isolated local scratch.

Command: `python3 -I path-contract-counterexample.py`

Result: exit 0; 6/6 predicate cases passed. Cases: nominal path, maximum valid 512-character path, 513-character path composed entirely of valid segments, 102-character segment, `../secret`, and empty path segment. `python3 -I -m py_compile path-contract-counterexample.py` also exited 0.

This is a source-level comparison of the exact predicates extracted from the pinned M04 and M05 files. It is **not** an execution of `summarizeProjection`, the complete TypeScript module suite, React/Vitest, DOM, renderer, WebKit/Safari, simulator, or physical iPhone.

## Minimal correction

In the existing M05 candidate, mirror the M04 path length and per-segment `SAFE_NAME` syntax before reporting or raw-detail eligibility. Do not attempt to validate grant membership in the client; that remains a producer/authorization responsibility. Add a permanent negative test for each rejected form and a nominal positive control, then run the exact module suite on the corrected parser blob.

## Scope and limits

- Evidence-only branch; no parser, core, fixture, PR94, product, workflow, runtime, service, auth, permission, STOP, cost, installation, deployment, activation, Oracle, or Quant state changed.
- No native build or mobile environment was accessed.
- The four existing M05 blocks remain unchanged: `BLOCK_M05_BUILD_AUTHORIZED_PATH`, `BLOCK_LOCAL_BROWSER_POLICY`, `BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF`, `BLOCK_MOBILE_ENVIRONMENT_ADMISSION`.
- No prior staging, R3, or nested-allowlist test was replayed.
