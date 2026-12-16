# M03 — single-lease documentary cycle, synthetic DEV candidate
2026-12-16. Owner: M03. Parent 2a26fe496c4f205af95afa41dca59dccab16d3c2. Main observed ac0f098d81e931ec647296857dd318aac7a87965. No main/PR99/M04 modifications, no promotion, no runtime admission, no real projects, no credentials. Existing STOP/PARK unchanged. Previous thread status UNKNOWN; independent scratch and branch, not a claim of quiescence.

## Changes and evidence
- Existing cycle now offers an explicit trusted in-process document observer for synthetic DEV; default path unchanged. Store.run_once retains its single claim and original lease for finish. Observer receives a copy of the lease, the matching scope, and an internally derived grant from the active task's exact pinned source origin. No second claim.
- Require complete ordered page coverage using existing verify_document_pages and check reconstructed source hash against lease; recheck active scope and Git head; Store.finish separately reobserves fixture. Plain proposal without pages rejected.
- Exact tested blobs: jarvis/core.py 6ee851cedb498dce873345b23a62550961ce6610; jarvis/supervisor.py a2d1f7049a74037612a70315e46b7fba0257bb63; tests/test_supervisor.py 32065d1261db066994b594afd66f85fdc8238181.
- Dry three-way merge of overlapping files with PR99 head a1b8c0c180a0661059223985c967eef91091ef9b, common base d8197626e673ef6f91d9372c87bdf6d221765bf8: textual conflicts in core and test_supervisor; supervisor merge compiles only. No adoption or merge. PR99 T8 remains FAIL/PARK.
- RED: 9 errors for absent cycle callsite; first GREEN: 9/9. Challenge RED: fabricated correct proposal without documentary read obtained DONE_VERIFIED. Correction: page coverage/identity plus independent fixture verification. Final targeted 14/14 PASS. Intermediate drafts not separately committed; historical raw journals retained.
- Regression actually executed on Mac scratch, Python 3.13.7: python3 -S -B -m unittest discover -s tests -p 'test_*.py' -v; exactly 8 selected test modules, 19/19 source/test blob pins checked; 101 tests, 79.953s, OK, exit 0. Synthetic fixtures, loopback model endpoint, local synthetic subprocesses only. Not a complete repository checkout/suite or Oracle/Hermes test.

## Limits / disposition
PASS_DEV_CANDIDATE_SINGLE_LEASE_AND_PINNED_PAGE_COVERAGE. PAGES_VERIFIED does not authenticate actual transport or an independent reader; a trusted callback with exact bytes can supply valid pages. No real document authority, explicit objective_version or protected origin proven; cross-thread behavior and actual native runtime remain UNKNOWN. Git head recheck is not atomic with finish. No real STOP lifted; synthetic STOP and revocation tests only. No activation or integration into main. C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK and existing PARK dispositions unchanged. Oracle reported offline. Reviewer distinct remains required. Next independent step: demonstrate cycle consumption by the existing strict M04 adapter in synthetic DEV only; native/runtime integration remains gated.

## Raw evidence
- regression.log sha256 bde4763ff038730986930e44bd5de3dbb5f9924c71033524de78ca9797b4ff36
- cycle-final.log sha256 f1b4bf831a9e93c9c2a4a13a062d6600ae5f109695d9a7f445860796ee76b0a3
- PINS.txt sha256 0304196347f9b601fa76638aaf57cd1db7c6af080250c3581887f23c5b585200
- All raw evidence blobs in this tree are byte-for-byte copies from the private scratch, verified by git blob SHA.
