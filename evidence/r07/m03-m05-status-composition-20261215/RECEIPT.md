# R07 — M03 → M05 status-consumer composition (DEV only)

**Verdict:** `PASS_SCOPE_R07_M03_M05_STATUS_CONSUMER_DEV_ONLY` / `PARK_LIVE_ROUTE_ADOPTION` / `NO_CHANGE_REQUIRED_PRODUCERS`.

## Base and exact inputs

- Initial support branch base: `ecb3bd1cc48744cbd4b854c50d21cdda0e9eeae8`.
- Before final publication, `main` advanced to `033975c747358891c6539b782fa07e333198ae93). The three intervening commits changed `ETAT.md` only. The support branch was merged with that latest main using merge commit `52fd02018e446a4e310fcd9215bd8b7305429c5a` (first parent current main, second parent prior evidence branch `fc93c441fbbb20fb9d57a7618340368da6c33e62)); no force update.
- M03 source branch: `m03/dev-pinned-read-status-20261213` HEAD `0ccd68d542c8ef69053c9a9c385cd837c8dfde2f`; `m03_read_status_dev.py` Git blob `daf30ea7c869e448ed07d2ea412f4c8c019427e4`.
- M05 source branch: `dev/m05-native-terminal-boundary-20261213` HEAD `cd93b92726967176acaf8b21e164db1eb5bcfa2e`; core blob `cc7e45cc1426536651b113f5cff556bc5e5b1139`; summary blob `409373b6d4938ac0d14f2ffa12786fe729c10807`.
- Reused M04 projection fixture, not a new M04 execution: blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`; its advertised decoded-document SHA256 is `f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61`.

## Question and scope

Does the real DEV output of M03 `read_status` fit the existing M05 `parseConsultation` and `summarizeProjection` consumer functions when paired with the existing M04 projection fixture? This is distinct from the concurrent R07 M04 GitHub transport → M06 transfer lot; that branch was not touched.

## Executed evidence

Local Chat scratch; command `python3 witness.py`. Python 3.13.5, SQLite 3.46.1, Node v22.16.0, TypeScript 5.8.3. The actual M03 function ran in a child process as UID 65534 against a root-owned, read-only SQLite fixture. The M05 core and summary were compiled with:

```sh
tsc --strict --target es2022 --lib es2022,dom --module commonjs --moduleResolution node --outDir out m05-consultation-core.ts m05-consultation-summary.ts
```

Observed terminal result: exit 0; exact source Git-blob pins 4/4 before and after.

- M03 nominal read: PASS; two in-scope raw tasks returned, while execution and verified completion remain `UNKNOWN`.
- M03 STOP sentinel: PASS; `fleet_sentinel=PRESENT_OBSERVED`, while `stop_barrier`, `quiescence`, execution and verified completion remain `UNKNOWN`.
- Foreign requested scope: M03 returns `UNAVAILABLE`; M05 produces no ready view.
- SQLite source identity: inode and SHA256 unchanged; no WAL/SHM/journal sidecars.
- M05 strict TypeScript compilation: PASS.
- M05 consumer: `parseConsultation=ready`, projection `reported`; model receipt, owner reading and business verdict remain `UNKNOWN`.
- M05 rejects mismatched scope, unavailable M03 status and a false observed STOP barrier.
- M05 summary remains available for an unknown document extension, but raw-detail disclosure is refused.
- Challenge: a forged 64-hex `document_sha256` is accepted by `parseConsultation`. This is a shape-only client parser, not source authentication; the result is recorded as a limitation, not treated as a security defect or proof.

**Post-publication reproduction:** fetched `witness.py` from this branch, confirmed its Git blob `03aa4382b655b2a21a012f8a36b78f630d6c3c75`, then executed that exact file in scratch as `python3 witness.py` (PID 1090, exit 0). `terminal.log` records this run. `source-pins.json` records the exact source branches, HEADs and blobs.

## Limits / decision

This is a **function-level DEV composition**, not end-to-end. The document is a previously produced M04 fixture; the M04 producer was not executed. No M05 HTTP route, server authorization, React/Vitest, DOM, browser, Safari/iPhone, native registry, Oracle, model, live service, real project or shared runtime was exercised. The client parser does not grant authority and does not authenticate the document digest. No production code, M03/M04/M05 source branch, `main` or `ETAT.md` was changed. No new permission, cost, activation or deployment.

**Consumer handoff:** M05 can use this as a producer-to-view-model compatibility witness. The live route still needs to combine an actually authorized M03 status read with the M04 document projection; authorization and source integrity must remain server-side. Adoption is PARKED pending the owners' integration/review and the applicable admission. Independent review of this R07 evidence has not been claimed.
