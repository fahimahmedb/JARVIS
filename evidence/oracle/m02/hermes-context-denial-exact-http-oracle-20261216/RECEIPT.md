# M02 — exact HTTP sequence oracle for explicit-context diagnostic

Date: 2026-12-16  
Role: M02 — Intelligence  
Status: **PASS_SCOPE_M02_EXACT_HTTP_SEQUENCE_ORACLE_PREDICATE** / **PARK_HOST_DIAGNOSTIC_PENDING_ORACLE_ONLINE_AND_OWNER_ADMISSION** / **UNKNOWN_FULL_CANDIDATE_EXECUTION**

## Scope and provenance

- Evidence-only branch: \`m02/hermes-context-denial-exact-http-oracle-20261216\`.
- Branch base: main \`881833bdc61f3c2ba280eb3d455889241faa8d4d\`.
- Original diagnostic candidate: \`evidence/oracle/reuse/m02-dedicated-model-20261213/explicit-context-denial-dev.py\`, original blob \`71d3825b73fb918b298e1b407f1843d7d27dcca5\`.
- Prior M02 static review: \`m02/hermes-context-denial-candidate-review-20261216\`, receipt blob \`566ec01d839ee15dac73b86b5f074c67fadacede\`.
- Prior review finding: the former \`bool(attempts) and not calls and not callbacks\` predicate could accept the already-observed four-GET-plus-POST startup sequence.

## Minimal correction applied on this evidence-only branch

The candidate now requires the complete observed HTTP attempt list to equal exactly:

\`\`\`python
[("POST", "http", "127.0.0.1", 8081, "/v1/chat/completions")]
\`\`\`

A separate assertion still requires both handler calls and callbacks to remain empty. Any GET, extra POST, other method, scheme, host, port, or path fails the sequence assertion. The inner positive marker and outer runner marker were both renamed to \`PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_EXACT_HTTP_SEQUENCE\`, preventing the outer runner from accepting the former diagnostic-only marker.

GitHub readback after the update:
- Candidate blob: \`5ac5c052b4982c2f493de18fe190c0ef501ee2f1\`.
- Source-bound test blob: \`e2d73140447b2972c99d70389c6b431f50a4f7f3\`.
- The exact predicate is present, the old weak predicate is absent, and the new marker occurs exactly twice (inner output and outer acceptance check).

## Test actually executed

Environment: CPython 3.13.5, Linux 6.18.64 x86_64.

A local AST-level test executed the exact replacement predicate fragment with synthetic inputs: **12/12 PASS**:
- positive: exactly one expected POST, with no handler/callback;
- negative: the previous four GETs plus POST, no attempts, GET-only, duplicate POST, wrong scheme, wrong host, wrong port, wrong path, wrong method, handler side effect, callback side effect.

The committed \`test_exact_http_oracle.py\` is source-bound: when run from a repository checkout, it parses the candidate's actual \`DEV_SCRIPT\` string and executes the two actual \`need(...)\` predicate expressions. That committed source-bound test file was not itself run against a full local checkout during this session. The 12/12 result applies to the exact predicate fragment only, not the whole runner.

## Limits, authority, and decision

- The full host runner was **not executed**. It requires the exact AArch64 Oracle host, root/systemd authority, and the dedicated UID/GID. The latest M01 state reports Oracle offline; no OWNER admission for this host diagnostic is present in this task.
- No Hermes process, Qwen model, HTTP request, systemd unit, Oracle host, Quant service, project, or shared state was accessed or changed.
- No source product patch, merge, PR, activation, permission change, cost, or C2 execution.
- C1 remains \`BLOCK_CONNECTOR_REFUSAL\`; C2 remains **STOP / NON_EXECUTED**.

Decision: retain this only as an evidence-only acceptance-oracle correction. Do not run the host diagnostic until Oracle is online and an explicit OWNER admission exists; then run only the single no-model diagnostic with the exact sequence oracle. Payload compatibility and QA remain later, separately admissible steps. No Hermes–Qwen qualification or C2 result is claimed.
