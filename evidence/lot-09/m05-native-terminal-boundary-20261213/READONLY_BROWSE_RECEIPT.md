# M05 DEV — strict read-only browse vs native schema reconciliation
13 Dec 2026; contract R03/C03 unchanged, main 2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab, previous M05 evidence b334f86b4ff2922b6e7fb05bf91d8dc8657d5278. No repeat of six patches, R2, F24 or M03.

Source at Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64: web_server_sessions.py blob 6084ee3d86a3b193adf5f92eb7a8713ae7f12e0b L388–463 exact _open_session_db_at_path; on DeclarativeDrift it calls open_store_admin(read_only=False).reconcile_drift_for_browse despite read_only=True. status.py blob 564eb511c9a4557605131f9f57a66255c9be9399 L97–145 calls this reader for active-session count, L624–789 public status calls get_install_id before final signed-out projection; install_identity.py blob 1517b255f4349c8e94490dcbffa0fb9dd06820b8 read_or_create_install_id may mkdir and mint identity. Neither status endpoint nor identity module executed in this test; do not infer a live incident or a secret disclosure. Scope excludes prior actions.py maintenance GET. Existing R03 specifically prohibits repair, bootstrap and generation selection on read.

Actual local Linux Chat container Python3.13.5 SQLite3.46.1, scratch private and removed; exact function body compiled/executed, connector/containeur FNV32 + byte length verified, local SHA256 below. Real SQLite fixture DB and reader mode=ro; declared doubles for persistence reader/ready, admin reconcile, exception classes, other imports. Admin double executes a real additive CREATE TABLE only on own fixture; owned case refuses in double. This proves native control flow reaches RW admin in drift, not upstream DDL, ownership or runtime guard implementation. Strict intervention in isolated excerpt: immediately raise HTTP503 at DeclarativeDrift instead of invoking admin; no integration patch, no change to other callers. Eight cases compare bytes, exact call sequence and all reader closes. No listener, network, ARM/Mac/AMD, real project, shell tool or model.

Primary stdout, exit0:
```
PIN 3652 0xd9ba2cec 81cbb2efb0fb4f35873cfd5494fa6e30c05369368d0147ae6b74f3706656f937
PRIMARY 472 3.13.5 3.46.1 PROBE_SHA256 b0ed30015daa1e10318e823a458074237bd327536ecbb76aed172aed536c8338
CASE missing strict False status 503 calls [] bytes_changed False
CASE missing strict True status 503 calls [] bytes_changed False
CASE clean strict False status 200 calls ['reader', 'close'] bytes_changed False
CASE clean strict True status 200 calls ['reader', 'close'] bytes_changed False
CASE drift strict False status 200 calls ['reader', 'close', 'admin_rw', 'reconcile', 'reader', 'close'] bytes_changed True
CASE drift strict True status 503 calls ['reader', 'close'] bytes_changed False
CASE owned strict False status 503 calls ['reader', 'close', 'admin_rw', 'reconcile'] bytes_changed False
CASE owned strict True status 503 calls ['reader', 'close'] bytes_changed False
PASS_SCOPE_M05_NATIVE_BROWSE_DRIFT_CONTROL_EXCERPT_SQLITE_DOUBLES_ONLY=8/8
SCRATCH_CLEANED
```

Decision: mobile read scope must use an existing admitted, initialized, pinned source and a strict reader with no heal/bootstrap path, and return source unavailable on drift/absence; not call normal browse helper merely because read_only=True. Do not global-patch this shared helper or claim M03 authority; connect existing read primitive under M05 surface only. Health/status liveness is not project state, and public status must not silently mint a generation. Reuse M03 R3c DEV authority evidence, not a proof of admission for a read without worker or under STOP; M06 F24 remains distinct. Probe deleted with scratch, hash not a durable script. No code production, main/ETAT, activation, merge, iPhone, additional cost.