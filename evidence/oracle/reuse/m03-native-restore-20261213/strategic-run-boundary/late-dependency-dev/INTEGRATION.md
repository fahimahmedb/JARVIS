# M03 S01/S02 — reviewed DEV composition

> **Current DEV reproduction (2026-12-14, after PR #47 and #53).** The historical co-located-dependency statement and candidate pin below apply to the historical PR #39 integration only. They are not instructions for the current projector. No real board or runtime admission.

- Current integrated projector blob `839c9cec298bece06bfb1636105ae2ca9c245239`, merge [#53](https://github.com/fahimahmedb/JARVIS/commit/2f79245c8e3d85d11733c5ed118c2bd6a2e7fd40). The preceding native status boundary `566be18d026c4f6ae98262210c907ab552021093` was integrated by [#47](https://github.com/fahimahmedb/JARVIS/commit/bae3cf119ef3171f63bcb278a9047289820d5709). #53 preserves the latter 5265-byte source as an exact prefix.
- Current `project_graph` imports the exact Hermes native status vocabulary. Stage `hermes_cli/kanban_workflow.py` from NousResearch/hermes-agent commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, blob `8f3ca6badbe5c01bca98f693e0b084ef3deeaf98`, in an isolated native root; verify the blob. An import alone is not identity/admission proof. Missing module or invalid in-scope status fails closed.
- For the native status tests, use the [#47 receipt](../native-status-boundary-dev/RECEIPT.md) and its historical exact projector. For the current timing handoff, use the [#53 receipt](../s01-timing-handoff-dev/RECEIPT.md): unpack the exact archive, stage the pinned DDL and native module, and invoke its test with the current projector SHA. The old RED witness remains historical, not the current implementation.
- For a deliberate rerun of an old regression script on a newer projector, explicitly stage the native root on the isolated Python import path as specified in the #47 receipt, pin the chosen projector, and report a new run separately. Do not silently substitute newer source into historical evidence. No repeat run is required just to consume the existing exact receipts.
- This note corrects documentation only. No new test, native boot, live timing fact, execution authorization, final qualification or R4 unfreeze.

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
