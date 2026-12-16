# M05 — exact PR94 parser / native negatives reconciliation (2026-12-16)

Verdict: PASS_SCOPE_NATIVE_PROJECTION_RECONCILIATION_20_20 / SELECT_PR94_PARSER_WITH_NATIVE_CORE.

Executed against full exact PR94 parser 3731b4306767f8c4592f65c8c0a6f54d77aedb56, native core b98e569f635597d8f5cf5a63660de4f85ee58592, and historical fixture 979100eaf07db4b9183ea510e83e01c0e26cbf1e. All local Git object IDs verified. mutations.ts wraps the exact 19-entry corruption array extracted from preserved native test blob ba42e9ff78b43a5c8866006ee41455c157b3e5db at commit 5c75d007e55593c0ca866972d9fd2e24a1a1717b. Local transcription and independent remote extraction match blob e47ae018797479cb9db20c1a49028da98754617f.

Actual execution: Node v22.16.0, private scratch, node --experimental-strip-types test.mjs, exit 0. Positive fixture reports and permits disclosure. All 19 native mutations return unknown and disallow disclosure. This executes the parser and exact native mutation inputs, not the native React DOM test or actual server. Native core is a type-only dependency in this parser run; its actual differential execution is separately recorded at 75d4fb81185f33f7e03f201c41270fd01505f36f. Prior PR94 parser scoped tests are reused, not repeated.

Harness f72199efb4811d493f4fb317d468ea91033f10e8; terminal 2dc6368445e42aed32bf1a965dabc58a5dbce7cd; both remote rereads match local hashes. Reproduce in private scratch: copy parser from exact PR94 HEAD 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c as parser.ts, fixture from the same head as fixture.json, core from dd8eeda88b8d786dbd979040a754cfd74d7266d0 as m05-consultation-core.ts, verify hashes then run published harness with mutations.ts.

Select exact parser 3731... with native core b98e..., candidate native view 17f0ba74e647e8b2afe6842d79a1cf873f842272, native test ba42e9ff78b43a5c8866006ee41455c157b3e5db, unchanged fixture 979100... for subsequent offline R3 candidate preparation. Not staged or integrated. No main/ETAT/PR94/Oracle/Quant/device/permissions/STOP/cost/activation change. All four M05 BLOCKs unchanged and C2 STOP / NON_EXECUTED. No independent review claimed.
