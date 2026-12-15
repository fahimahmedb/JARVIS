# M06 — consumer recheck of R08 science.discriminate provenance V3

Date: 2026-12-16

**Verdict:** `PASS_SCOPE_V3_RUNNER_SYNTAX_AND_HASH` / `PASS_SCOPE_V3_TERMINAL_HASH` / `UNKNOWN_V3_RUNNER_WITNESS_MATERIALIZATION` / `PARK_SOURCE_INTEGRATION_AND_ADOPTION`.

## Scope

Targeted follow-up to M06 provenance challenge #7752660384 and M02 V2 consumer review #7752830173. Only the V3 helper/manifest corrections and the runner's committed input dependency were checked. No R08 experiment, test suite, benchmark, model, selector, holdout or source integration was replayed.

## Exact identities

- JARVIS main at recheck: `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`.
- M06 source review branch base: the main SHA above.
- R08 support branch: `support/r08-science-discriminate-input-shape-20261215`, HEAD `4806855b8ad8aec3ca5392332dbc3a85f0f3c5c9` (R08 reconciliation #7753272475; V3 artifacts unchanged since #7753051006).
- R08 V3 addendum blob: `e9bc0da933d5bb30a2755c67ed097b54f0de4f77`.
- V3 runner blob: `309e28d9fb5e69c884dac9a65b3da8cfd7ef7499`.
- V3 terminal blob: `4adab318db8b569b49f12f52b19a73d1f0f7f0c5`.
- V3 manifest blob: `fd867668207ad4bf41cdcb1b1627bf593dd4a818`.
- Compressed witness archive blob: `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7`.
- Committed regression test blob: `998177bdea81b9394afc038e593149516a89c6bc`.
- Helper extraction log blob: `da9555aa04dffb758e70fa1d62d654261337b5fe`.

## Checks actually performed by M06

1. Fetched the exact V3 runner text and parsed it with Python `ast.parse`: PASS.
2. Recomputed the Git blob SHA-1 and SHA-256 of that exact runner text:
   - Git blob SHA-1: `309e28d9fb5e69c884dac9a65b3da8cfd7ef7499`, matches GitHub and addendum.
   - SHA-256: `935f4347ff794f5ed9e0559f8edce1d2695bc0ba9d65ddf39bc44b99cada73cf`, matches `PROVENANCE_SHA256SUMS_V3`.
3. Recomputed the SHA-256 of the exact V3 terminal text: `fe7eb43e36073a7dc7b76e32a33a4cb2249b53fa36dea8a3911b67a08d8ebe0f`, matches the V3 manifest.
4. Inspected the committed branch tree and fetched `witness.py` by exact path:
   - `witness.py`: NOT_FOUND (404).
   - `witness.py.gz.b64`: present, blob `34d8f814ce88ce076e5e2fa48b8c352a402ca8b7`.
5. The exact runner executes `spec_from_file_location(..., ROOT / "witness.py")` and immediately calls `exec_module(witness)`. It does not decode `witness.py.gz.b64`.
6. Executed a bounded packaging reproduction in a temporary directory: placed the exact runner and an archive-named file in the directory, deliberately did not create `witness.py`, then ran `python -I -B -S provenance_runner_v3.py`. Result: exit 1 with `FileNotFoundError` while importing the witness; no test cases started. This is a dependency check, not an execution of R08 tests.

## Challenge and interpretation

The V3 fixes are real:
- The runner syntax and both V3 SHA-256 entries match.
- The V3 terminal hash matches its manifest.
- The addendum pins the helper fragment separately (`b87b73c18389157c0b8dd3d2f1ace903921c953e`) and the corrected runner asserts that fragment identity.
- The historical V1/V2 issues are superseded by V3; they are not carried forward as open defects.

One narrow reproducibility gap remains. The older R08 receipt documents the extraction command `base64 -d witness.py.gz.b64 | gzip -d > witness.py`, so the missing file may have been generated in the producer worktree before the V3 runner ran. However, the V3 terminal does not record that preparation command or the decoded witness SHA-256, and the runner itself does not materialize or hash-check the archive. Therefore the V3 5/5 result remains **reported and plausible**, but M06 cannot prove from the committed V3 command/terminal pair that the runner was invoked with the required `witness.py` bytes.

This is not evidence that the five tests failed or were not run. It is an incomplete binding between the committed runner, compressed witness and recorded invocation.

## Minimal producer action

R08 should either:
- supplement the terminal with the exact archive-decode command, the decoded witness SHA-256 and the subsequent runner invocation as one ordered execution record; or
- make the runner consume the committed archive itself and verify the decoded witness hash before import.

No test rerun is requested by M06 if the original execution's exact preparation record or generated witness bytes can be supplied. Do not change the R08 source candidate or reinterpret the V3 5/5 result. M02 remains the consumer for the input-type contract; source integration/adoption remains with R08/M02.

## Limits and no-effects statement

No R08 test, benchmark, selector, holdout, source code, main, ETAT, PR23, model, runtime, Oracle, Quant, real project, permission, cost, activation or STOP was changed or exercised. No hidden holdout was read. The M06 branch is evidence-only.

**Next action:** retain `UNKNOWN_V3_RUNNER_WITNESS_MATERIALIZATION` until R08 supplies the exact pre-run materialization evidence; then consume that evidence without replaying the experiment.
