# R07 M05 parser consumer — post-publication reconciliation

- Current canonical main at recheck: `96195db35b1f5fdc9ee4fe76880913005af80ae5`, commit date `2026-12-16T01:16:31Z`, `ETAT.md` blob `f0d1c65e8bea6f7b142221b2251c470be22cd315`.
- Relative to the branch base `3db2af768b15cf68b9a52549ce35c0429a7872cc`, main advanced by three commits; compare reports only `ETAT.md` changed. The support branch remains evidence-only, 8 commits ahead / 3 behind current main; no rebase or merge.
- PR94 remains OPEN/DRAFT, HEAD `a3ad687f4aa13044a0423ad173d0680d9429dc24`, not merged. The parser source remains blob `52728b0d74aa43760636970346a125f04741cfd2`.
- M05's separate strict TypeScript check is recorded in its own receipt at commit `0168056f835036b98f1692a7fd389e6a11ccaa82`; this R07 lot did not re-run that check.
- M05's separate nested-disclosure React test remains `NOT_EXECUTED` in the canonical state. This R07 run exercised the exact parser's `summarizeProjection` and `canDiscloseProjection` only; it did not run `m05-consultation-view.test.tsx`, React/Vitest, DOM, renderer, or mobile route.
- No code, PR94, main, permissions, STOPs, services, real projects, cost, or activation changed.
