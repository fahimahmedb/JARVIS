# M03 S01/S02 — reviewed DEV composition

> **Reproduction update, 2026-12-14 (DEV only).** The commands and ten-blob manifest below describe the historical integration [PR #39](https://github.com/fahimahmedb/JARVIS/pull/39), merge `3eba13a59c612eee0b14665161870ad2b6ba52d9`, not the moving main tree. For exact historical replay, stage that immutable tree in disposable local scratch: its projector is `8855d815e0767763b05d4ab82f8d5e28cc99bbef`. Do not substitute a newer projector under that historical hash.
>
> [PR #47](https://github.com/fahimahmedb/JARVIS/pull/47), merge `bae3cf119ef3171f63bcb278a9047289820d5709`, introduced the native status import. Its [receipt](../native-status-boundary-dev/RECEIPT.md) gives the exact module pin and isolated staging instructions. The standalone/co-located dependency statement below is historical: later projectors require the pinned `hermes_cli/kanban_workflow.py` blob `8f3ca6badbe5c01bca98f693e0b084ef3deeaf98` at Hermes commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, staged in a separate native root. Missing import returns UNKNOWN; do not mock statuses to obtain a PASS or interpret that UNKNOWN as a native regression.
>
> [PR #53](https://github.com/fahimahmedb/JARVIS/pull/53), merge `2f79245c8e3d85d11733c5ed118c2bd6a2e7fd40`, adds the S01 timing handoff, projector `839c9cec298bece06bfb1636105ae2ca9c245239`. Use the [timing handoff receipt](../s01-timing-handoff-dev/RECEIPT.md) for its exact archive, prior/candidate pins and invocation. The historical 13/13, 7/7 and 11/11 below belong to PR39; PR47 reran the 7-case run-boundary regression on its own candidate. PR53's 12/12 is its distinct handoff suite. Do not recast these as a new replay of all historical suites on PR53. No live reader, timing provenance, authority, ETA or runtime qualification follows from any replay. R4 remains frozen.
 

REUSE only, 2026-12-14. Source candidate 8855d815e0767763b05d4ab82f8d5e28cc99bbef from c068f767131b71be1b77c83540695bc877d0d24a; prior consolidation 7d3e09d0cc6d55dd708ded8905c5054dcb63013d. The ten original blobs are preserved byte-for-byte; no code or test assertions changed. Original RECEIPT.md describes the historical tests and historical scope, not this integration.

Independent review [#7708641116](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7708641116) on exact candidate favorable, PASS_SCOPE_M03_LATE_DEPENDENCY_MULTI_PARENT_REVIEW / NO_CHANGE_REQUIRED, 5/5 reported by reviewer, not reexecuted by M03 in this lot. Reviewer script/log blobs 1eae39817d638eaac142cc0368dfec8ea5c4adda and 2b8496af423e0e8fa79bc270fab29c75b9996bf6 could not be fetched in this repository; review text and inline reproducer remain in comment. No independent approval of an altered candidate claimed.

## Exact files

- m03_graph_projection.py 8855d815e0767763b05d4ab82f8d5e28cc99bbef
- m03_graph_projection_original.py 1c0370c3bc6a772138d907074b8d39b1069a402d
- native_link_excerpt.py 79bba09d8cd9091e64a4b1ad6ba4e42a258d8b11
- native_tables.sql c76b9e8ea1918f02019d02e7715610b46fcd7d5f
- impact_excerpt.py ae3466fdae146e20b8045cba71dc85a8a9cdbf94
- test_late_dependency.py c0dee39055afe7deafd6b334f967c1040d03f90b
- test_native_run_boundary.py 91ed99373e99dd67fdb940e20d45f7063fc9247c
- test_m03_graph_projection.py 503684f3809fb1bffb8f09c90b22af9e6afd648f
- terminal.log 0b3223b1dd5ac8ac9a983b080802115f82ccfd76
- RECEIPT.md 03d8dac599cd7d7f968ffdf0974fe20324d97006

## Reproduction in a disposable local environment

All dependencies of these fixture tests are co-located; use standard-library Python only, no Hermes server/model. Do not execute against a real board.
```sh
python -I -B test_late_dependency.py m03_graph_projection_original.py 1c0370c3bc6a772138d907074b8d39b1069a402d
# historical RED expected exit 1
python -I -B test_late_dependency.py m03_graph_projection.py 8855d815e0767763b05d4ab82f8d5e28cc99bbef
python -I -B test_native_run_boundary.py m03_graph_projection.py
python -B test_m03_graph_projection.py
```

Historical results: RED 9/13, GREEN 13/13, regressions 7/7 and 11/11; terminal.log original exact. No new test count in this REUSE integration. Old projector is retained only as RED witness, not a second active implementation. Actual Astra strategy.impact excerpt is a fixture dependency; caller must use an independently admitted current reader and exact scope, not client-supplied attestation. PINNED_CLOSED_DEV is not current. No scheduling, writes, execution admission, live restore, production promotion or final qualification. R4 frozen, no new authority.

Base observed 5689049300aee52fe42c42b052ec967ff004e4f3; no overlap with previous M03 restore integration 5ae088f428a1c2f0cd2d33edc1bbdf420f607025. This is a narrow DEV evidence/candidate delivery, not a new runtime or service.
