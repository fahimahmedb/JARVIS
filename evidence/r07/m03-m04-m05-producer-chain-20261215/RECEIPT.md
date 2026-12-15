# R07 — M03 + M04 → M05 producer-chain composition (DEV only)

**Verdict:** `PASS_SCOPE_R07_M03_M04_M05_PRODUCER_CHAIN_DEV_ONLY_WITH_PROJECT_BINDING_LIMIT` / `PARK_LIVE_ROUTE_ADOPTION` / `BLOCK_PROJECT_BINDING_UNPROVEN`.

## Canon and collision check

- Fresh `main` HEAD: `465362b2400bf7df81ba9cc9cbe9094c3d44e0b7` (2026-12-15 22:32:17 UTC).
- Compared with the prior R07 base `914ed5aa914c1c3f85d87f5ec6999484d49f43f7`: exactly five commits, modifying `ETAT.md` only. The three M04 source blobs were re-fetched at the new HEAD and remained `e77afaed…`, `74fe8113…`, `c5c97ad8…`.
- Existing R07 M03→M05 and M04→M05 receipts were read and not replayed. Their terminal comments remain #7740436399, #7740792322, #7740884260 and #7740900987. The old R07 chat's physical activity remains `UNKNOWN`; this lot used a distinct scratch and a new support branch, so it does not claim global quiescence or exclusive takeover.
- New branch target: `support/r07-m03-m04-m05-producer-chain-20261215`, based on the fresh main SHA above. No M03/M04/M05 source branch, product code, `main`, or `ETAT.md` was modified.

## Question and exact source inputs

Does the actual DEV output of M03 `read_status`, composed with the actual M04 `document_result` projection, fit the existing M05 `parseConsultation` and `summarizeProjection` consumer functions in one run?

- M03 source: `m03/dev-pinned-read-status-20261213` HEAD `0ccd68d542c8ef69053c9a9c385cd837c8dfde2f`; file blob `daf30ea7c869e448ed07d2ea412f4c8c019427e4`.
- M04 sources at fresh main: `jarvis/hermes_document.py` blob `e77afaed5b0722eb708af82a577d1851cda19d8b` (lines 26–86), `jarvis/memory.py` blob `74fe8113f3512d58450d3342d33ed8cdaebd8d56` (lines 18–196), `jarvis/core.py` blob `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601` (lines 28–47); all three blobs were re-fetched unchanged at main `465362b2400bf7df81ba9cc9cbe9094c3d44e0b7`. Executed `m04_slice.py` is a function-level extraction; its own Git blob is `2237e05ab0a45f7edcdc7cfded98fa822af86e14`, SHA256 `ec97a08f35408da54d4ee1d237f15da77a01e75c08fb90334159ce4a6e55b5da`. It is not represented as a byte-identical full source module.
- M05 source: `dev/m05-native-terminal-boundary-20261213` HEAD `cd93b92726967176acaf8b21e164db1eb5bcfa2e`; core blob `cc7e45cc1426536651b113f5cff556bc5e5b1139`, summary blob `409373b6d4938ac0d14f2ffa12786fe729c10807`.

## Executed evidence

Command: `python3 -I -B witness.py`. Runtime: Python 3.13.5, SQLite 3.46.1, Node v22.16.0, TypeScript 5.8.3. Exit code 0.

1. **M03 actual producer:** `read_status` ran in a child process as UID 65534 against a root-owned, read-only synthetic SQLite board. Two in-scope tasks were returned. `fleet_sentinel=PRESENT_OBSERVED`, while `stop_barrier`, `quiescence`, `execution`, and `verified_completion` all remained `UNKNOWN`. The SQLite inode/SHA stayed unchanged and no WAL/SHM/journal sidecars appeared.
2. **M04 actual producer function:** `document_result` ran over 40,824 bytes of synthetic UTF-8 document content, three pages, and three literal queries (`BLOCK_LATE`, `PASS_FIXTURE`, `ABSENT`). It returned `controller_coverage=COMPLETE_VERIFIED`, `model_coverage=EXCERPTS_ONLY`.
3. **M05 actual consumer:** strict TypeScript compilation passed; Node executed the actual `parseConsultation`, `summarizeProjection`, `canDiscloseProjection`, and `createConsultationReader` exports using the outputs from steps 1 and 2. A mocked fetcher confirmed the reader requests `/api/status` with GET, same-origin credentials, no-store cache and redirect error; it published `ready`, then `suspend()` published `unavailable`. Nominal result: reported projection, `modelReceipt=UNKNOWN`, `ownerReading=UNKNOWN`, `businessVerdict=UNKNOWN`.
4. **Revocation challenge:** the M04 running guard was revoked after the reader returned. `document_result` raised `DOCUMENT_REVOKED`; no projection was produced.
5. **Cross-project counterexample:** with M03 status scoped to project `p1`, an M04 `DocumentGrant` for project `p2` produced the same valid-shaped projection because the projection contains no project identity. M05 `parseConsultation` and the actual `createConsultationReader` both accepted it; the mocked reader published `ready`. This is a demonstrated limitation of the client parser/contract, not proof of a live exploit: no server route or authorization layer was executed.
6. Source pins were checked before and after (`4/4`); scratch board cleanup was verified.

## Decision and boundary

The full **function-level DEV chain** is demonstrated. Live-route adoption remains parked. Before a live route can claim correct cross-project association, its server-side composition must bind `DocumentGrant.project` to the project component of the trusted M03 status scope (`status.scope[1]`) before constructing the M05 snapshot; authorization and source integrity must remain server-side. The client parser cannot supply that guarantee. This is a handoff to the M04/M05 owners, not a R07 source-code patch or a new permission.

No real HTTP route or server authorization, React/Vitest, DOM, Safari/iPhone, native registry, GitHub-authenticated document transport, Oracle, model, live service, real project, credential, activation, cost, or shared runtime was exercised; the reader used only a mocked fetcher. No STOP was lifted and no blocked or masked operation was replayed. Independent review is not claimed; no adoption, integration, promotion, or E2E qualification is claimed.

## Published evidence and reproduction boundary

The support branch publishes `RECEIPT.md`, `source-pins.json`, and `terminal.log`. The local witness, M04 function slice, M05 harness, and captured JSON fixtures were executed and hashed in scratch, but their archive upload did not pass a byte-for-byte Git blob check; they are therefore recorded as `local_only_artifacts` and **not** represented as published or independently replayable from this branch. No sandbox download path is claimed. The exact M03/M04/M05 source refs and blobs remain pinned above.

**Next action:** send the scoped counterexample and required server-side binding check to the M04/M05 owners in #21; do not patch their modules or adopt the route from this DEV result.
