# M03 — lot C: PR99 admission × lease scope × PR106 quarantine

2026-12-16. PASS_SCOPE_M03_PR99_LEASE_PR106_ADMISSION_COMPOSITION_6_OF_6 / NO_PROMOTION.

Parent evidence receipt: 57b48a25f854da430d85037a0811e023d4bb5006, receipt blob 77a62ee837a71d8d2e5cc799aa43bc11958af1a9. Reuse its exact witness.py blob 32d402fa1ed964a1be3bb88b0b6129dd6ee705c8 via runpy without replaying its eight tests. PR99 exact HEAD a1b8c0c180a0661059223985c967eef91091ef9b, core.py blob 287a1b9677028362e1f81f05ed6c474952ae3080. Prior PR99 reduced model 7/7 is REUSE, not rerun. This new witness executes four actual PR99 source slices digest, validate_escalation, submit, provenance, with prior bridge scope/claim and PR106 stop slices. Four new slices' lengths/FNV match connector source; SHA-256 printed per slice. The source fixture database is SQLite :memory: only; synthetic origin strings, no external requests, no real grant.

## Executed proof
CPython 3.13.5, SQLite 3.46.1, clean environment, mode-0700 scratch, private HOME/TMPDIR, 30s bounded Python -I -S -B. Result 6/6 PASS, 0 failures, 0 errors, 0.010s, exit 0.
- Exact duplicate canonical B after synthetic STOP/RESUME returns NO_CHANGE_REQUIRED with same task ID, no extra event, no new claim, old task BLOCK and scope false.
- Genuinely distinct canonical input can admit/claim a new task and scope while old task stays quarantined.
- Event-count CAS from before STOP/RESUME rejected without a new task or event.
- Project STOP refuses new admission in target project even with current event count; other project admits and claims.
- Global STOP refuses canonical admission even with current event count.
- Injected escalation event failure rolls back new submission and event while old quarantined task remains unchanged; SQLite integrity OK and no FK violations in this case.

Witness admission_witness.py Git blob 2b8c42ebcfe9b43165653095114cb3021d101860, SHA-256 c291e1d195d7a4408e4614addd5a85faaed44b1821fe9bd6f2d64e0c93a92ec1. Terminal admission-terminal.log Git blob 746c1e3641b82beb98fa4db78a3df80ace8e6ccc, SHA-256 408c4a402bf06ff76768de2973857d44c4469b9ed0839658a93c98883503ec78. Both remote blobs re-fetched and exactly match local blobs. FNV checks are transcription checks, not cryptographic proof of complete product sources.

## Decision and boundaries
No new conflict found within this specific admission/quarantine composition. The full Supervisor path, actual catalogue construction, origin A authentication, objective_version, protected effect boundary, ambiguous expiry, and runtime thread model are not demonstrated. Store direct call success does not authenticate request A or prove full cycle behavior. The user-facing STOP state, product files, main, PR99, PR106, runtime, Oracle, Quant, real projects, credentials, permissions, service, cost, installation, deployment and activation were not changed. Physical cessation of predecessor chat UNKNOWN. C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK unchanged. T7 full adoption, T8 origin/cycle adoption and integration remain PARK.

Next precise action: use exact authorized checkout to combine the previously isolated candidates without losing either definition/test group, correct the bridge STOP/RESUME test to require a distinct task identity, preserve the existing Supervisor fixture correction, run combined maintained tests and obtain distinct review. Then wire the existing held lease into the actual cycle without a second claim. Keep trusted origin/version and expiry/effect handling as separate unresolved guards.
