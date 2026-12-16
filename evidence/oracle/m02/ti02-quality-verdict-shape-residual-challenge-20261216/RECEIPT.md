# M02 — TI02 quality-verdict shape residual challenge

Date: 16 December 2026  
Status: \`PASS_SCOPE_M02_TI02_VERDICT_SHAPE_RESIDUAL_CHALLENGE\` / \`FINDING_TI02_UNHASHABLE_VERDICT_RAISES_TYPEERROR\` / \`PASS_SCOPE_M02_TI02_DUAL_TYPE_PREFLIGHT_FIXTURE\` / \`PARK_VALIDATOR_PATCH_PENDING_DISTINCT_REVIEW\`

## Scope and exact sources

Evidence-only challenge of the TI02 synthetic full-cost ledger validator. No product source, cost policy, model, runtime, or real ledger is changed.

- Base main at branch creation: \`b738ca6186152f8ab1ee3d5b81b75fa37a13bd47\`.
- TI02 full-cost contract branch: \`m02/ti02-full-cost-ledger-contract-20261216\`, HEAD \`e9fa950ed6deedc376162b08376468345c5f4ff1\`.
- Exact source file: \`evidence/oracle/m02/ti02-full-cost-ledger-contract-20261216/challenge.py\`, Git blob \`5747a1a26a902e3fed55b94579002261f622943b\`.
- Prior TI02 shape-challenge branch: \`m02/ti02-ledger-shape-challenge-20261216\`, HEAD \`f2e0740ca82d88ef23519bcd8a30ddd799322aae\`.
- Prior source-derived scratch helper: \`evidence/oracle/m02/ti02-ledger-shape-challenge-20261216/challenge.py\`, Git blob \`77a34b1a1f45f0cace8b423603375b5a6d66b41b\`; prior receipt blob \`63978cf95cd987cc5387623a8ac195ea4dba15a6\`.

The earlier helper guarded \`oracle_kind\` before set membership, but did not guard \`verdict\`.

## Test plan and actual execution

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.  
Command: \`python3 -I -S -B challenge.py\`.  
Result: exit 0; 8/8 expected dispositions matched.

The probe contains the exact source-derived \`check_run()\` and \`check_pair()\` function bodies from the pinned TI02 file, plus the exact prior scratch quality guard. It does not import or execute the entire original contract module and does not rerun its original 20/20 suite.

Cases:
- Valid \`PASS\`, \`FAIL\`, and \`UNKNOWN\` verdict strings: source and new preflight preserve the nominal ledger result.
- \`verdict\` as a list, dict, or nested list: source \`check_pair()\` raises \`TypeError\`; the previous oracle-kind-only scratch guard also raises \`TypeError\`; the new preflight returns \`UNKNOWN_INDEPENDENT_QUALITY_ORACLE\`.
- \`oracle_kind\` as a list or dict: source raises \`TypeError\`; the previous guard and new preflight return structured UNKNOWN.

## Finding

\`FINDING_TI02_UNHASHABLE_VERDICT_RAISES_TYPEERROR\`: the source quality predicate evaluates \`q.get("verdict") not in {"PASS", "FAIL", "UNKNOWN"}\` before checking that the value is a string. JSON arrays and objects are unhashable, so malformed \`verdict\` values raise \`TypeError\` instead of producing \`UNKNOWN_INDEPENDENT_QUALITY_ORACLE\`. The caller \`check_pair()\` does not catch that exception.

The earlier scratch correction is incomplete: it validates \`oracle_kind\` only. It therefore does not close the newly demonstrated \`verdict\` path.

Minimal scratch-only preflight: require \`quality\` to be a dict and both \`verdict\` and \`oracle_kind\` to be strings before either set-membership test. This preserves the three allowed verdict strings and converts malformed list/dict values to structured UNKNOWN. No source patch was applied.

## Evidence artifacts

| File | Git blob | SHA-256 |
|---|---|---|
| \`challenge.py\` | \`8769113be6d4dcf04faab7f50fbe4b5e4677ea10\` | \`91979fbb4c8584fa38c6e6866dffcbc34b46607dae2b58b2d115605a741770cf\` |
| \`run.log\` | \`cc9fed860e0bb6d345ee4704f7f645ba55ff8dcd\` | \`5d3c620d1ca6fd359fb4718a50ce43d69100cad55e82ba5a2cd8fa10b4be8f3b\` |
| \`SHA256SUMS\` | \`046cdc69170669901982dccda3442df63af9c769\` | — |

## Decision and limits

- \`PASS_SCOPE_M02_TI02_VERDICT_SHAPE_RESIDUAL_CHALLENGE\`.
- \`FINDING_TI02_UNHASHABLE_VERDICT_RAISES_TYPEERROR\`.
- \`PASS_SCOPE_M02_TI02_DUAL_TYPE_PREFLIGHT_FIXTURE\`.
- \`PARK_VALIDATOR_PATCH_PENDING_DISTINCT_REVIEW\`: source/candidate integration and any adoption remain parked.
- This is a source-derived fixture challenge, not a model, runtime, backend, performance, cost, or qualification result.
- No full original TI02 suite rerun; no model, human evaluator, network, real cost, final/holdout corpus, Oracle, Quant, project, permission, service, threshold, or activation used.
- C2 remains **STOP / NON_EXECUTED**. No hidden/refused work was accessed or replayed.
- No source patch, policy change, threshold change, merge, or adoption. No distinct reviewer or formal APPROVE is claimed.
