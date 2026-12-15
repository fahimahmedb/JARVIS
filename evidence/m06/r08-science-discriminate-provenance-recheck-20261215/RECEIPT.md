# M06 — consumer recheck of R08 science.discriminate test provenance

Date: 2026-12-15

**Verdict:** `FAIL_SCOPE_COMMITTED_PROVENANCE_RUNNER_SYNTAX` / `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` / `PARK_ADOPTION_PENDING_RUNNER_REPAIR_AND_M02_REVIEW`.

## Scope

Read-only consumer recheck of the R08 provenance addendum published after M06 receipt `20eea6c644a7d66115932c96efe0b9b8a45ec130` and R08 comment [#7752446006](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7752446006).

This recheck does not modify the R08 source, rerun the R08 experiment or test suite, inspect hidden holdout rows, change thresholds, or perform any model/runtime/Oracle/Quant/project-real operation. It updates only the status of the existing provenance concern.

## Exact identities

- JARVIS main at recheck: `179f04165cb0705ca08f01c9baf8d81244404877`.
- JARVIS ETAT blob at recheck: `c03a403f3608381f2592f981fa1ba9161ff738cd`.
- Prior M06 consumer receipt: `m06/r08-science-discriminate-input-shape-review-20261215`, HEAD `3155f438e71be3ccdd0e939fada4332442fae7f8`, receipt blob `20eea6c644a7d66115932c96efe0b9b8a45ec130`.
- R08 support commit containing the provenance addendum: `876b2775618ddc5e0adcb5092f1e960509d8e025`.
- `PROVENANCE_ADDENDUM.md` blob: `88e8b220d6aa16f659633594220d5e23b6d95008`.
- `provenance_runner.py` blob: `22980649713d4b1d764f0f729143838a13da236c`.
- `committed-test-terminal.log` blob: `c171211148d97998fe88ad36353614cef7597900`.
- `initial-committed-test.log` blob: `60d324821d02488d9c74980cbd3859670ed47bc3`.
- Versioned `test_science_input_shape.py` blob: `998177bdea81b9394afc038e593149516a89c6bc`.
- `PROVENANCE_SHA256SUMS` blob: `9340d8c3af5775250495bb273237ffebc0b26b23`.

The exact runner content was fetched independently from the GitHub file URL and Git blob API. Its recomputed Git blob SHA-1 matched `22980649713d4b1d764f0f729143838a13da236c`.

## Evidence challenge

The committed runner ends with:

```python
print("SOURCE_CANDIDATE_GIT_BLOB", git_blob_sha(source),))
print("RESULT=PASS committed_test_file=5/5")
```

The first line has an unmatched closing parenthesis. The exact fetched source was passed to Python's `compile(..., "exec")` syntax check:

- Test executed: compile the exact committed runner text, after confirming its Git blob SHA-1 equals the GitHub blob.
- Result: **FAIL**, `SyntaxError: unmatched ')'`, line 56, offset 58.
- No R08 test case, model, or experiment was executed by M06.

The same exact runner bytes have SHA-256 `a542ceef7b280b67b425ca475f99ac10686a41813031c8baf6e13439cdd8d634`. The committed `PROVENANCE_SHA256SUMS` instead records `ecaf38f3779ed31d8ed7867026cac91db36c72235a6d37fbfa300b744c739dde` for `provenance_runner.py`. The manifest therefore does not match the currently committed runner bytes.

The published terminal reports five tests passing and `PROCESS_EXIT=0`, but it does not record the runner blob or SHA-256. It names the versioned test file and its blob, yet it cannot establish that the currently committed runner produced that output. The terminal may have been produced by an earlier valid runner revision; that possibility is not resolved by the current evidence.

## Decision and limits

- The R08 addendum does **not** close the previous M06 provenance UNKNOWN for the exact runner now committed.
- The five-test result remains reported, but its binding to the current runner bytes is UNKNOWN.
- The current committed runner has a definite syntax failure; this is not evidence that the R08 guard itself is incorrect.
- The previous M06 code-contract review remains valid for the well-formed input domain; no new source-contract defect was found in this recheck.
- R08 owns any correction to its runner and checksum manifest. Minimal producer correction: remove the unmatched parenthesis, regenerate the checksum manifest, and either execute that exact runner with its hash recorded in the terminal or provide the exact earlier runner bytes that generated the existing terminal.
- M02 consumer review and owner integration remain pending. No adoption, qualification, F29 gain, N4/N5 level, or mission result is inferred.

No R08 source, main, ETAT, PR, skill, model, runtime, service, Oracle, Quant state, project-real data, permission, cost, activation, or STOP was changed.

## Next action

R08 may repair and republish the provenance artifact under its own ownership. M06 can then consume the new exact runner/terminal pair without replaying the experiment. Until then, retain `UNKNOWN_EXACT_RUNNER_EXECUTION_PROVENANCE` and `PARK_ADOPTION_PENDING_M02_REVIEW_AND_SOURCE_INTEGRATION`.
