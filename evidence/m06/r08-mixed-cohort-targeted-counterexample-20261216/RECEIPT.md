# M06 — R08 targeted family-uniqueness and critical-VETO challenge

Date: 2026-12-16. DEV-only, source-slice challenge.

Verdict: PASS_SCOPE_M06_R08_TARGETED_COUNTEREXAMPLES / FINDING_TRANSFER_DOES_NOT_ENFORCE_HOLDOUT_FAMILY_UNIQUENESS_CONFIRMED_RUNTIME / PASS_SCOPE_CRITICAL_VETO_SUPPRESSES_P / BLOCK_FAMILY_LEVEL_INDEPENDENCE_CLAIM / PARK_ADOPTION_PENDING_R08_M02_CONTRACT_AND_DISTINCT_REVIEW.

## Scope and anti-overlap

This is a new M06 consumer challenge. It does not rerun the three existing R08 mixed-cohort cases, the prior M06 consumer review, or the post-preregistration timed run. It uses only invented synthetic rows and exact source fragments. No real or hidden holdout, model, external evaluator, package import, runtime, network, project, Oracle, Quant, credential, permission, service, STOP, cost, activation, or source mutation.

## Canon and exact inputs

- JARVIS main base: f9a792a5ac00c070567f9a5b0931697c4ddd90b5.
- R08 source branch: support/r08-mixed-cohort-veto-20261216 at 298a9658ccbe6b3f888354027f40c641e24c4ded; producer receipt blob f936162493ffacc20fb0d4e39493b4c7941d308e.
- Exact fragments re-fetched from that branch and checked before execution:
  - learning.pyfrag: blob b309c414a7574c3353586c3f979a07d4dd4b4063, 2,415 bytes.
  - evidence.pyfrag: blob 2017400e576fdba875828985c008c2f082e07ab8, 3,544 bytes.
  - strategy.pyfrag: blob b87b73c18389157c0b8dd3d2f1ace903921c953e, 1,633 bytes.
- All three Git blob SHA-1 checks matched before source execution. Standard-library dependencies only; no full package import.

## Executed

CPython 3.13.5, isolated container scratch. Command: python3 -I -B -S /tmp/m06_r08_targeted.py. Exit code 0.
- Local witness SHA-256: 3b31c9723b8b00e4244fd044d8ae5883b9896beda69711eb4d2f62bbb977eaef. The witness was scratch-local; it was not committed. Its test logic and exact source pins are described here; terminal output is committed separately.
- Terminal log SHA-256: 9c72f47ec670e3a3e8bfd3f815fabf1bbc4f99936a57ea5499235015518e1a70.
- Committed terminal.log blob: d65ae197c97b40a40e0f2f759e6514475326e4db.

## Results

1. Duplicate-family counterexample: two holdout rows with distinct origins but the same invented family were accepted by transfer(). Result: n=2, applied=1, wins=1, losses=0, critical=0, promotion=false. This confirms that the function rejects a family reused from discovery but does not track family labels already encountered within the holdout.
2. Positive control: reusing the discovery family was rejected with ValueError('leakage or drift').
3. Critical-VETO branch: a 60-row synthetic holdout with one critical applied row returned critical=1, conditional_p=None, status=VETO, promotion=false. This confirms p-value suppression on the critical path.

## Interpretation and limits

The source does not enforce uniqueness of family labels within the holdout. This is a code-boundary finding, not proof that the synthetic rows are statistically dependent or that origin-level independence is invalid. The actual unit of independence must be explicitly defined and justified by R08/M02; independent=True remains caller-supplied input, not custody evidence.
The critical-VETO execution closes only this source-slice branch-coverage gap. It does not prove downstream presentation order (VETO before p), independent custody, a full package path, efficacy, safety, expertise, transfer, N4/N5, R8, or production suitability.

No source fix, threshold change, corpus change, skill adoption, integration, merge, or promotion is justified by this consumer challenge alone. C2 remains STOP/NON_EXECUTED; N4/N5 remain BLOCK.

## Next action

R08/M02 owns the next decision: define the statistical independence unit and either enforce family uniqueness within holdout or justify the independent-origin unit under the frozen protocol. Preserve status-first VETO handling and keep adoption PARK until the distinct owner/reviewer evidence exists. M06 should consume a changed owner artifact, not rerun the three existing producer cases.
