# R07 — M05 → M06 transferred-receipt composition (DEV only)

**Verdict:** `PASS_SCOPE_M05_TO_M06_TRANSFERRED_RECEIPT_DEV_ONLY_WITH_CONTROLLER_BINDING_AND_UPSTREAM_LOADER_LIMIT` / `PARK_LIVE_ROUTE_ADOPTION` / `BLOCK_CONTROLLER_BINDING_PROOF`.

## Canon and prior R07 lot

- Fresh `main` HEAD used for source pins and support-branch base: `179f04165cb0705ca08f01c9baf8d81244404877`.
- Prior R07 M03→M04→M05 producer composition remains at support commit `9aec098b356144db2a3341338d0583d10707931b`, parent `465362b2400bf7df81ba9cc9cbe9094c3d44e0b7`. Its receipt is in `evidence/r07/m03-m04-m05-producer-chain-20261215/RECEIPT.md`.
- M03 and M05 source branches were re-read: M03 HEAD `0ccd68d542c8ef69053c9a9c385cd837c8dfde2f`; M05 HEAD `cd93b92726967176acaf8b21e164db1eb5bcfa2e`.
- Main advanced after the prior lot, but the M04 source blobs and M06 L10 consumer blobs below remained unchanged. No M03/M04/M05/M06 product code, `main`, or `ETAT.md` was modified by R07.

## Question

Can an actual M05-consumable projection excerpt be transferred to the existing M06 receipt verifier, with page-integrity checks, quote grounding, controller-owned current-scope checks and final revocation?

## Exact source inputs

- M03: `m03/dev-pinned-read-status-20261213` HEAD `0ccd68d542c8ef69053c9a9c385cd837c8dfde2f`; producer blob `daf30ea7c869e448ed07d2ea412f4c8c019427e4`. The M03 output fixture was produced in the prior R07 run and reused here; M03 was not re-executed in this second lot.
- M04 at `main` `179f04165cb0705ca08f01c9baf8d81244404877`: `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b`, `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56`, `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`. The executed `m04_slice.py` is a function-level extraction (Git blob `2237e05ab0a45f7edcdc7cfded98fa822af86e14`, SHA256 `ec97a08f35408da54d4ee1d237f15da77a01e75c08fb90334159ce4a6e55b5da`), not a byte-identical full M04 module.
- M05: branch `dev/m05-native-terminal-boundary-20261213`, HEAD `cd93b92726967176acaf8b21e164db1eb5bcfa2e`; source blobs core `cc7e45cc1426536651b113f5cff556bc5e5b1139`, summary `409373b6d4938ac0d14f2ffa12786fe729c10807`. Existing compiled JS outputs were used; their local Git blobs are recorded in `source-pins.json`. The TypeScript compile had passed in the prior R07 receipt; it was not re-run in this lot.
- M06 at `main` `179f04165cb0705ca08f01c9baf8d81244404877`: `tools/m06_l10_receipt_dev.py` blob `c6dad37397d7aa2853b3b05822baff6bb5d619f8`; `tools/m06_l10_transferred_receipt_dev.py` blob `e494599e204e6dbd5f1a30ae8210a467f2412a6a`. The local copies of both files were byte-checked against those exact Git blob IDs. `tools/recovered_skill_guards.py` blob `33bf7ffaeac5e7147f5584022d64919c3bed4c21`; upstream manifest blob `f74b68036915ae1d359068860e4eebada03d9fe6`; upstream `sources.py` blob `e824ef56bb7b4092e82c80af9cac0c957abd2caf`.

## Executed evidence

Command: `python3 -I -B m06_bridge_witness.py`; exit code 0. Python 3.13.5, Node v22.16.0. The test re-used the actual M03 fixture, generated a new three-segment synthetic M04 document/projection with a unique multiword quote, then passed the raw M05-disclosable excerpt to the M06 transferred-receipt function.

1. **Nominal M05→M06:** M05 `parseConsultation` accepted the snapshot; `summarizeProjection` returned `reported`; `canDiscloseProjection` was true. M06 verified page coverage and bound the exact excerpt to the document text. Receipt remained `claim_status=UNKNOWN`, `authority_granted=false`, with four controller-current checks.
2. **Wrong-project gate:** a `p2` grant was refused as `TRANSFER_AUTHORITY_NOT_CURRENT` when the controller callback rejected `p2`.
3. **Actual M03 status gate:** a callback bound to the real M03 `scope[1]=p1` and conservatively refused `UNKNOWN` values for `stop_barrier`, `quiescence`, `execution` and `verified_completion`. M06 refused the otherwise matching `p1` grant as `TRANSFER_AUTHORITY_NOT_CURRENT`; the fixture is not an admission proof.
4. **Controller trust-boundary counterexample:** the same `p2` grant was accepted when the callback was deliberately permissive. M06's helper delegates project/HEAD/STOP admission to its controller callback; it does not independently infer M03 project scope. This is a demonstrated dependency, not an exploit against a live route.
5. **Final revocation:** callback returned false on the final check; M06 raised `TRANSFER_AUTHORITY_NOT_CURRENT` and withheld the receipt.
6. **Page integrity:** a tampered page segment hash was rejected as `DOCUMENT_COVERAGE_SEGMENT_HASH`.
7. **Quote grounding:** an absent quote was rejected as `QUOTE_NOT_IN_BOUND_TEXT`.

## Qualification boundary

This is a **DEV-only source-level composition**, not live integration. The M06 consumer files are exact copies of the pinned source blobs, but the local harness uses a minimal `recovered_skill_guards` shim containing the extracted quote-matching helper; the upstream manifest loader and its full SHA-verification path were **not** executed. `GitMemory` is import-stubbed; M04 page verification uses the pinned function-level slice. The `is_current` callback is synthetic and controller-supplied. No real server route, HTTP auth, real project, real GitHub transport, Oracle, model, iPhone, live service, production runtime, activation, or spending was exercised. No independent review or E2E qualification is claimed.

The decisive result is therefore conditional: M06 correctly blocks a wrong-project grant **when** its trusted callback enforces project scope, and correctly withholds after revocation. A permissive callback still accepts the grant. The actual M03 fixture also has `stop_barrier`, `quiescence`, `execution` and `verified_completion` all `UNKNOWN`, so a conservative status-aware callback refuses even the matching `p1` grant. Before live adoption, the actual controller must bind `DocumentGrant.project` to trusted M03 `status.scope[1]`, obtain non-UNKNOWN STOP/quiescence/execution/completion state, and enforce current HEAD/STOP at both initial and final gates. This is consistent with the earlier M03/M04/M05 counterexample.

No STOP was lifted. No blocked or masked operation was replayed. No source owner module was patched.

**Next action:** send the controller trust-boundary result to the M06 owner and the required project binding to M04/M05 owners in #21; require a distinct owner/reviewer check of the actual controller callback before any live-route adoption.
