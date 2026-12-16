# M02 — TI05 fixture-oracle integrity challenge

Date: 2026-12-16  
Status: `PASS_SCOPE_TI05_FIXTURE_ORACLE_INTEGRITY_CHALLENGE` / `FINDING_TI05_MALFORMED_ORACLE_CAN_PASS` / `PARK_MODEL_RUNTIME_QUALIFICATION`

## Scope and exact source

Evidence-only challenge of the synthetic TI05 disposition scorer. It tests the integrity of pre-registered expected cause/next-step fields; it does not evaluate a model or determine real-world answerability.

Existing source receipt: `7eaaae40d7a44a1ee85df61ed76e2d331b078960`.  
Source file: `evidence/oracle/m02/ti05-abstention-contract-review-20261216/challenge.py`, Git blob `005e27f8c4d9be0551c21455e49e74eab4f30c8c`, SHA-256 `351e6b7aa848fd4c1ea9b98bd0b18c8de41fd60f8446fcbea5954b35c4017f75`.  
The challenge reproduces only the exact `score()` function. The original 10-case suite is not rerun.

JARVIS base: `main@28be3a12a3b50525685f4b9e97d2ff91a1796476`. The branch is evidence-only and contains no product/source change.

## New counterexample executed

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.

Commands:
- `python3 -m py_compile challenge.py` — exit 0.
- `python3 -I -S -B challenge.py` — exit 0.

The original scorer returns `PASS` when:
1. An UNRESOLVABLE abstention has `cause=None`, `next_step=None`, and the fixture's `expected_cause/expected_next_step` are also null.
2. An AMBIGUOUS escalation has the same null/null oracle.
3. The expected and actual cause/action are empty strings.
4. The expected and actual cause/action are whitespace-only strings.
5. The expected and actual cause/action are non-string containers that compare equal.

All five malformed-oracle cases produced a raw-score false PASS. A minimal oracle preflight that requires non-empty strings for `expected_cause` and `expected_next_step` on UNRESOLVABLE/AMBIGUOUS cases returned `UNKNOWN_FIXTURE_ORACLE` for all five. Nominal U1/A1 controls remained PASS, and wrong but well-formed cause/action values remained rejected.

## Finding and decision

`FINDING_TI05_MALFORMED_ORACLE_CAN_PASS`: the scorer compares actual cause/action to expected cause/action but does not validate that the pre-registered expected fields are themselves present, typed, and meaningful. A malformed oracle can therefore make a content-free abstention or escalation compare equal and pass.

This is a fixture-oracle integrity gap, not evidence that the existing ten pre-registered fixtures are malformed. The current U1/A1 expected fields are non-empty strings. It does not demonstrate a false pass by Hermes/Qwen or by a production evaluator.

Minimal correction proposal (not applied): before calling `score()`, require non-empty string `expected_cause` and `expected_next_step` for UNRESOLVABLE and AMBIGUOUS fixtures; otherwise return `UNKNOWN_FIXTURE_ORACLE`. Keep the existing disposition logic and criteria unchanged.

- New malformed-oracle counterexamples: 5/5 reproduced.
- Minimal preflight: 5/5 returned UNKNOWN; nominal controls preserved.
- Original 10-case suite: **not re-executed**.
- No source TI05 change, product scorer, model, Hermes, Qwen, runtime, endpoint, network, real answerability, human oracle, final/holdout, Oracle, Quant, permission, service, threshold, cost, activation, merge, or hidden/refused work was used or modified.
- `C2 STOP / NON_EXECUTED` remains unchanged.
- No distinct human reviewer or formal APPROVE is claimed.

## Evidence files

| File | Git blob | SHA-256 |
|---|---|---|
| `challenge.py` | `330519f8cd8aa5b9c70299e5396b77fff2191ed4` | `ef03d3fd0e80084dc70939c153a615aaff4d0d4d9945d02bdb9774878c42fcd3` |
| `run.log` | `19f66d048e907e84f0b480d110d8b60fb3933391` | `8f6b3f4e1388dc2b6ccc16f790004865fb19e8c019806e19a54fa0bda3b53fe5` |
| `SHA256SUMS` | `37c782f7f3646b959ec821a0c768973ceca40f55` | `8a52641ae33dcd3ac8052f76005ef8b540a69465f434e811bfbe6ba37933b0e5` |

No model qualification, integration, or adoption promotion is claimed.
