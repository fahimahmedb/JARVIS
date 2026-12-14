# M03 DEV — postmerge restore/strategy composition

## Pins and scope
- PR32 merge 5ae088f428a1c2f0cd2d33edc1bbdf420f607025: restore_preflight.py 02111c4ce0315cb591476a25616014a28ca61bf2.
- PR39 merge 3eba13a59c612eee0b14665161870ad2b6ba52d9: m03_graph_projection.py 8855d815e0767763b05d4ab82f8d5e28cc99bbef, native_tables.sql c76b9e8ea1918f02019d02e7715610b46fcd7d5f, impact_excerpt.py ae3466fdae146e20b8045cba71dc85a8a9cdbf94.
- Native Hermes extract native_excerpt.py bd2556cfa42ddfe6f66011438f5d6a49beb146ed and native_relocate_excerpt.py 2a1d5a84abd6f6e374c80cd858a082a7e2deca9d.
- All six blobs rehashed in executed script. Reproduction: place six exact files alongside test_restore_strategy_composition.py and run python -I -B test_restore_strategy_composition.py. Extra schema and helper callbacks are synthetic fixture adapters. No live authority or scope attestation.

## Executed
PID2856 Python3.13.5 SQLite3.46.1, 6/6, process exit0. Script d1737960dae91ceb2d95ce95d5ab0c26056a5a52; terminal 64b4d5a441e19387dfa830bcc2399747e151485d. Real SQLite backup and native scrub/relocation on six temporary fixture pairs. Source and target bytes invariant during inspection, directories removed.

- clean: comparison clear; source graph DEV_GRAPH_ONLY; target UNKNOWN.
- late edge: comparison clear because faithful, source graph RECONCILE b,c; z preserved.
- interrupted: comparison BLOCK b; graph RECONCILE b,c; z preserved.
- changed step and forged project scope: comparator BLOCK.
- stale source: comparison clear but both projections UNKNOWN.

Every case: resume_authorized=false, execution_authorized=false, completion/quiescence UNKNOWN, foreign identifier excluded from projection. Source attestation flags are synthetic; target explicitly unadmitted throughout. No inference that faithful restore equals coherent strategy or permission. No product mutation, no model, no network/host, no new permission, no activation, no R4. NO_CHANGE_REQUIRED for this exact DEV composition; separate review/qualification not established. Do not replay without relevant delta.
