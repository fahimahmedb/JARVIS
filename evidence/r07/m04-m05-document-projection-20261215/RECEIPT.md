# R07 — M04 document projection → M05 consumer (DEV only)

Verdict: PASS_SCOPE_R07_M04_M05_DOCUMENT_PROJECTION_DEV_ONLY / PARK_LIVE_ROUTE_ADOPTION / NO_CHANGE_REQUIRED_PRODUCERS.

## Base and exact inputs

- Support branch base: main HEAD 914ed5aa914c1c3f85d87f5ec6999484d49f43f7.
- M04 source at that HEAD:
  - jarvis/hermes_document.py blob e77afaed5b0722eb708af82a577d1851cda19d8b; executed function slice _request/document_result, lines 26–86.
  - jarvis/memory.py blob 74fe8113f3512d58450d3342d33ed8cdaebd8d56; executed document contract helpers, lines 18–196.
  - jarvis/core.py blob c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601; executed constants/Refusal/digest, lines 28–47.
- M03 status reused, not rerun: previous R07 support branch support/r07-m03-m05-status-composition-20261215, HEAD at status capture 912f2ff71b98a32b07d9d448bf770d2ae9df6f4a (now an ancestor of current branch HEAD 80b80489353fd3df62ecd8834fd7e3e51f6b19c5 after a main-only merge); source reader blob daf30ea7c869e448ed07d2ea412f4c8c019427e4; status JSON SHA256 c9d3da1aa9a424d7d01203d3200ddfcae6d6fbf0bb04b7ed2a1db7b5402dca32.
- M05 consumer source branch dev/m05-native-terminal-boundary-20261213 HEAD cd93b92726967176acaf8b21e164db1eb5bcfa2e; core blob cc7e45cc1426536651b113f5cff556bc5e5b1139; summary blob 409373b6d4938ac0d14f2ffa12786fe729c10807.
- Executed slice harness m04_slice.py Git blob a10b49ef65c16c469ca3658c21c9e3e65fdfa5f6; witness.py Git blob eeb65931f8353b12e2ff24a660d70f672525ab3d.

## Question and scope

Can the M04 document projection function produce a bounded, complete projection that the actual M05 parseConsultation/summarizeProjection functions accept, when paired with the already-produced M03 status? This is separate from the concurrent R07 M04 GitHub transport → M06 transfer lot and from the prior M03 → M05 fixture-consumer lot.

The M04 implementation is executed as a source-pinned function slice: relevant definitions were copied from the exact file blobs above; unrelated imports/definitions were omitted. The slice is not a full package import. It does not invoke GitMemory, the real Git repository, registry, remote transport or native tool binding. The reader and is_running gate are synthetic DEV fixtures. The synthetic grant uses a fabricated 40-hex commit identifier; it does not assert that a real Git commit exists.

## Executed evidence

Python 3.13.5, Node v22.16.0, TypeScript 5.8.3. Command: python3 witness.py. M05 core and summary compiled with strict TypeScript:

tsc --strict --target es2022 --lib es2022,dom --module commonjs --moduleResolution node --outDir out m05/m05-consultation-core.ts m05/m05-consultation-summary.ts

- Reused M03 status: PASS; PINNED_CLOSED_DEV, fleet sentinel PRESENT_OBSERVED, stop_barrier/quiescence UNKNOWN. No M03 rerun.
- M04 document_result slice: PASS; 52,412 bytes, four UTF-8-safe segments, three searches; projection SHA256 c7d028656aa73d1de2658e2bb5d2ce3fb5ee155b05141f35026251355ace5a46.
- UTF-8 code point crossing a segment boundary handled without corrupting the reconstructed document.
- Revocation during find_many: DOCUMENT_REVOKED; no partial projection returned.
- Reader returning a different commit identity: DOCUMENT_IDENTITY.
- Duplicate query and mismatched commit: rejected before projection.
- M05 strict compilation: PASS.
- M05 parseConsultation accepted the actual M04-produced projection paired with reused M03 status; summarizeProjection returned reported; model receipt, owner reading and business verdict remained UNKNOWN.
- Source-slice and M05 input pins 3/3 checked before and after.

Post-publication reproduction: fetched the witness.py content from this branch, confirmed Git blob eeb65931f8353b12e2ff24a660d70f672525ab3d, and executed that exact file as python3 witness.py (PID 1641, exit 0). terminal.log records this run. m04-projection.json and m03-status.json are the exact inputs/outputs from that run and are SHA/blob-pinned in source-pins.json.

## Limits / decision

This is function-level DEV qualification, not end-to-end. The M04 source fragments are not a full module import; the synthetic reader does not exercise GitMemory or remote GitHub transport, and the synthetic is_running callback is not a real authorization/revocation service. M03 status is reused from the prior R07 test. M05 HTTP route, server authorization, React/Vitest, DOM, browser, Safari/iPhone, native registry, Oracle, model, live service, real project and shared runtime were not exercised. The M05 parser is a client presentation layer, not an authorization boundary or cryptographic source verifier.

No production code, M03/M04/M05 source branch, main or ETAT.md was changed. No permission, cost, activation or deployment. Independent review of this R07 evidence has not been claimed.

Consumer handoff: M05 can use this as a source-pinned M04-projection → M05-view-model compatibility witness. The live route still must compose the authorized M03 status with the M04 projection under server-side authority and source-integrity checks. Adoption remains PARKED pending owner integration/review and applicable admission.
