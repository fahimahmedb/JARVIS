# M05 — Preparation of independent mobile presentation observation, 15 December 2026

Decision PASS_SCOPE_LOCAL_OBSERVER_FIXTURES / READY_SOURCE_ONLY / BLOCK_MOBILE_ENVIRONMENT_ADMISSION.
OWNER #21/7733330590; claim #7733599883. No access to Oracle or Mac, no browser/driver started, no download/installation, no remote device/service, no automation workflow. No product, contract, ETAT or main change. No replay of #7698321540, BLOCK_LOCAL_BROWSER_POLICY, trials 01/02 or STOP/blocked/masked request. Old chat physical activity UNKNOWN.

## Reuse and scope

Main 03549909144c30fbf7551e6e5c5078b7496fa24f; native evidence HEAD cd93b92726967176acaf8b21e164db1eb5bcfa2e, current PR27 head 8c308fb9a99702019d884c518232641af0e45fe1. Native integrated receipt at 6f37e9db6645440a63c7f3a77138bcab205ec543, blob 275ea559738f7a3190f924ebb825d77f9c71e43c (#7685297841): native deps/build, sealed 1225-file artifact, 3/3 historical DOM, HTTP loopback evidence, generation retired. Archive contains evidence, not the bundle. Do not copy from retired state or infer artifact still exists. C01/C10 PARTIAL; later eight native tests NON_EXECUTED. Preserve existing source choices and review boundaries; no repin. Native view 62d7c3ea322e9371e814955e2ddcd2dfa2e29070, candidate suite 37cd1147e32cc6a4ff8b5544460fb1bf3a2b7bf2. V8 GET static check: all 13 exact strings used by observer present in the view; eight exact test titles extracted, no test execution from that read.

## Environment inventory (passive, no browser driver invocation)

Linux x86_64 Chat; Python 3.13.5, Node 22.16.0, installed Playwright Python 1.57.0. No xcodebuild/simctl on checked PATH. Package deviceDescriptorsSource.json 54125 bytes, SHA256 fb50035fba65f5470a2e4776e54043a27625e73831eb3bb9e758bb2887e348bd. Direct JSON read only: iPhone SE 320x568 DPR2; iPhone 13 390x664 DPR3; iPhone 13 landscape 750x342 DPR3; iPhone 15 393x659 DPR3; iPhone 15 landscape 734x343 DPR3. All five descriptors mobile=true, hasTouch=true, defaultBrowserType=webkit. These are emulation presets, not measurements on a phone. Browser availability/admission not established; no attempt on this environment due to existing policy refusal. Do not interpret installed package as a permitted alternative.

- Playwright emulation/WebKit can measure browser layout and test touch-like actions on an independently permitted fixture host, but not physical iOS, system lock, real transport or user validation. WebKit builds differ from released Safari; offline emulation is insufficient for real WebSocket loss. Sources: https://playwright.dev/docs/browsers and https://playwright.dev/docs/emulation (official docs checked 15 Dec).
- Apple iOS Simulator comes with Xcode on supported macOS, distinct from physical hardware. No Mac modification permitted; no other available authorized simulator established. Sources: https://developer.apple.com/documentation/safari-developer-tools/installing-xcode-and-simulators?changes=_2_10 and https://developer.apple.com/xcode/system-requirements/.
- GitHub-hosted private-repo compute draws on account allowance and can incur cost; macOS more expensive. Actual account quota, hard cap and authorization UNKNOWN. No workflow or runner requested. Sources: https://docs.github.com/en/billing/concepts/product-billing/github-actions and https://docs.github.com/en/billing/reference/product-usage-included?utm_medium=referral&utm_source=aiidelist.com. No extra expenditure incurred by the local preparation; actual account-wide bill UNKNOWN. No third-party device cloud or private data transfer.

## New test-only witness

mobile-observation.mjs is a self-contained, read-only function observeMobile(doc, win), not product code, not an admission gate, not a browser launcher. On a separately admitted synthetic view only, an existing test harness can evaluate this function in its page context. It records numeric viewport, document/main, control/proof geometry, recognized fixed status counts and aria-expanded, never returns raw proof or arbitrary text. It does not navigate, click, fetch, or mutate the DOM. Exact marker recognition is not authorization, layout metrics are not a rendered screenshot or accessibility tree, status counts are not actual visibility. No new pass threshold or criterion.

Node 22.16.0 Linux scratch. Initial 10/10 internal Node test methods, PROCESS_EXIT=0 in log, outer tool status 1 contradictory; no claim of wrapper success and no replay of the initial command. Challenge found actual defect in our probe: serialized function lost module-scope helpers, ReferenceError in fresh VM. Minimal correction moves helpers inside function, preserves output. Corrected execution node --check both files then node --test mobile-observation.test.mjs, 11/11 methods (including 10 regressions not counted twice), PROCESS_EXIT=0 and SHELL_RESULT=0, outer successful response. Tests use invented JS doubles and Node VM only; no real browser, DOM, WebKit, Safari or mobile test. Counterexample proves first probe not portable across context serialization; corrected VM test establishes self-contained function only, not actual browser compatibility.

Archive archive.b64, Git f6ef98afb7f3daecb6740322faea89fe19b0971a; strict base64 of gzip JSON map 3635 B SHA256 410de0cb4795114ce0a229ea9897f2f03b15be2aea13e658bd2c402441c0d60a, uncompressed 20727 B. Decode in fresh private scratch, only the six named files, verify hashes then run node --test mobile-observation.test.mjs (initial code needed by discriminant). Preserve historical logs rather than overwrite.

| File | Git blob |
|---|---|
| initial-observation.mjs | d3c8c75a81cdcc943575ec16b9ca88eb1c32f2d1 |
| initial-observation.test.mjs | abd0f198b0b4c18ffe6efc73373b573a166400c1 |
| initial-terminal.log | 6daf56ea0d7afb2464ed608cc4427f353f06dd7f |
| mobile-observation.mjs | 5560bb2e4b9be30c7ef9eafb58607bdc9a313f2e |
| mobile-observation.test.mjs | 0a86389e96a43fcd64c8c058737903d0e2072296 |
| terminal.log | 4958aecc352c30fbc775cd855fcc48265da85bc2 |

## Next independent environment, when actually admitted

Use existing exact native renderer/fixture on an authorized isolated environment, no new route or server, no credential export. Record engine/build, profile, artifact identity and test scope before observation. Reuse eight native cases without changing thresholds. New complementary manual presentation observations only: initial collapsed proof; touch-open/close and reach bottom of proof on 320px and 393px portrait; landscape observation; distinguish horizontal scroll from expected vertical scroll; compare actual geometry/labels with screenshots and operator observation. On failure, isolate evidence and correct minimally within M05. Separate actual lifecycle event ordering and backend auth/revocation from layout. Emulated viewport does not establish real Safari, C01/C10, physical touch, VoiceOver, iOS lock or OWNER validation. Do not use network-emulation or local script as proof of STOP/quiescence. No new browser execution in refused environment, no replay of consumed trials. Genuine independently admitted mobile environment and exact renderer access are the missing conditions; build BLOCK remains separate. PR88 reviewer COMMENT favorable on its exact static delta (#7733350065); no APPROVE or proof of separate identities, not part of this test.
