# M05 — Passive lifecycle witness, independent mobile preparation (15 December 2026)

Decision PASS_SCOPE_LOCAL_EVENT_WITNESS_FIXTURES / READY_SOURCE_ONLY / PARK_REAL_OBSERVATION. Claim #21/7733753465 after #7733731542; OWNER #7733330590. Distinct from presentation geometry witness 82f8bfb8a6acaeef96c257ff21ad9b21e5bcc688 and eight native tests, not a replay or new product gate. Only invented fixtures; no STOP/blocked/masked request or associated data, no browser/driver, no Oracle/Mac/Quant, no real project, no right or cost added, no automation or product/main/ETAT changes. Old physical activity UNKNOWN.

## Subject and implementation

Main 03549909144c30fbf7551e6e5c5078b7496fa24f, native evidence cd93b92726967176acaf8b21e164db1eb5bcfa2e, exact native view 62d7c3ea322e9371e814955e2ddcd2dfa2e29070. GET static check: observer list, all seven native registrations and all seven removals agree exactly, target and order. The document listens for visibilitychange; window for focus, online, pageshow, blur, offline, pagehide. No unload/beforeunload listener, no extra lifecycle route. Native suite 37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2 remains NON_EXECUTED.

mobile-lifecycle.mjs ef4d3e1298ea7708e3868cbf53d914a111bd3b4a: test-only attachLifecycleWitness(doc, win, limit=64), self-contained for an already admitted synthetic page context. Bounded first-N trace, sequence, explicit dropped count, local performance clock, reported visibility and navigator.onLine, persisted only for page transition events, isTrusted as observed. No arbitrary payload, content export, timer, fetch, storage, navigation or DOM change. Guard recognizes fixed synthetic markers only, not authority. Passive listeners are instrumentation, not proof of no observer effect on actual browser. Idempotent detach and rollback of attempted registrations; if removal throws, cleanupErrors makes failure explicit and callback is inactive, no assertion that listener was removed.

## Tests actually executed

Linux Chat, Node v22.16.0, private scratch, node --check both files then node --test mobile-lifecycle.test.mjs. First 11/12, exit1: test oracle mistakenly expected six timestamps for seven events following initial sample. Actual sequence 2..8 correct; failure log retained. Only corrected test expectation to Array.from({length:names.length},(_,i)=>i+2); source unchanged. Final 12/12, exit0 and shell result0 (11 regressions not counted twice). Real Node EventTarget, invented DOM/window/clock doubles, no actual DOM or browser. Challenges: focus/online while hidden after pagehide remain hidden; no foreground or product state inferred. Three dropped events out of five with capacity2; partial registration throwing after fourth add removes all four attempted listeners; cleanup failure count6 with inactive callbacks, not proof of physical removal. Serializing function in fresh Node VM preserves callback operation; no network, no default prevention, independent listener still called, arbitrary fake payload not exported. No test of genuine page suspension, BFCache, physical iOS or authorization.

Archive archive.b64 Git 13b6bd12864dd3436bdb1b3484932e31265b950a, gzip JSON map 4088 B SHA256 672d21d40e37ce3343a4fd71ab5246d5d516e94b67b2ad312bb3db33b4d4f553, uncompressed 20784 B, base64 5452 characters + LF. First archive transcription rejected before write by length check; corrected using exact 900-character segments, remote Git pin matches local.

| Member | Git blob |
|---|---|
| mobile-lifecycle.mjs | ef4d3e1298ea7708e3868cbf53d914a111bd3b4a |
| initial-lifecycle.test.mjs | 0d70aefd5469efed529958a9928e2e7c8e67a44d |
| initial-terminal.log | 54ce5186d9763d34914a970e3a845b0f9af0c130 |
| mobile-lifecycle.test.mjs | c87dba792995023a95d66d640e7b2db58a0f6ad9 |
| terminal.log | b3b901ff310915b2ddf87bf5d515b0f5946e228f |

Decode strict base64, decompress JSON, materialize only five named files in fresh scratch, verify hashes; node --test mobile-lifecycle.test.mjs. Initial log must not be overwritten.

## Use after admission only

Keep witness in the existing test context, attach once on the exact separately admitted synthetic view, read and detach locally. Pair with geometry witness and actual network/renderer observations in that context. Explicitly record when trace unavailable after page destruction, truncated or cleanup error; do not merge traces from different contexts into one uninterrupted history. persisted=true and isTrusted=true would describe browser-reported events, not prove physical device, real suspension, network loss or STOP/quiescence. The trace starts after recognition of the mounted fixture, not before initial load; no claims about earlier events. Do not equate window.online with server reachable, nor local status with source current. Real browser evaluation, WebKit/Simulator/physical device, build and eight native tests remain NON_EXECUTED for this lot. No rerun of BLOCK_LOCAL_BROWSER_POLICY/#7698321540/trials 01/02. C01/C10 PARTIAL. Next: independent environment effectively authorized plus exact renderer access; only then run existing native tests and complementary mobile observations. No additional gate.
