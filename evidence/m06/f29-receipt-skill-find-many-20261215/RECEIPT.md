# M06 — F29 receipt-skill alignment with native FIND_MANY (DEV)

Date: 2026-12-15

**Verdict:** `PASS_SCOPE_M06_F29_RECEIPT_SKILL_FIND_MANY_CONTRACT_ALIGNMENT_STATIC` / `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL` / `NO_PERFORMANCE_OR_INTELLECTUAL_GAIN_CLAIM`.

## Decision and scope

The existing M06 receipt-verification candidate predates the native `find_many` contract integrated by M04 PR76. The candidate described only `find` and `index`, although the current native `jarvis_document_page` supports batching up to four distinct literal searches in one document. This lot updates only an evidence-branch candidate skill so its instructions match the exact current API.

No active skill, main source, PR28, M02 protocol, F29 criteria, grant, authority, model, runtime, corpus, or production configuration is changed. The new candidate is not activated and has not been rendered to or tested with a model.

## Exact source identities

- JARVIS main at intake: `d8197626e673ef6f91d9372c87bdf6d221765bf8`.
- M04 integrated bridge `jarvis/hermes_document.py`: blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Native literal-search implementation `jarvis/memory.py`: blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- Existing active skill on main: blob `1418ea85f9c5747eae641af53969c5e849e0b109` (unchanged).
- Previous M06 DEV candidate: blob `486d74b7c5712d8c886bd9a8dfe87f3d5599a795` (unchanged).

## Contract verified against source

The current bridge accepts exactly one of three request shapes: `index`, `find`, or `find_many`, alongside `path` and `commit`. `find_many` must be a Python list of 1–4 distinct valid literal queries, all scoped to the same granted document and commit. The controller appends one result per query in request order.

Each search is case-sensitive and literal, reports only the first occurrence on each matching line, and retains at most the last three matching lines in file order. It reports `matching_lines`, `shown`, `omitted`, `selection`, and excerpt/page coordinates. Thus `omitted=0` does not mean all repeated occurrences on a line are shown. The response distinguishes `controller_coverage=COMPLETE_VERIFIED` from `model_coverage=EXCERPTS_ONLY`; complete controller verification is not complete model visibility.

The revised candidate documents these exact limits and uses `find_many` only when several independent anchors in the same document are useful. It preserves explicit page reads for missing context, abstention when grant/budget does not permit further reading, untrusted-document handling, independent factual corroboration, and `claim_status UNKNOWN` without it.

## Executed static contract checks

Sixteen assertions were executed against the freshly fetched source text and candidate content in an isolated JavaScript execution context. Result: **16/16 PASS**.

Checks covered:
1. exact accepted request shapes;
2. list type and 1–4 item bound;
3. uniqueness and per-query validation;
4. ordered result construction;
5. complete controller / partial model coverage labels;
6. exact search semantics;
7. schema max length and uniqueness;
8. first occurrence per line;
9. last-three-matching-lines behavior;
10. omitted-count behavior;
11. presence of all corresponding limitations in the candidate;
12. unchanged active-skill blob;
13. unchanged previous candidate blob.

This is a static source/wording compatibility test. It is not a Python runtime test of the bridge, a test of Hermes tool rendering, a model run, or a measurement of tokens, latency, quality, or mission value.

## Challenge and limits

Counterexample derived directly from the pinned implementation: a line containing the same literal more than once contributes only its first occurrence; a document with more than three matching lines returns only the last three lines. A consumer that reads `omitted=0` as “all occurrences are visible” or interprets a multi-query batch as exhaustive would overclaim. The revised wording explicitly blocks that inference.

The bridge verifies the full granted document before constructing the response, but the model receives excerpts only. `find_many` is a batching convenience, not a new authority, a completeness guarantee, or proof that a factual claim is true.

## Next step

Keep this as a DEV-only candidate. If M02 later admits the F29 paired evaluation, pin the complete resolved package and actual rendered body, keep the same native tool and grants in both arms, include the skill text in the total input budget, and use the frozen independent corpus/oracle. Until then: no activation, no gain claim, no promotion.