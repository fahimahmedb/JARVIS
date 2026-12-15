# M05 — Common-fixture composition of mobile witnesses, 15 December 2026

Decision PASS_SCOPE_LOCAL_WITNESS_COMPOSITION / REUSE / NO_CHANGE_REQUIRED / PARK_REAL_OBSERVATION. Claim #21/7733933001, after #7733904060 and OWNER #7733330590. Distinct from the two component suites (not rerun); no product code, new gate, server, test framework or registry. Only invented common fixture, no STOP/blocked/masked request or associated data, no real device/browser/driver, Oracle/Mac/Quant or project access, no right/cost added or automation. Old physical activity UNKNOWN.

Exact sources GET and local git hash-object before/after, 2/2:
- mobile-observation.mjs at 82f8bfb8a6acaeef96c257ff21ad9b21e5bcc688, 5560bb2e4b9be30c7ef9eafb58607bdc9a313f2e.
- mobile-lifecycle.mjs at 5ee6362dc9590cb5e5b69afe0b6deceee6898871, ef4d3e1298ea7708e3868cbf53d914a111bd3b4a.

Actual Node22.16.0 Linux, node --check composition.test.mjs and node --test composition.test.mjs, 7/7 methods, exit0 shell0. New common DOM/geometry/clock doubles with real Node EventTarget. No native renderer or app state machine executed. The fixture explicitly controls displayed states; do not infer correct product transitions from test. Seven cases:
1. Geometry observation does not fabricate lifecycle event or disclosure action in fixture.
2. pagehide/online/focus hidden with unavailable snapshot; deliberate contradictory fixture open detail remains recorded as such, no product state inferred.
3. pageshow then unavailable and subsequent ready snapshots are separate observations.
4. Two independent contexts can produce exactly equal local sequences, times and snapshots; then one loses an event. Same seq and geometry are not continuity. Do not concatenate contexts or infer complete history from last seq when dropped>0.
5. On removal of synthetic marker, geometry refuses subject but previously attached lifecycle witness still records fixed event metadata until explicitly detached. Caller must detach before leaving admitted test context; marker is not authority, no automatic reattach. No product patch, no dynamic monitor.
6. DOM proof count1 with zero-size rectangle is not proof of visual visibility or successful reading.
7. Geometry getter throws while lifecycle witness remains independently observable; no fabricated geometry result, no arbitrary proof/summary export in combined JSON.

No change required to either source in its stated test-only contract. Context identity and scope are supplied by the existing admitted test session and exact artifact/receipt, not these local counters. Any lost trace, failed observation or destroyed document is UNKNOWN for that segment. No actual Safari, BFCache, physical touch, server reachability, STOP, authorization, security or app compatibility proven.

Archive archive.b64 Git ee25983f44387a91ad21e68f883cedbebcacdae6, gzip JSON map 2614 B SHA256 6a22d4e6839273b528dc7ead7c61b166b783958c5de315f397cd18fb9e151be9, uncompressed 7818 B, base64 3488 chars + LF. Members composition.test.mjs 51cfeaf6eda819a0f136aa61f4133e66c63efb38 (5905 B, SHA256 79598bdec41f84fcbe2fe7f7c64fa8858b4295245ee83398ff0622371f3a193f); terminal.log c57c314588e01c85917ac16851055b90a4cc629a (1756 B, SHA256 4c6020e96e1f421f9590863b97a05a7e752edf71f400e8fdf289b3fde58af0fa). Reproduce in new private scratch, decode only these two files and copy exact two pinned sources above; verify all four Git objects, node --test composition.test.mjs. No duplicated source stored in this archive.

Next: genuine independently admitted browser environment, exact available renderer, existing eight native tests, then complementary presentation/lifecycle observations and distinct physical iPhone recipe if admitted. Current Chat browser policy refusal and stage #7698321540 remain BLOCK, no alternate browser launch, no consumed trials replayed. C01/C10 PARTIAL, F21/F22 PARK; main, contract, ETAT and technical branch untouched. No new gate.
