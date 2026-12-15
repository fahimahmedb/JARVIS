# M06 — F29 receipt-skill alignment with native FIND_MANY (DEV)

Date: 2026-12-15

**Verdict:** `PASS_SCOPE_M06_F29_RECEIPT_SKILL_FIND_MANY_CONTRACT_ALIGNMENT_STATIC` / `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL` / `NO_PERFORMANCE_OR_INTELLECTUAL_GAIN_CLAIM`.

## Decision and scope

The existing M06 receipt-verification candidate predates the native `find_many` contract integrated by M04 PR76. The candidate described only `find` and `index`, although the current native `jarvis_document_page` supports batching up to four distinct literal searches in one document. This lot updates only an evidence-branch candidate skill so its instructions match the exact current API.

A second source challenge found that the first revised wording placed `excerpt_truncated` and `pages` at the search-object level, while the actual implementation nests them inside each item of `matches`. The same challenge confirmed that the native M06 verifier must receive the exact controller-captured query list and validates the whole ordered batch before binding the selected quote. The candidate was corrected accordingly.

No active skill, main source, PR28, M02 protocol, F29 criteria, grant, authority, model, runtime, corpus, or production configuration is changed. The new candidate is not activated and has not been rendered to or tested with a model.

## Exact source identities

- JARVIS main at final static check: `6401e2fc21c891c00f7c2be44063d488699550e6`.
- M04 integrated bridge `jarvis/hermes_document.py`: blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Native literal-search implementation `jarvis/memory.py`: blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M06 native consumer verifier `tools/m06_l10_native_find_dev.py`: blob `b378c99e4814f1982f9f681756fd27730f98653a`.
- Existing active skill on main: blob `1418ea85f9c5747eae641af53969c5e849e0b109` (unchanged).
- Previous M06 DEV candidate baseline: blob `486d74b7c5712d8c886bd9a8dfe87f3d5599a795` (unchanged).
- First `find_many` candidate revision: blob `021305915053722fc5559e302c3de2ca104efeec`.
- Corrected candidate `SKILL.md`: blob `924ccb0259b960b92ea5e87d24c673ccc939df61`, commit `e6e04ddd949b9908d06475e8e0edc115b92c0389`.

## Contract verified against source

The current bridge accepts exactly one of three request shapes: `index`, `find`, or `find_many`, alongside `path` and `commit`. `find_many` must be a Python list of 1–4 distinct valid literal queries, all scoped to the same granted document and commit. The controller appends one result per query in request order.

At the search-object level, `document_matches` returns `query`, `matching_lines`, `shown`, `omitted`, `selection` and `matches`. Each item of `matches` carries `line`, `column`, `excerpt_start_column`, `excerpt`, `excerpt_truncated`, `start_byte`, `end_byte` and `pages`. Search is case-sensitive and literal, returns only the first occurrence per line, and retains at most the last three matching lines in file order. Thus `omitted=0` does not mean all repeated occurrences on a line are shown.

The M06 native verifier `verify_find_many_receipt` explicitly requires the exact `find_many` list captured by the controller, not a list inferred from the response. It reconstructs the full ordered batch and binds the quote to the selected query. The candidate now preserves this controller-owned input requirement.

The response distinguishes `controller_coverage=COMPLETE_VERIFIED` from `model_coverage=EXCERPTS_ONLY`; complete controller verification is not complete model visibility. The candidate retains the need for explicit page reads when context is missing, abstention when grant/budget does not permit further reading, untrusted-document handling, independent factual corroboration, and `claim_status UNKNOWN` without it.

## Executed static contract checks and test history

The initial source/wording check executed 16 assertions and reported 16/16 PASS. A second challenge then exposed the field-nesting wording issue described above.

The first second-stage harness run reported 17/19 because two regular expressions were too specific: one expected `start=line.find(query)` while the source uses `col=line.find(query)`; another expected a French receipt phrase while the prior receipt uses English wording. Both were test-harness false negatives, not implementation failures. The source lines and receipt bytes were inspected, and the assertions were corrected.

The final static contract check executed **19 assertions; 19/19 PASS** against the freshly fetched source and corrected candidate. Checks covered:
1. exact accepted request shapes;
2. list type and 1–4 item bound;
3. uniqueness and per-query validation;
4. ordered result construction;
5. controller/model coverage labels;
6. exact search semantics;
7. top-level search-object fields;
8. nested excerpt/page fields;
9. first occurrence per line;
10. last-three-matching-lines behavior;
11. omitted-count behavior;
12. controller-owned query-list requirement in the native verifier;
13. full ordered-batch recomputation;
14. selected-query quote binding;
15. corrected candidate field nesting;
16. exact query-list rule in candidate;
17. unchanged active-skill blob;
18. unchanged previous candidate baseline;
19. explicit DEV/non-activation boundary.

This is a static source/wording compatibility test. It is not a Python runtime test of the bridge, a test of Hermes tool rendering, a model run, or a measurement of tokens, latency, quality, or mission value.

## Challenge and limits

Counterexample derived directly from the pinned implementation: a line containing the same literal more than once contributes only its first occurrence; a document with more than three matching lines returns only the last three lines. A consumer that reads `omitted=0` as “all occurrences are visible” or interprets a multi-query batch as exhaustive would overclaim. The corrected wording explicitly blocks that inference.

The bridge verifies the full granted document before constructing the response, but the model receives excerpts only. `find_many` is a batching convenience, not a new authority, a completeness guarantee, or proof that a factual claim is true.

## Next step

Keep this as a DEV-only candidate. If M02 later admits the F29 paired evaluation, pin the complete resolved package and actual rendered body, keep the same native tool and grants in both arms, include the skill text in the total input budget, and use the frozen independent corpus/oracle. Until then: no activation, no gain claim, no promotion.
