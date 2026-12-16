# M06 — F29 find_many source alignment (16 December 2026)

**Verdict:** PASS_SCOPE_M06_F29_FIND_MANY_SOURCE_SLICE_DEV / NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_PRODUCT_SOURCE / PARK_F29_MODEL_ABLATION_AND_ACTIVATION_PENDING_ADMISSION.

## Scope and authority

Independent M06 evidence-only review of the existing F29 receipt-verification skill candidate. Separate from the F01/C11 R08 consumer review. No active skill, product source, runtime, model, tool registry, controller, permission, grant, threshold, corpus, project, Oracle, Quant service, STOP, cost, installation, deployment, or activation was changed. No model evaluation or real-project access was attempted.

The prior candidate is in PR #28, branch relay/m06-coverage-reuse-dev-20261213, HEAD 40f3b5b9136cbcce03728f99a74cb5ed9c11b103. PR #28 remains OPEN/DRAFT, 48 commits, 66 evidence files, 403 commits behind current main at comparison time, mergeability UNKNOWN, no reviews. Its candidate skill blob is 486d74b7c5712d8c886bd9a8dfe87f3d5599a795. PR #28 was not rebased, modified, merged, or closed.

## Exact current source identities

Current main at review base e39d028587001fe3d127dddc77b7f9c504c0f224 (16 December 2026 02:10:14Z):

- jarvis/hermes_document.py blob e77afaed5b0722eb708af82a577d1851cda19d8b.
- jarvis/memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56.
- jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601.
- docs/oracle/reuse/CAPABILITES.md blob 292b90a097f14dd2f5811b6e38d1507a2f32f4c2, F29 row at line 38.

The source blobs were fetched from GitHub at these identities. The local harness executed the relevant function slices transcribed from those fetched blobs; it did not import or execute the full package.

## Source finding

The prior candidate described only index and find. Current source also supports find_many:

- _request accepts exactly one of index, find, or find_many; find_many must be a list of 1–4 distinct valid queries.
- bind_document_tool advertises minItems=1, maxItems=4, uniqueItems=true, and query length 1–128.
- document_result returns a separate searches result for each query in input order and checks the running/STOP guard before each search.
- valid_document_query rejects empty/overlong strings, control characters, DEL, and surrogate code points.
- document_matches is case-sensitive (line.find), reports one first occurrence per matching line, retains at most the last three matching lines in file order, and reports matching_lines, shown, and omitted as line counts. An omitted=0 result does not mean all occurrences on a line were shown.
- Each excerpt is bounded (up to 240 characters, with up to 60 characters before the first match); page indices refer only to pages overlapping that excerpt, not the entire source line.
- controller_coverage=COMPLETE_VERIFIED describes controller-side verification of the full blob; model_coverage=EXCERPTS_ONLY is the model-visible limit. These are not interchangeable.

The candidate was minimally revised to document the supported find_many mode and these limits. No active skill or source code was edited.

## Challenge / counterexample

Synthetic source-slice fixture "alpha alpha" returns one match on the line at column 1, with matching_lines=1, shown=1, and omitted=0. This is a concrete counterexample to interpreting omitted=0 as occurrence-level exhaustiveness. A second fixture with five matching lines shows only lines 5–7, in file order, with omitted=2.

## Executed verification

Python 3.13.5 on Linux x86_64; isolated invocation python3 -I -B alignment_test.py, exit 0. Output:

    PASS_FIND_MANY_REQUEST_CONTRACT 2 accepted shapes; 8 refusal cases
    PASS_SEARCH_SEMANTICS last-three-lines; first-hit-per-line; case-sensitive
    PASS_OMITTED_ZERO_IS_NOT_OCCURRENCE_EXHAUSTIVENESS
    PASS_SKILL_SOURCE_ALIGNMENT 8 required disclosures
    PASS_SCOPE_M06_F29_FIND_MANY_SOURCE_SLICE_ONLY

Exact local artifact identities:

- SKILL-CANDIDATE.md: 2,523 bytes, SHA-256 7c7e7ec900476f791d5b3af04d2c25d17bc7fa5c3f117af6eb324ff8a21a6e45, Git blob 6c7f91e8219a93a529c81d9fa4618584b025eedd.
- Local-only alignment_test.py: SHA-256 96e63a6f068b69d14594961c1eaba75b0bf83e8f365005ed598a69620ba8f243. The script is not included in this evidence branch; the source-slice test output and exact source pins are preserved here.
- alignment_test.log: SHA-256 05b060877cae36a724a96bcf43d0aa002b7b5821062e119f7cab7117eeb36fc1, Git blob 5de9d38d58addea89331b2230ad03dbdac9431a4.
- alignment_test_red.log: SHA-256 f4772056101b3289b5b35e7b462fb905e6390f23a362bfc58d83e5709545ca35, Git blob c48108a93ff19ec12dd5c9b033c7bab1c36ec4ea. This preserves the first harness attempt: its first two behavioral checks passed, then a candidate-text assertion failed because the expected literal omitted Markdown backticks. This was a test-harness assertion mismatch, not a source or product failure; the assertion was corrected and the isolated rerun above passed.

## Decision and limits

NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL_OR_PRODUCT_SOURCE. Keep the revised candidate evidence-only and inactive. No gain in F29, expertise, transfer, model quality, N4/N5, or end-to-end behavior is established. This test is a source-slice DEV witness only; no full package, native registry, controller, real model, final corpus, independent oracle, or human review was run. No independent reviewer is claimed.

PARK_F29_MODEL_ABLATION_AND_ACTIVATION_PENDING_ADMISSION: resume only when the existing M02 evaluation path, independent oracle, frozen criteria, and required admission are available. Compare baseline and candidate with identical model/runtime/tools/rights/corpus/guard/budget and pin the exact resolved package and rendered body. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK. No STOP or permission was changed.
