# Receipt — Transverse challenge of M04 project-binding candidate

Date: 2026-12-16  
Role: Ingénieur transverse  
Base exacte: `main@4f6d9c5ca38447491736fcdb12749a210909ad8d`  
ETAT blob: `896499e43eb6292632ba403c8181e7bc0289613b`  
Evidence branch: `support/transverse-m04-callback-binding-challenge-20261216`

## Verdict

- `PASS_SCOPE_M04_CANDIDATE_CALLBACK_BINDING_CHALLENGE`
- `PASS_SCOPE_TUPLE_MISMATCH_REJECTED_BEFORE_TRANSPORT`
- `FINDING_CALLBACK_NOT_BOUND_TO_M03_SCOPE`
- `CLASSIFICATION_TRUSTED_CALLER_MISBINDING_NOT_EXTERNAL_BYPASS`
- `PARK_M04_OWNER_DESIGN_DECISION_AND_FULL_CHECKOUT_REGRESSION`

## Exact subjects

### M04 project-binding candidate

- Branch: `m04/controller-m03-project-binding-20261216`
- HEAD: `5ae667f920f9b87b2d24045b61520e4eb854ec7d`
- Controller blob: `77450c3f3bdbb204b610fe25c7c974a6814b2a56`
- Test blob: `4aca563e93969bab07b9b9713072bf7b6648f237`
- Receipt blob: `1c99ad518d92404ac68631d6b9a8078bc75ca69f`

### M03 producer

- Branch: `m03/lease-backed-supervisor-bridge-dev-20261216`
- HEAD: `5265c8c3e520ba7b9d5639aeebe05503b97afee4`
- `jarvis/supervisor.py` blob: `1abc6f00e0433c47b7ce999c20a2a374989b14cb`
- `jarvis/core.py` blob: `8d94f837c7c40f39e9478fda6715012883c5c6fe`

The M03 method returns the lease and a bound `scope.is_running` callback; the underlying `LeaseScope` has its own `project` identity. The callback is a boolean callable.

### R07 counterexample being followed up

- Branch: `support/r07-supervisor-m04-source-slice-composition-20261216`
- HEAD: `9470b00fe6d8717d674b31036806b296b2aab013`
- R07 receipt blob: `4eaa173d92ad7cd0250645e6371105b710f0a296`
- R07 witness blob: `86726b6048630899f9cbf89492115e334da4f947`
- Tested M04 controller in that witness was the older `m04/controller-owned-registry-scope-20261216` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`, not the project-binding candidate.

R07 comment #7758184067 correctly classifies the original mismatch as an out-of-contract trusted-caller misbinding, not a network or authorization bypass, and asks M04 to decide whether to harden the seam.

## Candidate code review

The M04 candidate adds `m03_scope` and refuses unless `m03_scope[1] == grant.project`. This closes the case where the supplied scope tuple itself names a different project than the M04 grant.

However:
- `m03_scope` and `is_running` are separate parameters.
- The guard compares only the tuple's project to `grant.project`.
- `running()` invokes `is_running()` and checks only whether it returns exactly `True`.
- No code checks that the callback is bound to the same M03 scope or has the same project identity.
- The M04 maintained tests cover mismatched/malformed `m03_scope` values before transport, but do not cover a p1 callback paired with a p2 scope tuple and p2 grant.

The candidate therefore retains a trusted-caller misbinding seam even after the tuple/grant equality check.

## Counterexample actually executed

A local Python 3.13.5 source-derived harness copied the `guarded_document_controller` logic from controller blob `77450c3f3bdbb204b610fe25c7c974a6814b2a56`, with synthetic transport, reader and document-result stubs. It did not import the full M04 package or execute the byte-identical source file.

Command: `python3 /tmp/m04_callback_scope_misbinding.py`  
Script SHA-256: `5dac898a4e8419f02bcdba24307a4e17e915a60289fc35369f10f2119b811b2b`  
Terminal log SHA-256: `63200bc4304fae2eb4c42124e81d34d148e57dd874f5accffd43a3c470dfc634`

Observed:
1. Negative control — `m03_scope.project=p1`, `grant.project=p2`, callback from p1: refused with `DOCUMENT_CONTROLLER_PROJECT_SCOPE` before transport; counters `transport=0, reader=0, read=0`.
2. Counterexample — `m03_scope.project=p2`, `grant.project=p2`, but `is_running` is the valid callback bound to p1: accepted; counters `transport=1, reader=1, read=1`; result `grant_project=p2, project_read=p2`.

This demonstrates that the tuple/grant check works, but does not bind the boolean callback to that tuple. It is an API-contract/caller-misbinding risk only. No untrusted model/mobile input, network, real GitHub request, credential or real project was involved.

## Minimal handoff to M04/M03 owners

Choose one explicit contract; do not silently assume the tuple and callback are paired:
1. Prefer one typed, immutable project-bearing M03 scope handle containing both project identity and the running guard; M04 should consume that handle and derive the callback internally; or
2. Have M03 return a typed handle rather than a detached callback, and make M04 validate and consume that exact handle; or
3. If the design deliberately trusts the caller to pair separate values, document that invariant and add a composition regression that obtains the tuple and callback from the same exact M03 scope, then demonstrates that a mismatched callback cannot reach transport.

M04 owns its controller and must decide whether to harden. M03 owns the producer return contract. Transverse does not modify either branch. Full M04 tests/package regression and distinct review remain unexecuted.

## Boundaries

- This was a local source-derived counterexample only; no full checkout, maintained M04 test suite, Hermes binder, native registry, M03/M04 end-to-end route or runtime was executed.
- No M04/M03/R07 branch, PR, source, test, ETAT, permission, STOP/C2, service, network, credential, Oracle, Quant, real project, installation, deployment, merge or promotion changed.
- Only this receipt, the harness source and its terminal log are added on a new support branch from the exact current main HEAD above.
- No issue #21 comment or PR was created. Predecessor chat activity remains UNKNOWN; no exclusive takeover is claimed.
