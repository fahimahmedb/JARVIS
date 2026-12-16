# M06 — I7.h K0 causal-identifiability consumer check (2026-12-16)

Verdict: `PASS_SCOPE_M06_K0_SYNTHETIC_CAUSAL_IDENTIFIABILITY_ARITHMETIC` / `NO_CHANGE_REQUIRED_TO_DESCRIPTIVE_RESTORATION_DESIGN` / `UNKNOWN_CAUSAL_ATTRIBUTION_WITHOUT_PERIOD_CONTROL` / `PARK_CAUSAL_CLAIM_UNTIL_QA_PREREGISTERS_CONTROL`.

## Scope and anti-overlap

M06 consumer review of M02 issue comment [#7754958165](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7754958165). Exact PR90 subject: OPEN/DRAFT, head `8ddf0d3ba70d98307261e0a2cbfb1931f16b682a`, base `3ca202f508731063f6580431a487838f0d1e69df`; `docs/oracle/m02/04_STRATEGIE_TESTS.md` blob `7ca7626ef619e6db653e750a77d04090551f1bd3`. JARVIS main at this review: `b907b0d5ad48b0e6cb259459b629dbc8cd7baf6d`; ETAT blob `caae329250d662916eb2529219a193ce82b3f90d`.

The M02 comment reports a synthetic CPython run but links no separate runner, source script, or terminal artifact. This M06 lot therefore does not attest that reported execution; it independently checks only the arithmetic from the values printed in the comment. No holdout, F7 example, real K0 case, hidden oracle, model, or project data was accessed.

Prior M06 chat activity remains `UNKNOWN`; no global quiescence is asserted. This is a new evidence-only consumer lot, with no change to PR90 or any product source.

## Exact design contract read

PR90 §3 requires a previously demonstrated K0, independent cases/oracle/reference, frozen model/runtime/budget, exact loaded skill and memory identities, one factor changed at a time, parallel forms, exact restoration and reloading checks, and QA preregistration of sample size, order/counterbalancing, oracle, reference, margin/precision and learning effects.

That design can support a **descriptive** before/change/restore retention result if its stated observations are independently established. It does not, by itself, identify a causal effect of the skill/memory change separately from period or form effects. The current text does not claim that it does.

## Synthetic counterexample and arithmetic

Difference-in-differences is shown only as an identifiability diagnostic: `DID = (T_after - T_before) - (C_after - C_before)`.

- Treated path in both worlds: `8/10 → 6/10 → 8/10`.
- World A unchanged control: `8/10 → 6/10 → 8/10`; change DID = `0 pp`.
- World B unchanged control: `8/10 → 8/10 → 8/10`; change DID = `-20 pp`.
- Restoration-adjusted gap is `0 pp` in both worlds.

The observed treated path and restored gap are identical, while the causal contrast differs by 20 percentage points depending on the unobserved period trend. Therefore causal attribution is not identified without a preregistered unchanged period control or an equivalent design and its assumptions (including comparability/parallel-trend justification). These are constructed binary counts, not empirical observations, a power calculation, or a proposed threshold.

## Executed independent arithmetic check

- `witness.py`: 1,247 bytes; Git blob `ce04ec0e8f51c931e97c2937bbb40862bd4b341e`; SHA-256 `19215c0e9d9f4bcc143b8e04a4128ddab566c596d785180689c0d8c9fcff955e`.
- `terminal.log`: Git blob `f58901f2c0ee9c14752d3b2fe16eba00f56c0004`; SHA-256 `3c4726adcbb9c96f897f805b9772b3cbd32e0d39134a8970d118f152f66d8144`.
- CPython 3.13.5, Linux x86_64; executed as `/opt/pyvenv/bin/python -I -B -S witness.py`; process exit `0`, stderr `0` bytes; exact `Fraction` assertions passed.

## Decision and remaining limits

`NO_CHANGE_REQUIRED_TO_DESCRIPTIVE_RESTORATION_DESIGN`: do not modify PR90 or add a generic gate. If a causal skill/memory effect is claimed later, QA must preregister an unchanged matched period control or an equivalent causal design and justify its assumptions before observation; otherwise causal attribution remains `UNKNOWN`.

F7 distinctness versus M02-TI03/INT07, custody, K0 baseline/reference and loaded-version evidence, QA freeze, and N4/N5 power/effect sizes remain open. `N4/N5 BLOCK` is unchanged. C2 STOP/NON_EXECUTED, F24 real restore PARK, F29 gain UNKNOWN, and R8 NON_EXECUTED are unaffected.

No PR90 edit/rebase/merge; no new threshold, corpus, oracle, model/runtime, skill/memory change, real project, service, credential, permission, cost, STOP change, or activation.