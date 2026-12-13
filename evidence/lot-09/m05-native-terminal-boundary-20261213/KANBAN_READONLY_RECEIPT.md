# M05 DEV — strict read boundary and SQLite WAL side effects
13 Dec 2026. Main observed 2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab; prior evidence a34bac042fb63fd58bce04df87cc4aae10e3e90f. R03/C03 unchanged.

## Sources
Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. plugins/kanban/dashboard/plugin_api.py blob 6d05fcad263b6280f3559e41444c550a12d8fe0a L64–105,L292–375,L381+ uses normal kbc.connect, including current-board fallback. hermes_cli/kanban_db_connect.py blob 3da95d714ed5fd1323acb2fb54e711127f7722b5 L620–633 schema sentinel; L737–808 normal connect has init/migration path; L747–755 existing fenced-descendant read branch. No delegation fabricated. Exact two excerpts compiled in local isolated fixture; upstream UTF-8 bytes/FNV verified separately by connector and container. L620–633 731 bytes FNV1a 768a4155 SHA256 48b88d0a345d783b1a7f04cfc79e1155b4e28799d313f1e064592893639c51cd. L747–755 533 bytes FNV1a 84242e00 SHA256 fdfdd5e6dbf01cd1cac0051cf6d26de86fcf95b858fea28d0fa78e9e05513883. Fixture _kb._lossy_text is a UTF-8 decoder double; not full module or native runtime. First attempt stopped on pin mismatch before test (code units vs UTF-8 bytes); corrected hashing, not source.

## Execution and result
Local isolated Chat container, SQLite 3.46.1, PID 570, exit 0. Real SQLite fixtures, no real JARVIS data, services, network or shared host. Actual child PID 580 UID65534, file 0444/directory 0555, verified snapshots of all regular files. Scratch removed by EXIT trap. Six checks:
- missing DB refused, no creation;
- incomplete schema refused, byte hashes unchanged;
- clean DB read succeeds, INSERT denied, hashes unchanged;
- closed WAL DB in writable directory: read succeeds and INSERT denied, but state.db-shm and state.db-wal created, DB hash unchanged;
- protected clean DB read succeeds, INSERT denied;
- protected WAL DB without sidecars refused (PermissionError from native sentinel), snapshots identical, no new file.
A fork deprecation warning was emitted (multi-threaded parent); child exited 0, no deadlock in this run. No production guarantee derived.

## Decision
mode=ro alone does not establish zero side effects. Keep no-heal/no-bootstrap strict reader and explicit pinned admitted board, no mutable fallback or fabricated delegation. Require actual storage protection and fail unavailable if a safe live WAL read cannot be demonstrated. Do not use immutable=1 to bypass live WAL consistency. Actual integrated native HTTP/WS reader, live WAL and STOP/authorization scope remain NON_EXECUTED; no new global authority or shared helper changes. No iPhone, activation, exposure, shared runtime, costs or promotion. Next: admitted isolated native integration with existing renderer/R2 and six patches (seventh candidate not yet applied/compiled), positive pinned read + refused missing/stale/foreign scopes, no mutation/repair/autostart/claim under applicable STOP, independently observed store/sidecar effects. Consume existing M03/M06 evidence, do not replay.
