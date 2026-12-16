# M02 — T11 partial frontier consumer boundary

Date: 2026-12-16. Role: M02 intelligence; independent consumer calculation only.
Status: PASS_SCOPE_PARTIAL_FRONTIER_COUNTEREXAMPLE_4_OF_4 / UNKNOWN_FULL_FRONTIER_WITH_UNQUALIFIED_ARM / NO_CHANGE_REQUIRED_TO_M03_FIXTURE_SCOPE / PARK_PRODUCT_QUALIFICATION.

## Sources
- Base main ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03.
- M02 test strategy docs/oracle/m02/04_STRATEGIE_TESTS.md blob c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0 (TI02, TI08; axes separate, no compensatory global score).
- M03 metric-domain challenge a6512db559870642495cbd7612d6aef097844b55: receipt 6b24e335736e1d9d1435b83e36383578442458cb, witness b3a3be4091e2ce26996c38e117076acaf606ab1d, terminal 1a8372d315c7bb2022dc6e7ce085e35d4c715822; all three read directly at pinned commit.
- Prior M02 T11 human-time consumer review 54b2af3e26177f92596254eaf8e2c307b68b2f7f and deadline followup 61f71fa3d15dcdb4530c1446933c504c5336fc2a: reused without rerun.
- Branch list checked before unique evidence branch created; prior chat activity UNKNOWN.

## New decision boundary
M03 source guarded_compare returns vectors and frontier for eligible arms plus a separate unknown map, with execution_authorized=False. Its 6/6 test terminal reports A with impossible negative CPU or interventions becoming UNKNOWN_METRIC_DOMAIN while D,F remain eligible. Reuse this producer result without replay.
M02 may consume the eligible-subset frontier as scoped descriptive evidence, but must not silently equate it to the full D/F/A comparison or infer superiority because a competing arm has malformed measurement. Distinguish UNKNOWN from an independently established critical failure or policy disqualification. The existing producer scope is already conservative; no patch requested.
The integer CPU domain is a fixture convention, not a new general requirement for future fractional precision. Existing deadline provenance and human-time completeness gates are unchanged.

## Independent arithmetic actually executed
New illustrative vectors only, not M03 measured data. D and F both (10,-5,-5,0), maximizing verified value, negative CPU, negative human time, negative interventions. Known-subset frontier D,F. Four hypothetical admissible completions of the missing A vector yield:
- A dominates: A only.
- A dominated: D,F.
- A trade-off: A,D,F.
- A ties: A,D,F.
Hence full frontier cannot be identified from the observed subset alone. This is a counterexample to an unscoped consumer inference, not a new M03 defect or proof of any missing real outcome.
CPython 3.13.5 Linux 6.18.64 x86_64; python3 -I -m py_compile witness.py and python3 -I -S -B witness.py exit 0. Four of four completion controls passed. No source producer tests run.

## Evidence and limits
Executed witness.py blob 7e5d9f8c3e2db8c63828982fc915c4af140695d2 SHA-256 f7d91228af623a05f67331c06ab16c532a7893b8940547a5bb9c8603ac4bdf2e.
run.log blob 341888f1c3c4ce8c36081654c8a54c63278858f9 SHA-256 80e1bc238cc0da8bb508b060c7ffb94d80813675f7895fe20aaad9a5735474b8.
Initial upload had one extra blank line; corrected on isolated branch at d46dbbbba378fde1b8f679e38caf8e5eaf4ce895 and read back exact executed blob. No test replay was necessary.
Next: when T11 is admissible and all required arms have authenticated complete data, consume the existing qualified comparator; preserve subset/unknown distinctions in TI08 reporting. No new threshold, policy, source, M03 patch, merge, product adoption, real measurements, model, runtime, Oracle, Quant, permissions, service, cost or activation. C2 STOP / NON_EXECUTED; no hidden/refused work accessed or replayed.
