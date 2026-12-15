# M06 — consumption of R07 FIND_MANY → receipt-verifier composition

Date: 2026-12-16

**Verdict:** `PASS_SCOPE_M06_CONSUMER_REVIEW_OF_R07_FIND_MANY_COMPOSITION` / `NO_CHANGE_REQUIRED_TO_F29_CANDIDATE_SKILL` / `PARK_NATIVE_BRIDGE_AND_LIVE_ROUTE_ADOPTION` / `NO_F29_GAIN_CLAIM`.

## Purpose

Consume the independent R07 function-level composition result for the existing M06 F29 receipt-verification candidate. This is not a new experiment and does not replay R07's witness.

## Exact identities

- JARVIS main at M06 recheck: `8066db88b244ffcc6cfc25a9bd2bf96dd130f06a`.
- Current main source blobs re-fetched and matched to R07's pins:
  - `jarvis/hermes_document.py`: `e77afaed5b0722eb708af82a577d1851cda19d8b`.
  - `jarvis/memory.py`: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`.
  - `jarvis/core.py`: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`.
  - `tools/m06_l10_native_find_dev.py`: `b378c99e4814f1982f9f681756fd27730f98653a`.
  - `tools/m06_l10_transferred_receipt_dev.py`: `e494599e204e6dbd5f1a30ae8210a467f2412a6a`.
  - `tools/m06_l10_receipt_dev.py`: `c6dad37397d7aa2853b3b05822baff6bb5d619f8`.
  - `tools/recovered_skill_guards.py`: `33bf7ffaeac5e7147f5584022d64919c3bed4c21`.
- M06 candidate branch: `m06/f29-receipt-skill-find-many-20261215`, HEAD `0c792c6ea45bc1c38975e350836c357ccd0fb426`.
- Candidate SKILL blob: `b170451286f397649d48e80483413222d910f8e2`.
- Existing M06 candidate receipt blob: `cadbefe4d98041187f01a4a06f3a3756e9e825ef`.
- R07 evidence branch current HEAD: `support/r07-m04-m06-find-many-verifier-20261215`, HEAD `7e15b4d104eab53e86d792c4d5a0fd07a52db4e0`.
- R07 receipt blob: `0fdb72251470ad3ecf104d9f86f56bb73fdef95a`.
- R07 terminal blob: `0e22374c2cc4b50dcb9291200f60e802f1b08d59`.
- R07 source-pins blob: `0788230bdb430a62c1f214f441d843914fc2fc85`.
- R07 compressed witness blob: `d773675dff64e95e521153acb5b2f8174c4f93ad`.
- R07 final source-pin reconciliation: main `f8ee9b5da6d17bc3e2e6ff9926df93fb29605b3f`, seven source blobs unchanged. M06 additionally fetched the seven same source paths at current main `8066db88...`; all seven still match.

## R07 result consumed — not rerun

The R07 terminal records:
- Python 3.13.5, command `python3 -I -S -B witness.py`, exit 0.
- 10/10 test cases PASS: one nominal composition and nine expected-refusal cases.
- Ten `REFUSED` output lines are recorded because the final refusal case covers both final-gate revocation and a non-boolean current guard; the receipt groups those checks in one refusal case.
- The positive case uses four distinct ordered queries, accepts the exact controller-captured list and binds the quote to the selected query.
- Refusal coverage includes query-order drift, worker-result reordering, forged excerpt, quote not present in the selected returned excerpt, tuple instead of controller list, duplicate query, same-length page mutation, cross-project grant, final-gate revocation and non-boolean current guard.

The witness executes exact source fragments from M04 `jarvis/memory.py` and M06 `verify_find_many_receipt`, `_verify_search_receipt`, `inspect_transferred_receipt` and `inspect_receipt`. The upstream `quote_in_evidence` fragment is pinned, but its full manifest loader is stubbed.

## Consumer assessment

The result closes the narrow gap in the previous M06 source-fragment witness: the exact M06 `verify_find_many_receipt` function is now exercised in a producer/consumer composition with the exact M04 `document_matches` fragment.

The existing M06 candidate skill is aligned with the demonstrated contract:
- one `find_many` list of 1–4 distinct literals for one granted document/commit;
- exact controller query list and request order are preserved;
- the verifier binds the returned quote to the selected query;
- controller byte coverage remains distinct from model-visible excerpts;
- at most the last three matching lines are shown, only the first occurrence per line is returned, and UTF-8 excerpt byte offsets remain distinct from character columns;
- a citation does not establish semantic truth or grant authority; absent independent corroboration, `claim_status UNKNOWN`;
- the M03 project-scope binding and known safety-state checks remain controller-owned prerequisites.

**Decision:** no candidate-skill wording change is required from this result. The active skill on main remains unchanged; the DEV candidate remains unactivated. No F29 baseline/candidate model comparison, mission gain, transfer qualification or N4/N5 claim follows.

## Boundary that remains open

R07 explicitly did not execute:
- the actual `bind_document_tool` bridge loop in `jarvis/hermes_document.py`;
- the Hermes native tool registry;
- the full JARVIS package import;
- a model, live project, real credential, real STOP authority or M03 controller binding.

The R07 callback was synthetic. It does not prove that the real controller enforces `grant.project == M03.status.scope[1]`, current HEAD, STOP barrier, quiescence, execution and verified completion.

Therefore retain `PARK_NATIVE_BRIDGE_AND_LIVE_ROUTE_ADOPTION`. The next distinct useful test, when the existing pinned native registry is available in an admitted synthetic DEV environment, is the actual `bind_document_tool` registration/handler/cleanup path with synthetic grants and no model or real project. Keep the M03 controller-binding review separate. Do not duplicate the already-passed function-level witness.

## No-effects statement

No M04/M06 product source, active skill, main, ETAT, PR, candidate branch, grant, permission, STOP state, model, runtime, corpus, Oracle, Quant project or production configuration was changed. No witness was rerun. No network, credential, real project, activation or cost was used. This branch is evidence-only.
