# R07 — M04 FIND_MANY → M06 native receipt verifier (DEV)

Date: 2026-12-15

**Verdict:** `PASS_SCOPE_R07_M04_FIND_MANY_M06_VERIFIER_FUNCTION_COMPOSITION` / `NO_CHANGE_REQUIRED_TO_M04_M06_SOURCE` / `PARK_FULL_BRIDGE_AND_LIVE_ROUTE_ADOPTION`.

## Decision and scope

R07 performed an independent, evidence-only function-level composition of the exact M04 search producer contract and the M06 `verify_find_many_receipt` consumer. This lot is distinct from the prior R07 M03→M04→M05 producer chain and the prior R07 M05→M06 transferred-receipt/controller-binding challenge. Those receipts were not replayed.

The test builds the model-facing `searches` list by applying the exact M04 `document_matches` fragment in controller-captured query order, then passes that complete result and the exact controller query list to the exact M06 verifier fragments. M06 reconstructs the ordered batch from the complete verified pages and binds the quote to the selected query.

This closes a narrow gap left by the current M06 source-fragment witness: that witness checks per-query ordering and M04 `document_matches`, but does not execute the M06 `verify_find_many_receipt` function. This R07 test executes that function-level producer/consumer path.

It does **not** execute the actual `jarvis/hermes_document.py` bridge loop, Hermes native registry, full JARVIS package, model, or a live project. It is not end-to-end integration, runtime activation, admission, or a F29 performance/quality result.

## Exact source identities

- Main at source read: `da8ee71bb17528155e2f21024c300ca080f60068`.
- Main at evidence-branch base: `b8dd3adf2baa0ab94072c6f33811ac6b47fecf11`. After publication, main advanced to `8e50c6d2e98a5b4d53e62f69b2888a9ff00dcfed` and then `f8ee9b5da6d17bc3e2e6ff9926df93fb29605b3f`. The six tested source blobs were re-read at final main HEAD `f8ee9b5da6d17bc3e2e6ff9926df93fb29605b3f` and remained identical. No rebase or merge was performed.
- Current M06 candidate branch at read: `m06/f29-receipt-skill-find-many-20261215`, HEAD `0c792c6ea45bc1c38975e350836c357ccd0fb426`; candidate SKILL blob `b170451286f397649d48e80483413222d910f8e2`. This skill is evidence-only and was not activated or executed as a model skill.
- M04 `jarvis/memory.py`: blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M04 `jarvis/core.py`: blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
- M06 `tools/m06_l10_native_find_dev.py`: blob `b378c99e4814f1982f9f681756fd27730f98653a`.
- M06 `tools/m06_l10_transferred_receipt_dev.py`: blob `e494599e204e6dbd5f1a30ae8210a467f2412a6a`.
- M06 `tools/m06_l10_receipt_dev.py`: blob `c6dad37397d7aa2853b3b05822baff6bb5d619f8`.
- M06 `tools/recovered_skill_guards.py`: blob `33bf7ffaeac5e7147f5584022d64919c3bed4c21`.
- Upstream citation helper `sources.py`: blob `e824ef56bb7b4092e82c80af9cac0c957abd2caf`, SHA-256 `0c216e29e092faedcaa1ebae129db15dfc100465169490704b3628446db96788`; manifest blob `f74b68036915ae1d359068860e4eebada03d9fe6`, release `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.

Full source pins are in `source-pins.json`.

## Executed witness

- Witness: `witness.py.gz.b64` (base64-encoded gzip of the UTF-8 Python script).
- Uncompressed witness SHA-256: `dfc925a0e151706a829546a4aced2ccea713bf455d729c0cb8b30459796393e4`.
- Gzip SHA-256: `19d63f39330fb00dd82ca2ea3c11ebd3aa6e6afd6b45471114fa27ab8375ca01`.
- Runtime: Python 3.13.5, `Linux-6.18.64-x86_64-with-glibc2.41`.
- Command: `python3 -I -S -B witness.py`.
- Result: exit 0; **10/10 cases PASS** (1 nominal, 9 expected refusals).

The exact M04 fragments executed are `pinned_document_from_bytes`, `document_page`, `verify_document_pages`, `valid_document_query` and `document_matches`. The exact M06 fragments executed are `verify_find_many_receipt`, `_verify_search_receipt`, `inspect_transferred_receipt` and `inspect_receipt`. The exact upstream `quote_in_evidence` fragment was used; the `_load("citations")` loader was replaced by a local stub returning that exact function after its source SHA and release manifest identity were verified. No claim is made that the full upstream loader executed.

### Positive case

A synthetic two-page document was searched with four distinct queries. M04 returned four ordered search results; M06 accepted the exact ordered batch and selected quote. The result retained:
- `controller_coverage=COMPLETE_VERIFIED`;
- `model_coverage=EXCERPTS_ONLY`;
- `claim_status=UNKNOWN`;
- `authority_granted=false`;
- `verified_search_query` bound to the selected query;
- `verified_batch_query_count=4`.

### Expected refusals

1. Controller query order changed: `FIND_RESULT_MISMATCH`.
2. Worker search results reordered: `FIND_RESULT_MISMATCH`.
3. Forged excerpt: `FIND_RESULT_MISMATCH`.
4. Quote present elsewhere in the document but absent from the selected query's returned excerpt: `QUOTE_NOT_IN_RETURNED_EXCERPTS`.
5. Tuple supplied instead of the controller-owned list: `FIND_RESULT_INVALID`.
6. Duplicate query: `FIND_RESULT_INVALID`.
7. Same-length page mutation: `DOCUMENT_COVERAGE_SEGMENT_HASH`.
8. Cross-project grant rejected by the synthetic current-scope callback: `TRANSFER_AUTHORITY_NOT_CURRENT`.
9. Final-gate revocation and non-boolean current guard: `TRANSFER_AUTHORITY_NOT_CURRENT`.

The same fixture also exercises the documented search limit: five matching lines produce three returned hits and `omitted=2`; a line with two occurrences reports only the first occurrence. This prevents interpreting `omitted=0` or one hit per line as proof of exhaustive occurrence visibility.

Final stdout and harness-attempt history are preserved in `terminal.log`.

## Challenge and correction history

Two preliminary runs failed because of test-harness construction, not product code:
- the generated script initially retained escaped newline sequences, producing one overlong line; the source literal was corrected;
- the first page-tamper case changed the page length, so the correct earlier refusal was `DOCUMENT_COVERAGE_OFFSETS`, not the later hash refusal. The counterexample was changed to a same-length byte mutation to reach `DOCUMENT_COVERAGE_SEGMENT_HASH`.

The corrected final run passed all 10 cases. No product-source correction was indicated by this witness.

## Controller boundary and limits

The current M06 candidate branch separately requires a controller-owned binding `grant.project == M03.status.scope[1]`, known and policy-accepted `stop_barrier`, `quiescence`, `execution` and `verified_completion` states, and initial/final HEAD/STOP revalidation. That prior R07/M06 challenge was consumed as evidence, not replayed here.

This witness uses only a synthetic callback that checks exact grant identity and path. It does **not** test the actual M03 status binding, safety-state policy, controller callback implementation, or real STOP authority. Therefore the live route remains `PARK`; a distinct owner/reviewer must inspect the real controller callback before any live-project adoption.

No source code, M04/M06 branch, active skill, main, ETAT, PR, grant, permission, STOP state, model, runtime, corpus, Oracle, Quant project, or production configuration was changed. No live project, credential, network, activation, or cost was used.

**Review status:** reviewer distinct `UNKNOWN / NOT ASSIGNED`; no promotion or merge requested.

## Next admissible step

When a separate synthetic bridge test is authorized, run this same exact query/receipt contract through the actual `bind_document_tool` + Hermes registry with a synthetic grant, while keeping M03 controller-binding review separate and independently reviewed. Until then: retain this function-level PASS, keep full bridge/runtime/live adoption PARKED, and do not infer F29 gain or model use.


## Addendum — post-publication main reconciliation

At final verification, main HEAD is `f8ee9b5da6d17bc3e2e6ff9926df93fb29605b3f`. The M04/M06 verifier, transfer, receipt, guard and upstream citation blobs used by this witness remain byte-identical to their source pins. The evidence branch is `4` commits ahead and `3` behind current main; the exact compare reports only the four evidence files in this receipt directory as branch changes. It remains an evidence-only branch and is intentionally not rebased, merged or promoted.
