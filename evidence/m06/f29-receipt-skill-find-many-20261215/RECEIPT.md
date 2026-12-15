# M06 — F29 receipt-skill alignment, FIND_MANY and controller-bound scope (DEV)

Date: 2026-12-15

**Verdict:** `PASS_SCOPE_M06_F29_RECEIPT_SKILL_FIND_MANY_AND_CONTROLLER_BOUNDARY` / `NO_CHANGE_REQUIRED_TO_ACTIVE_SKILL` / `PARK_LIVE_ROUTE_ADOPTION_PENDING_M03_BINDING` / `NO_PERFORMANCE_OR_INTELLECTUAL_GAIN_CLAIM`.

## Decision and scope

The existing M06 receipt-verification candidate predates the native `find_many` contract integrated by M04 PR76. The candidate described only `find` and `index`, although the current native `jarvis_document_page` supports batching up to four distinct literal searches in one document. This lot updates only an evidence-branch candidate skill so its instructions match the exact current API.

A second source challenge found that the first revised wording placed `excerpt_truncated` and `pages` at the search-object level, while the actual implementation nests them inside each item of `matches`. The candidate was corrected. A source-fragment execution then clarified that `start_byte` and `end_byte` delimit the UTF-8 bytes of the excerpt, not the match location; `column` and `excerpt_start_column` are 1-based character positions. The candidate now states that distinction.

A separate R07 M05→M06 transferred-receipt composition result exposed a controller trust boundary: the M06 helper delegates current project/HEAD/STOP admission to its `is_current` callback and does not independently infer M03 project scope. The candidate now requires a controller-owned project-scope binding and known, policy-accepted safety state before any live-project transfer, with HEAD/STOP revalidation at both gates. This is a conservative instruction-level guard; it does not repair or replace the M03 controller.

No active skill, main source, PR28, M02 protocol, F29 criteria, grant, authority, model, runtime, corpus, or production configuration is changed. The new candidate is not activated and has not been rendered to or tested with a model.

## Exact source identities

- JARVIS main at final static check: `da8ee71bb17528155e2f21024c300ca080f60068`.
- M04 integrated bridge `jarvis/hermes_document.py`: blob `e77afaed5b0722eb708af82a577d1851cda19d8b`.
- Native literal-search implementation `jarvis/memory.py`: blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
- M06 native consumer verifier `tools/m06_l10_native_find_dev.py`: blob `b378c99e4814f1982f9f681756fd27730f98653a`.
- M06 transferred-receipt verifier `tools/m06_l10_transferred_receipt_dev.py`: blob `e494599e204e6dbd5f1a30ae8210a467f2412a6a`.
- Existing active skill on main: blob `1418ea85f9c5747eae641af53969c5e849e0b109` (unchanged).
- Previous M06 DEV candidate baseline: blob `486d74b7c5712d8c886bd9a8dfe87f3d5599a795` (unchanged).
- Current candidate `SKILL.md`: blob `b170451286f397649d48e80483413222d910f8e2`, commit `6336a05b132af0dd258057c3f126a288cfc165e6`.
- Source-fragment witness `witness.py`: Git blob `a0188bb69e557e1854e65c13788b9eedc4bd8650`, SHA-256 `3cc7ad8d9b98f559567e387c4c26d31e52e53b60d6c491730e59f42f4858e494`.
- R07 composition branch: `support/r07-m05-m06-transfer-20261215`, HEAD `0f32b7d35324f5da167c62de3a40607b1ea352bc`.
- R07 receipt blob `5d44fdf977b09ac56c556d416bf430c398e39cf8`; source-pins blob `468fcf834d7412d90b4727aaea71eaf8c87c5053`; terminal blob `f87a3067cfe67b9582fee5f223f86b3e7131dc31`.

## FIND_MANY contract verified against source

The current bridge accepts exactly one of three request shapes: `index`, `find`, or `find_many`, alongside `path` and `commit`. `find_many` must be a Python list of 1–4 distinct valid literal queries, all scoped to the same granted document and commit. The controller appends one result per query in request order.

At the search-object level, `document_matches` returns `query`, `matching_lines`, `shown`, `omitted`, `selection` and `matches`. Each item of `matches` carries `line`, `column`, `excerpt_start_column`, `excerpt`, `excerpt_truncated`, `start_byte`, `end_byte` and `pages`. Search is case-sensitive and literal, returns only the first occurrence per line, and retains at most the last three matching lines in file order. `start_byte`/`end_byte` delimit excerpt bytes; `column`/`excerpt_start_column` delimit 1-based character positions. Thus `omitted=0` does not mean all repeated occurrences on a line are shown.

The M06 native verifier `verify_find_many_receipt` explicitly requires the exact `find_many` list captured by the controller, not a list inferred from the response. It reconstructs the full ordered batch and binds the quote to the selected query.

The response distinguishes `controller_coverage=COMPLETE_VERIFIED` from `model_coverage=EXCERPTS_ONLY`; complete controller verification is not complete model visibility. The candidate retains explicit page reads for missing context, abstention when grant/budget does not permit further reading, untrusted-document handling, independent factual corroboration, and `claim_status UNKNOWN` without it.

## R07 transferred-receipt consumer review — consumed, not replayed

R07's published DEV-only composition was consumed without rerunning its witness. The exact M06 transferred-receipt verifier source is blob `e494599e204e6dbd5f1a30ae8210a467f2412a6a`.

The R07 receipt reports:
- the nominal M05→M06 `p1` projection passed page-integrity and quote-grounding checks, while the receipt remained `claim_status=UNKNOWN` and `authority_granted=false`;
- a `p2` grant was refused when the controller callback rejected it;
- the actual M03 fixture bound `scope[1]=p1`, but `stop_barrier`, `quiescence`, `execution` and `verified_completion` were all `UNKNOWN`, so even the matching `p1` grant was refused;
- the same `p2` grant was accepted when the callback was deliberately permissive;
- a final callback revocation caused M06 to withhold the receipt.

The M06 helper checks the controller callback before and after receipt inspection, but the callback must enforce the current HEAD and trusted M03 scope/STOP externally. This is a demonstrated dependency, not an exploit against a live route. The upstream manifest loader and its full SHA-verification path were not executed; the harness used a minimal shim and synthetic callback. No live server, HTTP auth, real project, or production runtime was exercised.

**M06 decision:** a `DocumentGrant` is not admission. For any live-project transfer, require controller-owned proof that `grant.project == M03.status.scope[1]`, that `stop_barrier`, `quiescence`, `execution` and `verified_completion` are known and accepted by the current safety policy, and that HEAD/STOP are revalidated at both initial and final gates. M06 does not infer M03 scope. If binding or safety state is missing/`UNKNOWN`, refuse or remain `UNKNOWN`, with no retry. In DEV, use synthetic grants only. A distinct owner/reviewer must inspect the actual controller callback before live-route adoption.

## Executed tests and history

### Static contract checks

- Initial candidate: 16/16 source/wording assertions PASS.
- Second challenge found the `matches[]` field nesting issue; candidate corrected.
- A later test harness attempt reported 17/19 because two regular expressions were too specific (`col=line.find` in source, and the previous receipt's English wording). They were harness false negatives.
- A Unicode assertion initially expected `start_byte` to identify the match start; it failed. Source inspection established that it is the excerpt start. Candidate wording and witness were corrected.
- R07 challenge checks initially reported 9/10 because one regex did not allow the source's line layout. Exact lines were inspected and the assertion corrected.
- Final corrected static contract suite: **31/31 PASS** against the freshly fetched bridge, search implementation, both M06 verifiers, R07 receipt/terminal, active skill, prior candidate and current candidate. Checks include exact request shapes, 1–4 unique literals, ordered results, nested field layout, excerpt byte bounds vs character columns, controller/model coverage, native verifier query-list and quote binding, callback delegation, M03 scope binding, UNKNOWN safety states, both gates, and no retry.

### Source-fragment execution

Python 3.13.5, `Linux-6.18.64-x86_64-with-glibc2.41`. The witness executes the verbatim `document_matches` function fragment from `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56` with local `PinnedDocument`/`TextSegment` fixtures and the exact `valid_document_query` fragment. It does not import the full JARVIS package or invoke the bridge/Hermes runtime.

- 5 synthetic cases;
- 25 Python `assert` statements plus 3 explicit refusal cases = 28 checks;
- last-three selection, omitted count, first occurrence per line, UTF-8 excerpt byte offsets, bounded 240-character excerpt, multibyte prefix, ordered per-query identity, invalid query/limit refusal;
- final `RESULT=PASS`.

The batch-order check in the witness uses a list of per-query function calls; it is not an execution of the actual bridge loop. Bridge ordering and native verifier batch validation are covered by the static source checks.

## Limits and next step

This is a DEV-only candidate and consumer review. It does not prove a model skill was rendered or used, a mission was completed, a F29 gain exists, or N4/N5 is qualified. No active skill, source code, M03 controller, project, model, runtime, corpus, holdout, Oracle, Quant, permission, cost or activation changed.

Keep the candidate DEV/PARK. If M02 later admits the F29 paired evaluation, pin the complete resolved package and actual rendered body, keep the same native tool and grants in both arms, include the skill text in the total input budget, and use the frozen independent corpus/oracle. Live transfer additionally requires the controller binding above and a distinct reviewer. Until then: no activation, no gain claim, no promotion.
