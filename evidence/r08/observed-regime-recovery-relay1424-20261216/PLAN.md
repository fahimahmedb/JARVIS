# R08 — observation-only regime recovery, DEV fixture

## Question and scope
Astra III chronology (commit 44661d5efa3892cd41492a4eeab87c9da9242ea4, chronology.py blob 7b9d5a65495fc3ae10e8425469a6e5aa1463feee) demonstrates a public synthetic stable/break split. It does not show how an adviser resumes after abstaining without observing counterfactual outcomes. Hypothesis: a bounded, observation-only abstention/probe policy can reduce exposure to a persistent adverse regime and resume after recovery, but may lose utility on intermittent or favorable regimes. Consumer M06/M03: advisory learning/strategy only; no policy authority or runtime binding.

## Frozen before execution
One deterministic local fixture experiment, no model, no real data, no actual action. Utility is an abstract signed integer, not money; it already includes any synthetic action cost. One opportunity per tick; active action consumes one unit, abstention zero, probes count as active. Same maximum opportunities for every arm; report actual count and realized utility separately, not claim equal consumed compute. Feedback arrives immediately after an active action; abstention reveals no outcome. No hidden outcome to policy. Use only a 4-observation rolling sum and 3-tick cooldown: start active; if last 4 observed utilities sum <=0, clear history and abstain for 3 ticks, then probe by taking an active action; if probe <=0 repeat cooldown, otherwise return active with probe as first observation. Reference always-active and always-abstain; no oracle or hindsight strategy as decision baseline. No adjustment of 4/3 or fixtures after observing.
Fixtures, 24 opportunities each:
- steady: +2 repeated 24
- adverse: +2 repeated 8 then -3 repeated 16
- recovery: +2 repeated 8, -3 repeated 8, +2 repeated 8
- intermittent: (+3,-4,+3,-4) repeated 6
- late recovery: -3 repeated 20 then +2 repeated 4
- zero: 0 repeated 24
Assess candidate vs both references, actions and net, plus prefix invariance (for all cutpoints, decisions and feedback prefix unchanged if suffix is inverted); refusal of bool/non-integer utilities in fixture and protocol rejection of feedback during abstention. Actual criterion: on adverse candidate net strictly above always-active, on steady candidate matches always-active, on recovery candidate acts at least once after t=16 (zero-indexed) and no later than t=19; disclose any unfavorable comparison, particularly intermittent/late recovery and always-abstain. Any positive result is DEV diagnostic only, never promotion or N4/N5. No claims of statistical independence, holdout or native qualification. No existing Astra source changed or benchmark rerun.

Decision: retain only bounded candidate if criteria met, with adverse cases and limits, otherwise correct minimally or discard; independent consumer review before any adoption. No Oracle/Quant/C2/R4/R8, no network dispatch, no new permission, no STOP change. Previous chat state UNKNOWN; scratch independent and branch unique.
