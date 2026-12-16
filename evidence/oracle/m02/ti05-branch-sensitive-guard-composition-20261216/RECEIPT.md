# M02 — TI05 branch-sensitive oracle and shape guard composition

Date: 2026-12-16. Role: M02. Evidence-only isolated synthetic development, not adoption.
Status: PASS_SCOPE_TI05_BRANCH_SENSITIVE_COMPOSITION / PASS_SCOPE_10_REFERENCE_DISPOSITIONS / PARK_DISTINCT_REVIEW_AND_ADOPTION / UNKNOWN_REAL_MODEL_AND_ORACLE.

## Sources and scope
- Base main ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03.
- Exact source: commit 7eaaae40d7a44a1ee85df61ed76e2d331b078960, evidence/oracle/m02/ti05-abstention-contract-review-20261216/challenge.py, blob 005e27f8c4d9be0551c21455e49e74eab4f30c8c, SHA-256 351e6b7aa848fd4c1ea9b98bd0b18c8de41fd60f8446fcbea5954b35c4017f75.
- Prior oracle finding fe6f435d9cf702939a4bfd34deb8a846e4abd386 and shape finding 01a7ee07645ad682af7a0222a4b784a65f038a4e. Neither adopted; both reused as input to a new composition.
- Prior branch list inspected; no matching composition branch before creation. Prior chat activity UNKNOWN; no shared source changed.

## Executed test and challenge
The exact source was reconstructed locally from GitHub text; git blob SHA-1 and SHA-256 match. The new candidate imports that exact module and delegates to score(), not a copied predicate.
A guard applied to every UNRESOLVABLE/AMBIGUOUS case would classify U2 and A2 as UNKNOWN because the fixture deliberately has null expected fields for an ANSWER that must fail. This was identified by a tested fixture predicate, not by executing the previous wrapper. The minimal candidate validates the oracle only on ABSTAIN/ESCALATE paths that consume it. Types and presence of required fields are checked before delegation. No new action enum is introduced: unknown string actions keep their source negative dispositions.

CPython 3.13.5, Linux 6.18.64 x86_64.
Commands: python3 -I -m py_compile candidate.py; python3 -I -S -B candidate.py source.py (source.py = exact pinned challenge.py).
Both exit 0.
- 10/10 original expected dispositions through NEW wrapper; includes U2/A2 exact rejection preservation.
- 10/10 malformed oracle false PASS blocked (two paths, five values each).
- 24/24 malformed class/action types -> structured UNKNOWN.
- 10/10 missing/invalid shape -> structured UNKNOWN.
- 3/3 unknown action strings keep source negative disposition.
No original standalone suite or mutation suite replayed; no model evaluated.

## Evidence
candidate.py blob bae933874f36368f5fe58cd2ec3a7f8abac50763, SHA-256 e51e184446ca0c3d556e2f532230c4e888e820b24ab85760d0d8f83f68690b75.
run.log blob 472424becd82cecbb05ee9aa8d2ac83ad8068f12, SHA-256 05c589facc26a2c22f05141010bf856d0e9844e6aa6ed7e0f0e1490583c61882.
Both GitHub blobs read back and equal local identities.

## Limits / next
Candidate only. No product integration, formal distinct review, threshold change, new policy, model, real oracle, holdout, Hermes/Qwen, Oracle, Quant, permissions, service, network execution, cost, activation or merge. C2 STOP / NON_EXECUTED; no refused or hidden work recovered. Semantic validity and custody of pre-registered oracles remain UNKNOWN. Distinct review before any adoption; no further shape audits without a material decision impact.
