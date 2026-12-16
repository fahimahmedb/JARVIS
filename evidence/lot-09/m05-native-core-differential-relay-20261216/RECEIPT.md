# M05 — exact native vs stale reader differential (2026-12-16)

Verdict: PASS_SCOPE_NATIVE_READER_DIFFERENTIAL_6_6 / FINDING_STALE_EVIDENCE_READER_REGRESSION / KEEP_NATIVE_CORE_PIN.

Identities: native core b98e569f635597d8f5cf5a63660de4f85ee58592, extracted from pinned writer 45582149b8fdb50a8958ab8827c89272782f7799 and saved verbatim in prior M05 candidate commit dd8eeda88b8d786dbd979040a754cfd74d7266d0. Stale core 3199bb1029367c2a2d446aaf3c827e304f358c06 from PR94 current 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c. Local native source transcribed; stale source reconstructed by reversing observed exact edits; git hash-object verified both, and harness checks both full Git blob IDs before importing exact modules. No fragment-only reader execution.

Actual execution: Node v22.16.0, local private Linux scratch, node --disable-warning=ExperimentalWarning --experimental-strip-types --test core-differential.test.mjs, exit 0, 6/6 PASS. All fetchers injected, synthetic envelope (not a qualified M04 projection), fake performance.now and synthetic digest where applicable, no network/real browser.
- Delayed timer scenario at monotone 8001 ms: native unavailable/abort=true; stale ready/abort=false.
- Two resume requests while pending: native 1 request and first signal not aborted; stale 2 requests, first signal aborted.
- 401 and 503 (two cases): native aborts unread body; stale leaves signal un-aborted; both do not parse body and report appropriate view status.
- Fingerprint resolved after monotone 251 ms: native ready with null fingerprint; stale retains late synthetic fingerprint.
- Nominal no-crypto read: both ready, null fingerprint.

Executed harness blob 4437371eaf5d03c9e6b17fa09987c57a9d0203d0, SHA-256 ade96808713fff854c47244be0849596fd9c49a20d89279663d44b78f6b04a01; terminal blob a417c98988e6cf51d346d75dfade81d55eb2450b, SHA-256 b11e2ea02894c693017d362de3df21d6d4cff9243d96db339e32041ca62932f3. Both remote rereads match local git hash-object. Reproduce in private scratch: copy full native source from earlier evidence commit dd8eeda88b8d786dbd979040a754cfd74d7266d0 as native.ts, exact PR94 core as stale.ts, verify pins then run harness. No claim of browser timer precision, actual transfer cancellation, lifecycle DOM, or iOS performance. No claim of independent reviewer.

Decision: keep native core b98e... in R3; do not promote stale core 3199... despite prior scoped PASS on different cases. Prior native UI preservation receipt 5c75d007e55593c0ca866972d9fd2e24a1a1717b remains candidate, not native integration. No main/ETAT/PR94, service, runtime, stage, auth, permission, STOP, cost, Oracle, Quant, project, installation, browser, device or activation changed. Four M05 BLOCKs unchanged, C2 STOP / NON_EXECUTED. Next: reconcile exact parser on native projection negatives, keep native protections and all admission gates.
