# R07 — M03 PR106 → existing synthetic M05 dashboard (DEV slice only)

Date: 2026-12-16. PASS_SCOPE_QUARANTINE_BLOCK_COUNT_AND_RESUME_RENDER / FINDING_QUARANTINE_REASON_NOT_RENDERED / PASS_SCOPE_ESCAPED_REASON_CANDIDATE / PARK_M05_OWNER_ADOPTION.

## Scope / provenance
Base main ac0f098d81e931ec647296857dd318aac7a87965; ETAT b90ba54543e43a473ffb9950f8fc3514ed8bbd03. PR106 OPEN/DRAFT, exact head 146085b8dd14e7615c3d11513d5d74e46ef8b8a1. Source core.py blob 4d34003bc6218bf993a6ebe2a93743733f6a1cf5; dashboard.py f98d86959471532eaa6b1e2e0c7d3be8b6b719ce. Exact Store.stop and dashboard _utc_timestamp/_lease_text/render slices copied from those GitHub files; the executed witness was independently reconstructed for publication from the connector source slices and compared by Git blob to the local file: a1a472d282bcd3b60e99a090c1e5ec0312f8c1f7, exact match. Witness commit 20317996f57675541b54bfdeee89ddc3c3ff9970, SHA256 34663b1920cc2203acba1515c882fba3309db83cb0ff2f7341f1f07e4424a429.
Terminal blob 766171db69d41a6c013800389c13260fe424d1e7, SHA256 359c0e1fb4dd90db263f0515e26b62f7c8e1bfea89e9d7eb3642b12107dfa893.
Command python3 -I -B -S witness.py, CPython 3.13.5, SQLite 3.46.1, local isolated scratch, in-memory database only, exit 0. No external STOP was executed or altered. Fixture tx/event/snapshot are not the full Store/Workspace; no actual HTTP, UI browser, iPhone, native package, project, Oracle, Quant, model, credentials or effect. Not a new T7 qualification or independent review of M03.

## Executed
- Before stop: two leased tasks, zero blocked.
- Synthetic project A stop: one BLOCK, other project still LEASED, STOP visible.
- Synthetic project A resume: STOP label disappears, one BLOCK and zero verified remain; reason STOP_EFFECT_OUTCOME_UNKNOWN persists in the fixture snapshot JSON.
- Negative: replacing only that reason by UNRELATED_BLOCK yields byte-identical rendered HTML; the recorded reason is not visible in the HTML. JSON link already exists. This is a presentation ambiguity, not a bypass of STOP, loss of persisted data or proof of a defect in the native M05 renderer.
- Minimal in-memory candidate inserts an escaped recorded-reason paragraph using the existing esc helper. Both reasons are distinguished, block count unchanged, hostile HTML string escaped. No product file modified; candidate not adopted.
Four positive groups and one reproduced negative finding; no aggregate qualification.

## Handoff
M05: decide whether the existing synthetic read-only dashboard needs explicit quarantine reason visibility (or reuse a native view that already distinguishes it); if so consume the one-line candidate and extend maintained tests for missing reason and layout. Do not equate RESUME with proof of reconciled effects. M03: PR106/T7 adoption and expiry/protected-effect reconciliation remain PARK. This does not satisfy the blocked Supervisor.cycle → M04 lease handoff or M06 CAS contract. No changes to main/ETAT, owner branches, permissions, STOP, deployment or activation; C2 STOP/NON_EXECUTED and other gates unchanged. Physical cessation of predecessor chat UNKNOWN. No independent review claimed.
