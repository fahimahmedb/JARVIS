# M03 — native recovery receipt identity (2026-12-14)

Independent continuation of 1cd26b945314d02c6f99b4841a3012c09254b449. No repeat of prior tests. Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. New candidate: native Kanban recovery rather than UI status projection.

## Primary source observations
- gateway/session_kanban.py a5c78442b6fc4629cd1fc801c4028bc1b3a75981 L100–165: owner_admitted marker is committed BEFORE submit; it contains db/session_id/request_id/pid/birth but not admission_id/principal_id. Successful submit uses authenticated connection.actor and returns receipt. L153 identifies actor.subject for the committed lookup. A marker alone is not proof of completed admission.
- gateway/session_contract.py 7b67332a65cc4734664abd23914e7861f52fc676 L55–64: AdmissionReceipt contains admission_id, ref, sequence, status, outcome, authority_epoch, execution_generation; no principal. The worker client 3632b00447a000438d6588613f327d4057a8d7b2 L103–145 retains session_id/admission_id from kanban.run and later reads prompt.receipt. A worker-held identity is not independently authenticated controller evidence.
- hermes_cli/kanban_owner_recovery.py 5477db5da34b7469ea3a795bc2713ad2efd6840f: _admission_row selects rows[0] from session_id/request_id partial-key match. Its caller owner_reclaim_paused uses terminal/outcome in a reclaim decision. This is not a suitable replacement for the stricter M03 authority predicate.
- persistence/sqlite/authority/_admission_owner.py dcdc0fb358c5c30521a8db955041812a455f7a1c L253–269: match_admissions orders by seq and matches all supplied filters. Native admission DDL uniqueness includes principal_id; distinct principals can share session and request at schema level.

## Actual independent DEV contrast
PID563, Python3.13.5, SQLite3.46.1, pipeline exit 0/0; 4/4 passed. Executed exact _admission_row and match_admissions function excerpts with real SQLite and pinned native_admissions.sql (24fc7ecb94ed238ce9f4f8662084f736e009555a). Holder, row conversion and import surfaces explicitly doubled; no live reclaim or dispatcher. Exact script and log hashes matched remote blobs; both excerpts compared character-for-character to pinned upstream files.
- Script cf68fc225569cdd992ac12048a6fa178e8a4d598
- Terminal c99839f420c33bb365e1bc5474cf640f3223ec8f
- Excerpts SHA256 6f7483fa4a878c2b8f22e2010115c72a29c3cef4528d6b722160e6b5c70d6af0 and 654827edfcb52e536ecf41e95587a391c3662e42f4811717a7f7a58765b277e4.
- Missing row -> None; single active -> started; two principals -> terminal or started depending on insertion sequence, despite same active expected identity. Exact identity filter returns the active expected row in both ambiguous fixtures. Existing M03 strict predicate also rejects ambiguity; do not weaken that safeguard to a filtered first row. No write across reads; fixture removed.

The synthetic ambiguity is schema-admissible, not proof it is reachable via an authorized production RPC. No upstream defect exploit or actual unsafe reclaim asserted.

## Decision / minimum continuation
REUSE existing strict M03 guard V2 12f113cfd7aa3d6e563eb3f501aa8be093c040c9 and owner receipt inode/identity pin 4cc354e13887c030813426251b69c5158afa4e80; reject _admission_row as authority source. Native handoff point identified: successful authority.submit with authenticated actor.subject and returned admission_id/ref, correlated to the exact board/task/run/claim and independently protected receipt. This is a source-level candidate, not an installed hook, grant, proof of capture, or second scheduler. A live admitted controller must independently receive the identity, verify the protected durable row and ambiguity, reconcile dependency/claim and STOP before effect. Existing M04 local consumption is established in the previous receipt. Missing independent authorization/reader and native effect remain BLOCK. R4 frozen, S01/S02 current-reader prerequisite unchanged. No modifications to Hermes code, privileges, host, real project, main or ETAT; no model, service, or new expense.
