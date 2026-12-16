# R08 — Cluster estimand weighting counterexample

## Disposition

`PASS_SCOPE_SOURCE_VALIDATION` / `PASS_SCOPE_SYNTHETIC_ESTIMAND_WEIGHTING` / `UNKNOWN_JARVIS_DEPENDENCE_PROVENANCE` / `PARK_CONTRACT_ADOPTION_AND_SOURCE_INTEGRATION`.

This is a new, independent evidence-only supplement. It does not modify or replace the existing R08 branch `support/r08-independence-unit-contract-20261216` at `e5d69639a030129280beca837977889dd651397c`.

## Canonical state and ownership

- Base `main`: `a800bffc5e97dfaa4eae68e7faebca89c9eef900`.
- `ETAT.md` blob at that base: `535f01d3fe5594503d81b1cd30551e02d06399dc`.
- The current M06 mixed-cohort review still blocks a family-level independence claim and assigns R08/M02 the next decision on the statistical unit and family uniqueness (ETAT delta at lines 804–812).
- The prior R08 independence-unit proposal remains untouched. Its chat activity is not observable here; its Git branch and evidence are preserved.
- R08 does not consolidate `ETAT.md`. No product source, main branch, existing R08 branch, M02/M03 source, or M06 review was changed.

## Source validation

1. **Cochrane Handbook, version 6.5.1, Chapter 23**, last updated November 2026: the cluster is the unit of allocation; observations within a cluster can be correlated; ignoring that structure can produce artificially narrow confidence intervals and artificially small P values. The chapter distinguishes cluster-level summaries from individual-level analyses that account for clustering, and notes that cluster-level summaries may lose precision when cluster sizes vary. This supports the need to identify the real dependence unit and use an analysis compatible with it.  
   https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-23

2. **CONSORT extension for cluster-randomized crossover trials**, BMJ 2025: it asks authors to define the cluster as the unit of randomisation, report cluster composition, and describe estimands. Its scope is cluster-randomized crossover trials; it is corroborating reporting guidance, not a universal JARVIS contract.  
   https://www.bmj.com/content/388/bmj-2024-080472

3. **CRT-Estimands Framework**, BMJ 2026;393:e089050, published 21 May 2026: this is the more general and more recent source. It applies to cluster-randomized trials and specifies five estimand attributes, including the population of individuals and clusters, outcomes, individual- and cluster-level intercurrent events, and the population-level summary measure. The latter must describe how individuals and clusters are weighted (individual/participant average versus cluster average) and whether the summary is marginal or cluster-specific where relevant. Its worked example shows informative cluster size can make the individual-average and cluster-average effects materially different.  
   https://www.bmj.com/content/393/bmj-2025-089050

**Scope limit:** these are clinical-trial methodology sources. Their principles are used here as a design analogy; they do not prove that JARVIS origins are independent, that a family is a dependence cluster, or that a particular JARVIS estimand has been authorized.

## Executed synthetic experiment

- Command: `/opt/pyvenv/bin/python -I -B -S estimand_weighting_counterexample.py`.
- Runtime: CPython 3.13.5, isolated standard-library execution in a temporary scratch directory, exit code 0.
- Result: 4/4 tests passed.
- Fixture: two candidate origins in one transfer family; cluster sizes 1 and 9; errors 0 and 9.
- Individual/task-weighted average: `9/10`.
- Equal-cluster-weighted average: `1/2`.
- Absolute difference: `2/5`.
- Equal-size positive control: both summaries are `1/2`.
- The example is deliberately small and extreme to expose the weighting difference. It is descriptive, not an inferential test.

The test checks arithmetic, the equal-size control, distinct origin labels versus a shared transfer-family label, and duplicate-origin rejection. It does **not** attest independence: `INDEPENDENCE_ATTESTED=False`. No p-value, confidence interval, ICC, effect of a model, or claim about real JARVIS data is computed.

## Contract delta for M02/M03 review

The current `origin` / `family` distinction is not sufficient by itself. A future consumer contract should explicitly state a third axis: **the estimand and its weighting**.

- `origin`: candidate sampling/dependence unit only when its provenance and independence are attested by an authorized source; a unique string is not proof.
- `family`: candidate transfer/generalization group; it is not automatically the statistical cluster.
- `estimand`: target population, endpoint, summary measure, and weighting must be declared before selecting the denominator or computing an inferential result. At minimum distinguish individual/task average from cluster average; declare marginal versus cluster-specific summary when the measure makes that distinction relevant.
- If `origin` is verified to be the statistical cluster, cluster-average weighting may correspond to equal-origin weighting. That equivalence must not be assumed from the field name.
- For an individual/task-average target with repeated observations inside a dependence cluster, use a cluster-aware analysis; do not treat all tasks as independent Bernoulli trials.
- For a cluster/origin-average target, define the per-cluster summary in advance and use the number of verified independent clusters as the inferential unit.
- If the objective is transfer to unseen families, family disjointness remains a separate requirement.
- State the estimator assumptions and how sensitivity to dependence or informative cluster size will be checked. Without the required provenance or estimand, the inferential result remains `UNKNOWN` and `conditional_p=None`.

This is a proposal for M02/M03 to decide, not a new schema, permission, or integration instruction.

## Boundaries

- Synthetic DEV fixture only; no private, masked, holdout, production, Oracle, Quant, or model data.
- No network call to an inference provider, model invocation, install, deployment, runtime activation, cost, or service change.
- No source integration, PR, merge, rebase, `ETAT.md` edit, or modification of another role's branch.
- C2 remains `STOP / NON_EXECUTED`; N4/N5 remain `BLOCK`.
- Adoption and source integration are `PARK` pending M02/M03 ownership and M06's distinct review.
- No independent review is claimed by R08.

## Integrity

- Script Git blob: `697d633cc9fb47c318ca32052e43040fe4191acc`.
- Script SHA-256: `662ade723a5aba2df9226c5e80fc7c9080d986f6590eded7b946693a2879b93a`.
- Terminal Git blob: `285594ae475bbf96e048b1ff607b1a5bb888c6a8`.
- Terminal SHA-256: `5654ae56f3fad68b89c8669f11654a83cd6615807ae3861fbb60bd37e28d0044`.
- The `SHA256SUMS` file covers the committed script, terminal, and receipt.
