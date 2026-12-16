# M02 — TI07 integrated fail-closed guard candidate v3

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: **PASS_SCOPE_M02_TI07_INTEGRATED_GUARD_CANDIDATE_V3** / **PARK_REAL_REFERENCE_PROVENANCE_AND_ADOPTION** / **UNKNOWN_QUALIFICATION**

## Scope and provenance

- Base branch snapshot: `main` at `45d4028abe1119cb02ad0800a9e8a98b8293af18`.
- Exact source fixture: `evidence/oracle/m02/ti07-domain-scope-claim-evidence-gate-20261216/challenge.py`, source commit `0d8b9899a16308bdb3fe651042f6f2618592cb1f`, Git blob `079714c2f8ec08310618782478ffa3f857bc25f4`.
- Prior fail-closed helper candidate v2: commit `1ac466ed98819fa6485bfa2ac348f2571d4ffef5`, blob `479a92f544d2ce5149132dbba5d636347e3179bd`.
- Prior residual/full-source reviews: `79ecdffc59f7adb3119d2dbdd1fa4b285300c81b` and `7efce2e8f90eaadc1dd0a23cd2d992a4200e4b87`.

The new `candidate_v3.py` is an evidence-only candidate. It copies the source `check()` logic into `source_check()`, adds a typed fail-closed `precheck()`, and exposes `check_v3()` which calls the precheck before the source check. This integrates the guards in the candidate entrypoint only; it does **not** modify the original source branch, PR, product, or production runtime.

## Tests actually executed

Environment: CPython 3.13.5, Linux 6.18.64.

Commands:
- `python3 -I -m py_compile /tmp/ti07_integrated_guard_v3.py` — PASS (exit 0).
- `python3 -I /tmp/ti07_integrated_guard_v3.py` — PASS (exit 0).

Observed:
- 21/21 source-defined scenarios retained.
- 8/8 prior adversarial mutations retained.
- 5/5 original source TypeError cases reproduced, then rejected/UNKNOWN by v3.
- 15/15 source false-PASS cases reproduced, then rejected/UNKNOWN by v3.
- 1/1 case already rejected by source (`untyped_adjudicator_id`) remains rejected.
- 21/21 new counterexamples return the expected BLOCK/UNKNOWN.
- Valid third adjudicator positive control passes.
- Harness correction: an initial assertion incorrectly classified `untyped_adjudicator_id` as a source false-PASS; rechecking the exact source showed it already returned `UNKNOWN_ADJUDICATION`. The test classification was corrected and the complete suite rerun successfully.

## Integrity

- `candidate_v3.py`: SHA-256 `7e608f9e32c629ae9b3d5c5bcda4dd6ac7304ac712390312b4a9196891173f75`; Git blob `8478b49e4f6204508488ba666257b5529151bd05`.
- `run.log`: SHA-256 `1c88039dae0d4abb7b4fa7c6dd3b9ce1866fcd8d3d36237e1431d6379abf93c0`; Git blob `f88320aeb863b2277df732cf09dab8847abd7c8a`.

## Limits and decision

- The all-zero SHA-256 positive control remains accepted as syntactically valid. Hash syntax does not establish receipt authenticity.
- Human/qualified/independent/blind fields and receipt hashes are still caller-supplied structure, not proof from a trusted human registry or custodian.
- No real human reference, final/holdout corpus, model, Hermes–Qwen runtime, Oracle, Quant service, or remote host was accessed or executed.
- C2 remains **STOP / NON_EXECUTED**. No hidden/refused lot, source patch, merge, activation, permission change, or shared effect was attempted.
- Candidate v3 has structural fixture evidence only. Real reference provenance, custody, source integration/adoption, and qualification remain PARK/UNKNOWN; no N-level claim is made.

Next admissible step: only if separately authorized, bind the candidate to a trusted human-reference/custody source and then assess source integration. Do not treat this receipt as human qualification or as a C2 result.
