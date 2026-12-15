# Addendum — refresh against current main

Date : 2026-12-15 22:53Z

This addendum supersedes the earlier freshness snapshot in this file. It does not change the scoped local test results or the exact candidate blob pins.

## Canon refreshed

- Current `main` HEAD : `6401e2fc21c891c00f7c2be44063d488699550e6`; a compare of this exact SHA to `main` returned `identical`.
- Current `ETAT.md` blob : `1dd81d4dff3952d38a9703de52d40e9da0652d38`.
- `MANDAT.md`, `AGENTS.md`, `ROADMAP.md` remain at `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, `60aacdfab4617ce65fbb07360c2ab221e604d411`, `5acf037462fd33c29af5c11c6bb14769a6a65a80`.
- Since the original review base `c8ec4c3f40511b5276900bdfd99440f9bca4c1ce`, `main` is 8 commits ahead. The intervening changes remain confined to `ETAT.md`, `docs/oracle/m02/04_STRATEGIE_TESTS.md`, and the two M02 evidence receipts `int-ti-traceability-20261215/RECEIPT.md` and `source-validity-review-20261215/RECEIPT.md`. No launcher or `deploy/hermes/README.md` path changed.

The exact current-main blobs are still:
- `deploy/hermes/oracle_qwen_gate.sh`: `1b87f66904d81b4703e1e736e5bc94b92cba995d`.
- `deploy/hermes/oracle_qwen_repair.sh`: `89c883e4f24b48393aaa50b48f14a48b9de6b102`.
- `deploy/hermes/README.md`: `937401d830b23db4540559d1f3d51326f2f17873`.

Both current-main launchers still lack the retirement marker and retain their historical implementation. The blocker is unchanged.

## PR #96 refreshed

- OPEN / DRAFT / unmerged; head `56ce8c28ee1e0bcf328ce6b5ad80d4cdbc806db6`; base `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- Current compare `main` → PR head: 5 ahead / 25 behind, `diverged`.
- The latest PR metadata fetch reports `mergeable=true`; this is only GitHub's current mergeability field, not a review, authorization, or integration decision.
- PR review list and PR comment list remain empty.

The evidence branch is now 3 commits ahead / 9 behind current main. It remains evidence-only, is not proposed for merge, and must not be used to update ETAT.

## Decision remains

`PASS_SCOPE_PR96_STUBS_AND_TESTS` for the exact candidate blobs tested.  
`BLOCK_MAIN_STILL_HAS_LEGACY_LAUNCHERS` on current main.  
`PARK_PR96_PENDING_DISTINCT_REVIEW_AND_OWNER_INTEGRATION_DECISION`.

No source, main, ETAT, permission, service, runtime, model, Oracle/Mac host, Quant data, credential, or token was changed or accessed.
