# Addendum — refresh against current main

Date: 2026-12-15 22:53Z

This addendum supersedes only the main/PR freshness fields in `REVIEW_RECEIPT.md`; it does not change the scoped local test results or the exact candidate blob pins.

## Fresh canonical state

- Current `main` HEAD: `dde29812cba0ab70cc2ab4bf207172345011475c`.
- Compare `c8ec4c3f40511b5276900bdfd99440f9bca4c1ce` → `main`: 7 commits ahead, 0 behind. Changed paths are limited to `ETAT.md`, `docs/oracle/m02/04_STRATEGIE_TESTS.md`, `evidence/oracle/m02/int-ti-traceability-20261215/RECEIPT.md`, and `evidence/oracle/m02/source-validity-review-20261215/RECEIPT.md`.
- Current `ETAT.md` blob: `a59f88fb2d9f17995c8ce661dfb5cc48eefb6a01`.
- `MANDAT.md`, `AGENTS.md`, and `ROADMAP.md` remain at blobs `7e70cc8ad2c11bf31135ba49f27c8f24862b2224`, `60aacdfab4617ce65fbb07360c2ab221e604d411`, and `5acf037462fd33c29af5c11c6bb14769a6a65a80`.

The exact current-main launcher blobs remain unchanged:
- `oracle_qwen_gate.sh`: `1b87f66904d81b4703e1e736e5bc94b92cba995d`.
- `oracle_qwen_repair.sh`: `89c883e4f24b48393aaa50b48f14a48b9de6b102`.
- `deploy/hermes/README.md`: `937401d830b23db4540559d1f3d51326f2f17873`.

The current main versions still contain the historical implementation and do not contain the retirement marker. The global-retirement blocker therefore remains.

## Fresh PR #96 state

- PR #96 remains OPEN / DRAFT / unmerged.
- Head remains `56ce8c28ee1e0bcf328ce6b5ad80d4cdbc806db6`; base recorded by PR remains `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`.
- Current compare `main` → PR head: 5 ahead / 24 behind, `diverged`.
- The latest PR metadata fetch reports `mergeable=true`. This supersedes the earlier transient `mergeable=false` observation in the first receipt snapshot. No rebase or merge was performed.
- The PR review list and PR comment list remain empty at the latest read.

The evidence branch itself is now 2 commits ahead / 7 behind current main, because it was intentionally based on the exact main HEAD at review start (`c8ec4c3...`). It is evidence-only and is not proposed for merge.

## Updated decision

`PASS_SCOPE_PR96_STUBS_AND_TESTS` remains valid for the candidate blobs tested.  
`BLOCK_MAIN_STILL_HAS_LEGACY_LAUNCHERS` remains valid on current main.  
`PARK_PR96_PENDING_DISTINCT_REVIEW_AND_OWNER_INTEGRATION_DECISION` remains the decision. The M02 owner must reconcile the candidate against current main and obtain the required distinct review before any integration decision. This transverse role does not approve, rebase, merge, or activate PR #96.

No source, main, ETAT, permission, service, runtime, model, Oracle/Mac host, Quant data, credential, or token was changed or accessed.
