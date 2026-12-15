# M06 — F29 receipt-skill alignment with native FIND_MANY (DEV)

Date: 2026-12-15

**Verdict:** `PASS_SCOPE_M06_F29_RECEIPT_SKILL_FIND_MANY_CONTRACT_ALIGNMENT_STATIC_AND_FRAGMENT` / `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL` / `NO_PERFORMANCE_OR_INTELLECTUAL_GAIN_CLAIM`.

## Decision and scope

The existing M06 receipt-verification candidate predates the native `find_many` contract integrated by M04 PR76. The candidate described only `find` and `index`, although the current native `jarvis_document_page` supports batching up to four distinct literal searches in one document. This lot updates only an evidence-branch candidate skill so its instructions match the exact current API.

A second source challenge found that the first revised wording placed `excerpt_truncated` and `pages` at the search-object level, while the actual implementation nests them inside each item of `matches`. The candidate was corrected. A further source-fragment execution clarified that `start_byte` and `end_byte` delimit the UTF-8 bytes of the excerpt, not the match location; `column` and `excerpt_start_column` are 1-based character positions. The candidate now states that distinction.

No active skill, main source, PR28, M02 protocol, F29 criteria, grant, authority, model, runtime, corpus, or production configuration is changed. The new candidate is not activated and has not been rendered to or tested with a model.

## Exact source identities

- JARVIS main at final static check: `179f04165cb0705ca08f01c9baf8d81244404877`.
- M04 integrated bridge `jarvis/hermes_document.py`: blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Native literal-search implementation `jarvis/memory.py`: blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M06 native consumer verifier `tools/m06_l10_native_find_dev.py`: blob `b378c99e4814f1982f9f681756fd27730f98653a`.
- Existing active skill on main: blob `1418ea85f9c5747eae641af53969c5e849e0b109` (unchanged).
- Previous M06 DEV candidate baseline: blob `486d74b7c5712d8c886bd9a8dfe87f3d5599a795` (unchanged).
- Corrected candidate `SKILL.md`: blob `51e84bb4fbc477fb868ac46b91e662bd17109eb0`, commit `56bea107f22379a1f9abb32d149cdfe9a8a5b09e`.
- Executed source-fragment witness: `witness.py`, Git blob `a0188bb69e557e1854e65c13788b9eedc4bd8650`, SHA-256 `3cc7ad8d9b98f559567e387c4c26d31e52e53b60d6c491730e59f42f4858e494`, commit `caad8e9243403831d2f9e42b5366adef012aba84`.

## Contract verified against source

The current bridge accepts exactly one of three request shapes: `index`, `find`, or `find_many`, alongside `path` and `commit`. `find_many` must be a Python list of 1–4 distinct valid literal queries, all scoped to the same granted document and commit. The controller appends one result per query in request order.

At the search-object level, `document_matches` returns `query`, `matching_lines`, `shown`, `omitted`, `selection` and `matches`. Each item of `matches` carries `line`, `column`, `excerpt_start_column`, `excerpt`, `excerpt_truncated`, `start_byte`, `end_byte` and `pages`. Search is case-sensitive and literal, returns only the first occurrence per line, and retains at most the last three matching lines in file order. `start_byte`/`end_byte` delimit excerpt bytes; `column`/`excerpt_start_column` delimit 1-based character positions. Thus `omitted=0` does not mean all repeated occurrences on a line are shown.

The M06 native verifier `verify_find_many_receipt` explicitly requires the exact `find_many` list captured by the controller, not a list inferred from the response. It reconstructs the full ordered batch and binds the quote to the selected query. The candidate preserves this controller-owned input requirement.

The response distinguishes `controller_coverage=COMPLETE_VERIFIED` from `model_coverage=EXCERPTS_ONLY`; complete controller verification is not complete model visibility. The candidate retains the need for explicit page reads when context is missing, abstention when grant/budget does not permit further reading, untrusted-document handling, independent factual corroboration, and `claim_status UNKNOWN` without it.

## Executed tests and history

### Static contract checks

- Initial candidate: 16/16 source/wording assertions PASS.
- Second challenge: the first harness run showed 17/19 because two regex assertions were too specific (`col=line.find` in source, and the previous receipt's English wording). They were harness false negatives, not implementation failures.
- Final corrected candidate: **26/26 static assertions PASS** against the freshly fetched bridge, search implementation, native M06 verifier, active skill, prior candidate and readback candidate. Checks include exact request shapes, 1–4 unique literals, ordered results, field nesting, excerpt byte bounds vs character columns, controller/model coverage, native verifier query-list and quote binding, unchanged active skill and DEV-only boundary.

### Source-fragment execution

Python 3.13.5, `Linux-6.18.64-x86_64-with-glibc2.41`. The witness executes the verbatim `document_matches` function fragment from `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56` with local `PinnedDocument`/`TextSegment` fixtures and the exact `valid_document_query` fragment. It does not import the full JARVIS package or invoke the bridge/Hermes runtime.

- 5 synthetic cases;
- 25 Python `assert` statements plus 3 explicit refusal cases = 28 checks;
- last-three selection, omitted count, first occurrence per line, UTF-8 excerpt byte offsets, bounded 240-character excerpt, multibyte prefix, ordered per-query identity, invalid query/limit refusal;
- final `RESULT=PASS`.

The first attempt at the Unicode test incorrectly expected `start_byte` to identify the match start. That assertion failed. Source inspection showed that it correctly identifies the excerpt start; the skill wording and witness were corrected, and the final run passed. This was a test expectation error, not a source defect.

The batch-order check in the witness uses a list of per-query function calls; it is not an execution of the actual bridge loop. Bridge ordering and native verifier batch validation are covered by the static source checks.

## Challenge and limits

Counterexample derived directly from the pinned implementation: a line containing the same literal more than once contributes only its first occurrence; a document with more than three matching lines returns only the last three lines. A consumer that reads `omitted=0` as “all occurrences are visible” or interprets a multi-query batch as exhaustive would overclaim. The corrected wording explicitly blocks that inference.

The bridge verifies the full granted document before constructing the response, but the model receives excerpts only. `find_many` is a batching convenience, not a new authority, a completeness guarantee, or proof that a factual claim is true.

## Next step

Keep this as a DEV-only candidate. If M02 later admits the F29 paired evaluation, pin the complete resolved package and actual rendered body, keep the same native tool and grants in both arms, include the skill text in the total input budget, and use the frozen independent corpus/oracle. Until then: no activation, no gain claim, no promotion.
