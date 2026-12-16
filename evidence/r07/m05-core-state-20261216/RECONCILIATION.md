# R07 M05 core-state — post-publication reconciliation

- Current canonical main at recheck: `c33fe8b246fc0290557ab665ec0bf8487085e0d1`; `ETAT.md` blob `f70f1c98307bcf7cbee596220b28633455144e4d`.
- Relative to this evidence branch's base `b59c711dbf059df85b673f025b380fa666ed4f67`, current main has three commits of divergence; compare reports only `ETAT.md` and `evidence/m01/oracle-wake-stop-resume-review-20261216/RECEIPT.md` changed. Neither changes the M05 core/parser sources or this test's inputs.
- The R07 support branch remains evidence-only, 10 commits ahead / 3 behind current main; no rebase or merge.
- PR94 remains OPEN/DRAFT at HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`, not merged. The parser source remains blob `52728b0d74aa43760636970346a125f04741cfd2`.
- **Concrete UI-test blocker:** the exact M05 React test file `m05-consultation-view.test.tsx` (blob `b18e9cbed061e8b9dd2af21a575239427af1b141`) imports `./m05-consultation-projection.fixture.json`. The recursive tree at nested-disclosure branch HEAD `dbe365fcf97bb5cfdb3e628881709d1f4432d82f` contains `fixture.json` (blob `979100eaf07db4b9183ea510e83e01c0e26cbf1e`) but no file under the imported name. R07's Node tests intentionally used the exact `fixture.json` path directly; they did not run or repair the React test. The owner must resolve the fixture handoff before React/Vitest execution.
- M05's separate strict TypeScript check remains a separate receipt and was not re-run in this lot.
- No main, PR94, M05 candidate, permission, STOP, service, real project, or activation change was made by R07.
