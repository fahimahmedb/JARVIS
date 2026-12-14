# M03 DEV — S05/S06 residual composition

Scope: advisory composition only. No new scheduler, persistence, reader, model, runtime, permission or production admission. R4 remains frozen. No real board read, no effect, no host access.

## Source and execution

- Existing Astra strategy.py f7317e0d44448d75efd19e7cf4bfe7b6d6202592 and feedback.py 82e64aafaf7aa9032e69e126cecb8c3743c8e442 at 75b3a1651086fe208aac710ac18ebce354fee9ee; exact excerpts residual_excerpt.py ce6772aba579a5596a736acff6a5dc44ee06543e, seal_excerpt.py 9870935e711c5eb3ae58328539fe25557daeee48.
- Native Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, workflow blob 8f3ca6badbe5c01bca98f693e0b084ef3deeaf98; synthetic native DDL c76b9e8ea1918f02019d02e7715610b46fcd7d5f from existing late-dependency-dev evidence.
- Original tested projector 566be18d026c4f6ae98262210c907ab552021093; candidate handoff e07f03d02f5e02fc28dd8085994149a98a2f6fc4; archive bdbca4f066de2ffa17ee732721368ff0933c9068 contains both exact excerpts, test_residual_handoff.py 1f70442827dca01fae4879d2ab0884d0eb00c6af and terminal.log 11c5774846193afe4665079099b0c63aa309ac1e.
- Actual PID1321 Python3.13.5 SQLite3.46.1, 6/6 input pins, 12/12 methods, exit0. Direct contrast inside test: raw residual with empty uncertain set can recommend an open-claim task; scoped handoff excludes it and descendants while retaining an independent task. Independent brute-force permutation oracle for small portfolios. No separate RED run claimed.
- Actual compatibility rerun PID1404, 12/12 same methods exit0 after #53 merge 2f79245c8e3d85d11733c5ed118c2bd6a2e7fd40, projector 839c9cec298bece06bfb1636105ae2ca9c245239. Sole change to test script is exact replacement of original projector pin with merged pin (resulting script 7bec7225a0ed796023ea31e5d970c401c1866fcc). postmerge.log 76e4a3f812b7e57a92e92a61817754c09c4b6cd4. Not 24 distinct methods.

## Contract and limitations

Require controller-attested same-snapshot planning rows and budget facts; all costs additive serial and same unit, spent and held disjoint, reserve explicit, independence explicit. Native graph dependencies checked exactly; IDs translated via deterministic ephemeral bijection only for existing Astra solver. Scope/version hash binds project/tenant, snapshot/objective, IDs, converted rows and accounting split plus uncertain seeds; correlation only, not authenticated receipt. Projector recheck propagated through existing residual. Native terminal status without independently certified completion, or reopened card with certified completion, adds uncertainty. Existing solver cap 14 preserved. BLOCK on budget insufficiency or non-independent work; UNKNOWN on missing/invalid provenance or incompatible input; STOP on caller running=False only, not a real OWNER STOP observation. No execution grant, no automatic task claim or replay, no real money/economic evidence. Trusted caller must supply exact impact/residual functions and actual source identities, provenance, authority and same-snapshot facts. Missing live admission remains BLOCK.

## Reproduce

Decode residual-evidence.tar.gz.b64 into an isolated temporary directory and unpack. Stage the pinned projector under name m03_graph_projection.py, handoff under m03_residual_handoff.py, existing DDL and exact native workflow under native/hermes_cli/kanban_workflow.py. Run with Python -I -B: test_residual_handoff.py PROJECTOR HANDOFF DDL NATIVE. For merged projector, replace only original projector blob literal in the test with 839c9cec298bece06bfb1636105ae2ca9c245239; verify changed test pin above and repeat command. No project data, no hôte.
