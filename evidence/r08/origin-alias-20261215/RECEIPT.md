# R08 — G02 origin-alias exhaustive witness

**Verdict:** `PASS_SCOPE_LOCAL_ORIGIN_ALIAS_EXHAUSTIVE / NO_CHANGE_REQUIRED_IN_ASTRA / PARK_ADOPTION`.

## Reconciliation and ownership

- Main base observed: `b6efae1fdc6cbc9824930b95c6a68a7d07e8cc13` (2026-12-15 13:32:06Z).
- Support branch: `support/r08-origin-alias-20261215`, created from that exact main SHA. Evidence-only; no main, ETAT, Astra III, or consumer branch mutation.
- Astra III source snapshot: `44661d5efa3892cd41492a4eeab87c9da9242ea4`.
- Latest R08 claim still visible at the time of this lot: #7736426917 (E03/D04 fixed-binomial vs sequential holdout). It is left untouched. Its physical chat activity remains UNKNOWN; this lot is a separate G02 origin-alias challenge.
- No STOP, blocked or masked operation was replayed. No native model, Oracle, Quant service, project runtime, permission or cost was used.

## Question and frozen scope

Do repeated source identifiers or aliases that resolve to the same primary evidence family inflate the count of independent corroborations? The expected behavior is conservative: count unique basis families, then require a pairwise-disjoint subset of the required size. Distinct names alone must not establish independence.

The pre-existing `cost_team.py` test covers 2,401 overlap graphs for four distinct basis labels and two thresholds. This extension deliberately excludes all 24 bijective source-to-basis mappings and tests only the 232 non-bijective mappings (source aliases), so it does not rerun the previous graph set as its subject.

## Exact source pins

All five files were fetched again after execution from Astra III commit `44661d5efa3892cd41492a4eeab87c9da9242ea4`:

| File | Git blob |
|---|---|
| `astra3/team.py` | `e473156d8d909c3ccc307eb9da928b2ab7ab143e` |
| `phase2/astra2/evidence.py` | `137383196ff4c4dc61f27bf937859edf06decdf5` |
| `phase2/astra2/strategy.py` | `37b5a6e3e5b631ede7cb9b7160a07f8571165e9e` |
| `tests/test_team.py` | `3985968787f4a633731955d0d07a0ab57d3c2005` |
| `cost_team.py` | `97b860067220a04139d2dc9853340a5ba0418227` |

The witness executes the exact `Claim`, `reconcile`, `_known`, and `corroborate` fragments from those pinned files with the exact `require`, `natural`, and `label` helpers. It does not import the full Astra package or test a live consumer.

## Execution

Command: `python3 -I -B witness.py`

Environment: CPython 3.13.5, isolated Linux Chat container, standard library only.

- 4 source IDs mapped non-bijectively to 4 possible basis labels: 232 assignments.
- 4 basis labels each assigned one of 7 non-empty subsets of roots `{x,y,z}): 2,401 graphs per assignment.
- Minimum independent families: 2 and 3.
- Total: **1,114,064** decisions, compared to an independent combinations oracle (not the candidate's recursive search).
- 19 additional guards, including alias inflation, conflicting source/basis/value, unverified source, missing/mutable/empty roots, stale/hidden/expired claims, 14/15-family boundary and 24 claim-order permutations.
- Two executions of the compact witness returned identical counts and all guards: 12.558 s and 14.062 s; latest `PROCESS_EXIT=0`.

## Results

| Outcome | Decisions |
|---|---:|
| `SUPPORTED` | 224,784 |
| `SHARED_ORIGIN` | 668,388 |
| `INSUFFICIENT` | 220,892 |
| Divergence from oracle | **0** |

All 19 guards passed. No false support or false refusal was observed in the tested finite domain. The witness always returned `execution_authorized=False` and `promotion=False`.

## Challenge and limits

The main counterexample to guard against is four distinct source names that all share one basis. The candidate counts one family, not four; the exhaustive alias mappings confirm this behavior across all tested root graphs.

This does **not** prove that caller-supplied `roots` or `verified` attestations are truthful, that upstream documents are actually independent, or that a native consumer enforces provenance. The source-origin truth remains an external attestation responsibility (M03/M04). No real evidence corpus, model response, N4/N5 qualification, team dispatch or productivity gain was measured.

## Decision and next consumer

No candidate code defect found in this scoped challenge; no code patch justified. Keep the existing G02 contract and fail-closed behavior. Adoption remains PARK until M03/M04 provide current, independently attested source lineage and an admitted consumer. R08 does not integrate or approve the candidate on its own.



## Addendum — scope correction after canonical cross-check (2026-12-15)

The initial description of this witness as an **independent new lot** was too broad and is corrected here.

After the first publication, the existing canonical history was rechecked:
- R08 claim #7734857977 and terminal #7734987952 already tested G02/F04 single-root-loss sensitivity on `team.corroborate`, with an exhaustive four-family/three-root grid.
- R07 claim #7735441626 and terminal #7735523766 independently reviewed the same root-loss candidate over five-family intersection graphs, including a variant with claims duplicated within a family and reversed claim order.
- M04 consumer review #7735243533 and M03 scope review #7735426966 further constrain how origin identity may be attested and consumed.

Therefore this 1,114,064-decision matrix is a **supplementary stress extension of existing G02/F04 evidence**, not a distinct independent workstream and not a new functional milestone. It expands the source-to-basis alias multiplicity patterns, but the core invariant (duplicate claims in one evidence family do not create independent corroboration) was already addressed by the prior evidence. No claim is made that the earlier work was incomplete.

**Corrected classification:** `SUPPLEMENTAL_SCOPE_EXTENSION / NO_NEW_INDEPENDENT_LOT / NO_CHANGE_REQUIRED / PARK`. Keep the script and log as additional evidence only; do not count this as another R08 task, adoption, integration, or qualification. The prior receipts remain authoritative for their original scope. No further experiment on this same G02/F04 question is justified absent a materially new counterexample or consumer requirement.


## Current-state reconciliation after publication (2026-12-15 13:54Z)

- Current main advanced after this support branch was created: `bc37582186ef960a522cfbd4a88152d8d9c680c1`. Its only changed file is `ETAT.md` (+12 lines), with the merge base still `b6efae1fdc6cbc9824930b95c6a68a7d07e8cc13`.
- This branch is intentionally left unrebased and unmerged: compare `main...support/r08-origin-alias-20261215` = 4 commits ahead / 1 behind; the three-path delta remains only the evidence files in this directory. The support branch is not an integration candidate.
- The refreshed ETAT states M02 C2 remains `NON_EXECUTED`, the Hermes destination/terminal bootstrap remains UNKNOWN, and no new D01 native admission is established. Do not launch C2 or re-arm a claim from this checkpoint.
- Latest issue #21 observation: #7737294111 at 13:54:09Z. The latest R08 work claim remains E03/D04 #7736426917 (13:23:20Z); no terminal for that claim was observed in the latest comment page. The old chat's physical activity therefore remains UNKNOWN; no exclusive takeover is asserted.
- R08's G02/F04 root-loss and duplicate-family work remains completed by the earlier receipts cited above. This supplemental extension does not create another open task. The next useful action is to consume the terminal/review for the already-open E03/D04 claim, without reproducing it; until then, PARK additional R08 experiments absent a materially new independent requirement.
