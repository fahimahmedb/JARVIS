# M06 — AFTER token-cost and oracle-custody challenge

Date: 2026-12-15

**Verdict:** `PASS_SCOPE_M06_EXTERNAL_EVIDENCE_CHALLENGE` / `NO_CHANGE_REQUIRED_TO_I7G_I7H` / `CLARIFY_AFTER_CUSTODY_BOUNDARY` / `NO_JARVIS_GAIN_OR_ADMISSION`.

## Purpose

Add a source-checked measurement/custody clarification to the existing M06 procedural-transfer crosswalk. This is read-only public research. It does not create a new gate, threshold, model requirement, or permission and does not change the existing I7.g/I7.h acceptance criteria.

## Exact source identities

- JARVIS main at branch creation: `dde29812cba0ab70cc2ab4bf207172345011475c`.
- Existing M06 research note: `m06/procedural-transfer-evidence-20261215`, branch HEAD `e2ca95810ea99f786bf49435d2df11891a4f6915`, `RESEARCH_NOTE.md` blob `f298891ea2deb99817b5b6c0bdeb9b61e812f262` (source note is evidence-only and not merged).
- AFTER paper: Belikova et al., arXiv `2606.23127v1`, submitted 2026-06-22.
- AFTER public repository: `DavydenkoGr/AFTER`, main HEAD `161ac61f317560a98e1b6a9885507b39ea51dea4`.
- AFTER `README.md`: blob `a39eb008ad79a139753a23e8cf0ad54b204d616e`.
- AFTER `tasks/manifest.json`: blob `7253e96a6b2708b740cb996318d6466bef8874f4`.
- AFTER repository tree at the same main: 6,089 entries.

## Primary-paper facts rechecked

The paper describes 382 tasks, six roles and 22 skills. Its split design uses train 50%, validation 25% and test 25%; cross-role experiments additionally hold out entire roles. It distinguishes M1 partial progress from M2 complete task success. Task quality assurance includes automated checks, verifier soundness against empty/constant/random baselines, no oracle leakage in instructions, determinism and self-containment; two reviewers independently review each task, with approximately 32 human-review hours per reviewer.

These are properties of the AFTER benchmark and paper, not JARVIS results.

## Token/cost counterexample from Table G.1

Table G.1 reports means over four runs for three agentic tasks, with total tokens in thousands and cost in USD. Recalculation uses:

`saving_pct = (handcrafted - evolved) / handcrafted × 100`

| Task | Model | Handcrafted total k tokens | Evolved total k tokens | Token change | Handcrafted cost | Evolved cost | Cost change |
|---|---|---:|---:|---:|---:|---:|---:|
| GitHub Actions optimization | Claude | 625.0 | 285.8 | 54.3% lower | $0.728 | $0.538 | 26.1% lower |
| GitHub Actions optimization | Hermes | 460.8 | 308.8 | 33.0% lower | $0.088 | $0.067 | 23.9% lower |
| Kafka Lag Anomaly Detection | Claude | 521.1 | 194.7 | 62.6% lower | $0.388 | $0.150 | 61.3% lower |
| Kafka Lag Anomaly Detection | Hermes | 302.5 | 254.4 | 15.9% lower | $0.048 | $0.038 | 20.8% lower |
| PPTX formatting | Claude | 664.9 | 504.8 | 24.1% lower | $0.617 | $0.422 | 31.6% lower |
| PPTX formatting | Hermes | 335.5 | 476.5 | **42.0% higher** | $0.057 | $0.083 | **45.6% higher** |

This is a material counterexample to any blanket claim that an evolved skill reduces inference cost: the Hermes PPTX case increases both total tokens and cost. The table covers three tasks and two model setups, with four-run means; it is not a JARVIS forecast, and it does not include JARVIS human supervision/rework costs.

## Custody challenge: intended runtime boundary is not repository secrecy

The public AFTER README states that the agent-visible surface is only `instruction.md`, `environment/` and `output/`, while `task.toml`, generators, reference solutions, tests and provenance are oracle-side. The current public repository's `tasks/manifest.json` contains 129 entries, all marked `split=test`. The public Git tree contains 129 `tests/test_outputs.py`, 129 `solution.py` and 129 `data_generator.py` files.

Therefore:
- The README describes a runner-enforced agent-visible boundary.
- The public repository itself exposes the oracle-side files to anyone who can inspect the repository.
- The public test split is not a secret holdout against a candidate author with repository access.
- The benchmark can still prevent an evaluated agent from seeing oracle files if the runner supplies only the documented visible subset.

For JARVIS, AFTER is a useful methodological reference for separating agent-visible inputs from verifier-side material, but it does not prove custody for JARVIS. M02/QA must still freeze a distinct, owner-controlled holdout, provenance, independent reference and access boundary before F29/N4/N5 evaluation.

## Executed checks and test history

Four static assertions were executed against the fetched README, manifest and repository tree:
1. the README's agent-visible surface is limited to instruction/data/output;
2. the README explicitly classifies verifier/reference/generator/provenance files as oracle-side;
3. the public tree contains test, solution and generator files;
4. the manifest carries task identity, role, skills, split and inclusion fields.

Result after correction: **4/4 PASS**. The first attempt at assertion 2 used a whitespace pattern that did not permit a line break between “and” and “provenance”; it returned a false negative. The README bytes were inspected, the assertion was corrected to allow whitespace/newlines, and the check passed. No source content was altered.

Six token/cost deltas were calculated from the published Table G.1 values. This was arithmetic on published values, not a model or benchmark run.

## M06 decision

`NO_CHANGE_REQUIRED_TO_I7G_I7H`. Preserve the existing acceptance criteria. For a future admitted F29 test, report per-task/per-family total tokens and cost rather than relying on a pooled mean, retain adverse cost outcomes, and include the existing I7.h human supervision, validation, coordination and correction time. The Hermes PPTX increase is a useful external counterexample, not a threshold or expected JARVIS result.

No JARVIS task, model, runtime, corpus, holdout, Oracle, Quant, project, service or permission was accessed or executed. No F29 gain, transfer, N4 or N5 is claimed.
