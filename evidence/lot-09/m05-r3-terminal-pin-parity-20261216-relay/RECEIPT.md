# M05 — R3 root terminal pin parity (2026-12-16)

Verdict: FINDING_R3_ROOT_TERMINAL_STALE_SOURCE_PINS / PASS_SCOPE_M05_ROOT_TERMINAL_PIN_PARITY_SOURCE_CHECK / PARK_NATIVE_STAGE_AND_FINAL_PIN_COMPOSITION.

## Reprise
Main observed twice ac0f098d81e931ec647296857dd318aac7a87965; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc, roles e52f1f183569cab448fa78afc4eb49ef93c5a4f9, roadmap 5acf037462fd33c29af5c11c6bb14769a6a65a80, M05 contract b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d read. Repository pull/push/admin reported true, not host admission. Latest M05 #7771285213, #7771197860, #7771029263 consumed without replay; R07 #7771312521 consumed as context. Previous chat physical cessation UNKNOWN; distinct reversible candidate branch, no shared stage or product integration. Existing branch search for terminal-pin returned no match before creation; no global exclusivity claimed.

## Exact finding
Parent R3 branch dev/m05-r3-ingress-floor-guard-20261216 @ 07b2be6c15b615f5910becad5fdf5f8c43a5a89f. Prior receipt 49fbe5d78b03862e2eafc1a9bcdcf7c57d9877cb aligned embedded preparation helper and builder (10/10). It did not cover the separate root terminal check inside m05-stage-native-tmpfs.py before STAGE_PASS. Exact writer 71a910acae7e7ed4ff6545a167d3e0108be38830 and builder cf07a2e909ac8b28fea16b4eb08965098677b2cb were fetched from GitHub. Root terminal map had only nine entries, with three stale values and one missing module:

| Path suffix | Root terminal old | Already selected builder |
|---|---|---|
| m05-consultation-core.ts | a27405c205f2ee66993ca49c2ca33c897a53b888 | b98e569f635597d8f5cf5a63660de4f85ee58592 |
| m05-consultation-view.tsx | 29b28f2e1e67da7512d2a2b55f406efa02ed7488 | 62d7c3ea322e9371e814955e2ddcd2dfa2e29070 |
| m05-consultation-view.test.tsx | 1c82e25de821b0bf2d18583c82b6eb4eaf84875a | 37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2 |
| m05-consultation-summary.ts | missing | d450d8acffd4b3cc306b24f2d2bc6a281aeb682f |

Conditional consequence: even a staged tree matching the helper and builder would encounter BLOCK_TERMINAL_SOURCE_PIN for a stale pin before root acceptance. No stage failure was actually executed or observed.

## Minimal correction
Branch m05/r3-terminal-pin-parity-20261216-relay from exact parent. Source commit 0cfa31baf267a5617864db235af0fa8011969b0b, writer blob 45582149b8fdb50a8958ab8827c89272782f7799. One line replaced: root terminal dictionary now exactly matches the existing builder map. All existing lstat/type/resolve/hash checks, stage accounting, caps, acceptance marker, embedded fixtures, patch, stage runner and builder unchanged. No gate removed; adds previously missing summary pin. Permanent AST regression test commit 85e4861bef5bc770abb152a3bf9cfc9f2f183eef, blob 7be1a262a7942df41295e2b4cb16e172d79f29e9, adds one test method (+14 lines), locates the root terminal loop with BLOCK_TERMINAL_SOURCE_PIN marker and compares its literal dictionary to builder input pins. Permanent Python test NOT_EXECUTED here.

## Executed source checks and challenge
Synchronous JS tool checks on exact GitHub-fetched source text, no importing or executing Python stage/build. Extracted embedded builder runner string, parsed builder pins, parsed embedded preparation helper PINS and root terminal map. Initial extractor rejected Python trailing comma; corrected parsing before obtaining results. Before correction: helper/builder both 10, equal; terminal 9, four discrepancies. After remote write, fetched both versions by immutable commit; actual 10 checks returned true:
1 RED old terminal map rejected by exact key/value comparison.
2 GREEN corrected terminal map accepted.
3 Helper map still equals builder.
4 Delete summary pin in scratch dictionary: rejected.
5 Substitute zero SHA in core pin in scratch dictionary: rejected.
6 Reversing the single changed line recovers exact fetched old writer text.
7 Removing the single added test method recovers exact fetched old test text.
8 Branch HEAD equals 85e4861bef5bc770abb152a3bf9cfc9f2f183eef at verification.
9 Builder blob remains cf07a2e909ac8b28fea16b4eb08965098677b2cb.
10 Both modified file blobs equal their returned write identities.
Compare 07b2be6c15b615f5910becad5fdf5f8c43a5a89f -> 85e4861bef5bc770abb152a3bf9cfc9f2f183eef: 2 ahead / 0 behind, exactly two modified files, writer +1/-1 and test +14/-0. No claim of full checkout, AST unittest execution, git apply, staged tree or host result.

## Boundary
This fixes parity of the *historically selected R3 candidate pins*, not adoption of PR94's later parser/core, current view/test corrections or expanded auth source slice. Final admitted composition must still be reconciled as one coherent set before stage. No new stage, download, install, dependency/build, DOM/browser/Safari, device, auth, service, runtime, permission, STOP, cost, Oracle, Quant, project or activation. No main/ETAT/PR94 change, merge, or promotion. Four BLOCKs unchanged: BLOCK_M05_BUILD_AUTHORIZED_PATH, BLOCK_LOCAL_BROWSER_POLICY, BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF, BLOCK_MOBILE_ENVIRONMENT_ADMISSION. C2 STOP / NON_EXECUTED; C01/C10 PARTIAL; F21/F22 PARK. Next action: consume this candidate in the existing R3 source selection after exact independent review; reconcile the final approved pins and run the permanent test in admitted checkout before any single admitted native stage. Do not replay refused stages or retrieve another archive.

## Follow-up — exact permanent AST test method, source-slice scope

The initial NOT_EXECUTED statement above applies to the complete checkout suite. The newly committed method was subsequently executed unchanged in CPython 3.13.5, with a scratch-only overridden class setup and exact three-line writer slices plus the embedded builder pin assignment. Full-file test source was reconstructed locally and git hash-object verified: 7be1a262a7942df41295e2b4cb16e172d79f29e9. Independently calculated Git blob hashes of remote extracted slices matched local scratch: old writer lines 298–300 107a1fea56976839c6f63d8f089d09e6084e4cc7; corrected writer lines 298–300 03c49aa4cf4f23fc965e90c1f7e4d08ab18682a6; embedded runner pins assignment ce9ac7e333261d4b1227efc99e978c494cc98225. The writer sources each contained exactly one BLOCK_TERMINAL_SOURCE_PIN marker. Neither writer nor builder was imported or executed.

Actual executions:
- python3 -I -S run_slice.py red: exit 1, expected failure at dictionary equality.
- python3 -I -S run_slice.py green: exit 0, 1/1 test PASS.
- python3 -I -S run_slice.py duplicate: exit 1, expected failure at uniqueness assertion (2 != 1).

Harness run_slice.py blob 9c1a09f9c60eb2dd1039a2a41a00cff71f00bce3, SHA-256 ba854294490a042188087741743d90ea94b79b71cf0b57f1a5671fefb39db0c8. Combined exact terminal AST-REGRESSION-TERMINAL.log blob 7775fd823da415ec1792648546d9d211d0770601, SHA-256 dae78dd68a00c3ca54f5a6b496d20a277192f842dda491e5256f61aa8fc2c265. Both published blobs equal local git hash-object outputs and were reread.

Reproduce in private scratch: copy the exact permanent test file from commit 85e4861bef5bc770abb152a3bf9cfc9f2f183eef into test/test_m05_r3_source_pin_consistency.py; extract writer lines 298–300 (with final LF) from parent 07b2be6c15b615f5910becad5fdf5f8c43a5a89f and corrected commit 0cfa31baf267a5617864db235af0fa8011969b0b into old.slice and corrected.slice; decode embedded builder runner from builder blob cf07a2e909ac8b28fea16b4eb08965098677b2cb and extract its pins={...} assignment including final LF into builder-pins.slice. Check the three slice hashes above before running the saved harness. The exact test method is exercised, not the original full setUpClass or five-method suite.

Additional NO_CHANGE_REQUIRED: the same builder already prints PASS_M05_NATIVE_CONSULTATION_DOM_TEST 8/8 and retains the unnumbered TEST_PASS marker. No historical 3/3 wording remains in that runner; no duplicate correction.

Local sandbox inspection: /mnt/data contains only JARVIS-reference.md; current working directory not a Git checkout; Python 3.13.5 and Node 22.16.0 present; /var/lib/jarvis-qual/hermes-source not present or not visible in this container. No host lookup, download, install, stock access, build or native test. The complete checkout suite remains NON_EXECUTED; the source-slice test does not admit stage, Safari, DOM or physical iPhone. Four BLOCKs, C2 STOP and all original limits remain.
