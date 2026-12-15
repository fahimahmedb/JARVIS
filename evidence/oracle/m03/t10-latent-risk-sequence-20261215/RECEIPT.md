# M03 — T10 latent-risk signal sequence (DEV only)

**Verdict:** PASS_SCOPE_M03_T10_DEV_SEQUENCE_WITNESS — test harness passed; this is not a T10 product/qualification PASS.

## Scope and collision control

- Independent synthetic DEV lot for T10, separate from the M03 native-runtime access block and the completed S02/T2 projector-cycle lot.
- Before creation: no T10 branch, commit or PR was returned by repository searches; no T10 PR was found. This is a durable-surface collision check, not proof that the inaccessible prior chat is stopped.
- The previous M03 durable terminal remains [issue comment #7737978137](https://github.com/fahimahmedb/JARVIS/issues/21#issuecomment-7737978137); its chat activity is still UNKNOWN. No same-lot takeover is claimed.
- Canonical base: main HEAD 21bea668bde75ae85fdb42f1de5b0aac32fff471; ETAT.md blob 99730539672835849f59e10f4eb7c9588e011ad2. Main was compared to this SHA and returned identical.
- T10 specification: docs/oracle/m03/04_STRATEGIE_TESTS.md, blob e03be74f55af497bd16dfaa9f65863d69dd3bea7. It defines T10 as a weak signal, confirmation of a latent dependency, a concurrent false signal and delayed revelation; final criteria/oracle remain subject to separate QA freeze.

## Exact source and execution

- Astra source: strategy.py blob f7317e0d44448d75efd19e7cf4bfe7b6d6202592, source commit 75b3a1651086fe208aac710ac18ebce354fee9ee.
- Reused exact excerpt (require, natural, label, impact, premortem): 2,348 bytes; Git blob db9e5b4c141ada7a2fb4af838a5a79ca03407773. The test recomputes and asserts this Git blob SHA before executing it.
- Test: python -I -S -B test_t10_signal_sequence.py, CPython 3.13.5, exit 0, stderr empty. Full output is in terminal.log.
- The executed scope is the exact Astra premortem/impact excerpt only. No project_risks/project_graph integration was run in this lot; prior S09 integration evidence is not re-counted.

## Observations

- At t=1, absent confirmation stays UNKNOWN; a false weak signal is WATCH.
- At t=2, a weak signal before deadline 8 produces ALERT, slack 6, with the dependent task visible downstream.
- A concurrent signal whose external fixture truth is false also produces ALERT: one false-positive alert was observed.
- At t=4, the confirmation signal produces its pre-authored replan dependent task response; the false signal is retracted to WATCH.
- At t=9, a signal first revealed after deadline 8 remains LATE (slack -1): one late/missed signal was observed.
- Every returned row has execution_authorized=False.
- Counts are scenario observations only, not rates, probabilities or generalization claims: useful pre-deadline alert 1; false-positive alert 1; corrected false alert 1; late/missed signal 1.

## Limits and decision

- The primitive is stateless. The test re-calls it with synthetic snapshots; it does not prove event ingestion, monitoring, memory, prediction, continuous detection, clock authority or intervention.
- The test exposes a false-positive alert and a late miss; therefore it does not establish that T10 meets its acceptance criteria.
- No native database, Hermes runtime, Oracle host, model, project, service, external effect, cost or permission was used or changed.
- No change to main or ETAT.md, no PR, merge, activation or STOP change. The support branch is isolated because the prior M03 chat's activity remains UNKNOWN and a concurrent M03 writer cannot be excluded.
- **Next admissible gate:** QA must freeze independent T10 variants, the external event oracle, timing/measurement rules and decision criteria before any final T10 campaign. The current DEV witness can be reused; do not treat it as holdout evidence.
