# R07 — native prune SQL transaction (DEV only)

Claim #7718217382. REUSE previous store-facade evidence #7717769198; different seam, actual SQLite native prune implementation and actual row-state rollback. No previous budget/PR75/76/callback test replay. PR75 integrated independently #7718193730, PR76/M05 active on distinct subjects. R09 pagination awaiting M06 adoption.

## Exact subject

Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Fetched source blobs:
- persistence/sqlite/conversation/_store/prune_rewrite.py 16017cc6bd34ad61f31e983ee5e4c3ab06144d33
- persistence/sqlite/conversation/_store/messages.py 980abb9640d11a65d80b6c8d0dc23d29dad7de1a
- persistence/sqlite/conversation/_store/messages_sql.py 243dc4bdaf1778256a87183c446784f35b67844b
- persistence/sqlite/conversation/_store/transcript_repair.py 1e68f9f57b530031f35a353205361e82eac63e14
- persistence/sqlite/conversation/_store/identity.py 1f31da5feded199d717085969f94f428f41986fa
- persistence/sqlite/_schema_ddl.py 035e9aa9ba266aa28fb4740798ecdb2e5e8d2dfd
- session_rules/turns.py e72ab8a1275824710f625e6b9cc1a6f624990321

19 exact function ASTs fetched, compiled with postponed annotations, exact messages DDL and selected display triggers, insert/owned-columns/constants excerpts. Per-excerpt local SHA256 in archived log, entire payload preserved. Not entire imported production modules. Mac Python3.13.7 SQLite3.50.4 PID62803, 4/4 unittest methods, 0.176s, connector process exit0, own scratch removed. Real temporary file/real BEGIN IMMEDIATE/COMMIT/ROLLBACK, real independent connection and real SQL trigger failure. Native rewrite, held row mismatch, snapshot, row state restoration, row parameters, display ordering and identity code used.

Explicit periphery: custom holder (real SQLite transactions, not actual StoreHolder), simple sessions table, error types, selected UID/sanitize/JSON/chunk functions and fixtures with tool roles, ordinary valid strings, no lease holder, prefilled display slots, no migrations/FTS/session counter qualification. Unused native guard/model-config/fallback/reconcile branches refuse execution. No actual lease test or full store. No reading existing state.db. Process-local audit hook rejects non-scratch SQLite connects/writes and network/subprocess; not OS sandbox proof.

## Executed observations (4 methods, not a count of prior scenarios)
1. Nominal rewrite of two rows: same active ids/order, unchanged third row, archived original twins, new read-back CAS stamps. Second rewrite using the updated stamp succeeds, identical replacement produces zero new writes/twins.
2. Actual second connection changes second row; held_row_mismatches reports it, entire batch refuses stale row, no archive twin, no changed row or caller stamp.
3. Injected real SQLite BEFORE UPDATE trigger aborts second row, after first update/twin/stamp; rollback restores all stored rows AND caller replacement stamps. Removing the fixture trigger and retrying the same pairs succeeds, with exactly two archived twins. This is diagnostic retry on an isolated local fixture, not runtime retry authorization.
4. Duplicate call id with no exact row id refuses ambiguity; unchanged database, zero twins.

Decision PASS_SCOPE_R07_NATIVE_PRUNE_SQLITE_TRANSACTION_DEV_ONLY. Native SQL and transaction/row-stamp seam demonstrated, actual holder/lease/store adapters and provider outbound/reload still UNKNOWN. No product delta, no new gate/retry/permission, no activation. Next distinct increment is native modern store adapter connection to this existing real SQLite boundary if feasible. T04 BLOCK/T03 NON_EXECUTED. Separate reviewer required.

Archive gzip SHA256 2b17309c862e5067d90617110a0165839bbf46140d76a473307be41b6004d90b; base64(gzip(JSON map script.py,payload.json,terminal.log)); payload contains exact excerpts and SQL for reproduction. Execute archived script.py with global PAYLOAD from payload.json in fresh isolated Python process; no access to existing runtime. No Oracle/Quant/real project/model/main/ETAT/merge/cost/rights change.
