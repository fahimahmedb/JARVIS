# R07 — M03 LeaseScope → M04 controller-owned Hermes scope → M06 CAS

**Decision:** `PASS_SCOPE_M03_M04_HERMES_M06_CAS_WITH_CROSS_THREAD_FAIL_CLOSED_LIMIT`

**Type:** evidence-only DEV composition. No product source changed, no PR, merge, rebase, activation or promotion.

**Evidence branch:** `support/r07-controller-owned-hermes-cas-composition-20261216`.

## Exact subjects

- Base main at branch creation: `f9a792a5ac00c070567f9a5b0931697c4ddd90b5` (ETAT blob `dbed19dee2ed50e5a3a69e316d53dd7374cc8aa3`). Main source files were fetched at `e747b168e375970b2ff10c4e395107b1122ea8f5`; intervening main commits changed ETAT only.
- M03 candidate: `m03/lease-backed-scope-producer-dev-20261216` @ `73450f14da91adb7702b5e2f5f8009498d220235`, `jarvis/core.py` blob `8d94f837c7c40f39e9478fda6715012883c5c6fe`.
- M04 candidate: `m04/controller-owned-registry-scope-20261216` @ `21f71a58bce9416c61afd181b92023476bfe75c3`, `jarvis/m04_controller.py` blob `be9c32b853a01f267f4903a2d2ca3217d53083fa`.
- M06 candidate binder: `m06/f29-owned-entry-cas-fix-20261216` @ `2101663bb80de57fbfdabaffd86a992ddd7ced3f`, `jarvis/hermes_document.py` blob `c23e7d688a330862a7617a2e52765e6b1a83c19a`.
- Hermes native `tools/registry.py` blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f` and `tools/arg_validation.py` blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288`, both from `NousResearch/hermes-agent` commit `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- M06 verifier modules and support files are pinned in `source-pins.json`. All 14 source files were checked in the witness against their Git blob IDs; SHA-256 and byte lengths were recorded.

## Execution

- Host: MacBook-Air.lan; Python 3.13.7, Darwin.
- Command: `python3 -I -B -S integrated_controller_cas.py`.
- Process: `96337`; exit code: `0`.
- The witness loaded exact pinned modules, used a private synthetic SQLite Store and four synthetic project leases, and replaced `GhReadOnlyGet` with an in-process JSON double. Four controller constructions made 15 synthetic GET calls. No network, token, credential, real repository, Oracle or Quant service was used.

## Results

- M03 candidate `Store.claim()` → typed `LeaseScope.is_running` → M04 controller callback: PASS on the creating thread.
- M04-created absolute private native scope, mode 0700: PASS.
- Actual pinned Hermes registry: nested same-name tool scopes remain isolated; inner cleanup preserves the outer entry; both scopes are removed on exit: PASS.
- Native binder nominal read and M06 `verify_find_many_receipt`: PASS. Receipt reports `controller_coverage=COMPLETE_VERIFIED`, `model_coverage=EXCERPTS_ONLY`, `claim_status=UNKNOWN`, `authority_granted=false`.
- Unknown arguments, duplicate `find_many`, bool-as-index, bare-thread access and escaped handler after close: refused before extra transport.
- Project STOP revokes the exact M03 LeaseScope; resume does not revive the old lease; M04 stays revoked and issues no additional GET: PASS.
- Native registry same-toolset replacement: stale identity restore returns false, foreign entry is preserved, and binder cleanup raises `NATIVE_DOCUMENT_CLEANUP_CONFLICT`: PASS.

## Challenge and limits

A copied Hermes ContextVar scope is visible in a worker thread, but the M03 candidate's SQLite-backed `LeaseScope.is_running()` raises `sqlite3.ProgrammingError` when called from that other thread. M04 fails closed with `DOCUMENT_READ_REFUSED` before transport. This is a real availability limit if dispatch is offloaded.

The pinned Hermes `ToolRegistry.dispatch` calls synchronous handlers inline (source lines 1014–1035); the candidate binder registers a synchronous `def handler`. The nominal tested path is therefore same-thread. Whether the admitted runtime invokes this tool from a worker thread remains **UNKNOWN**; no runtime was exercised. Do not silently treat the cross-thread path as qualified.

Not tested: M03 Supervisor lease publication/wiring; trusted request origin; `objective_version` binding; full JARVIS/Hermes package import or maintained package suites; real GitHub GET or credential path; actual runtime, model, iPhone, endurance, activation or promotion; arbitrary hostile in-process code outside the supported controller API.

The test does **not** establish end-to-end integration, production readiness, permanent activation, or real-project admission. C2 and all existing STOPs remain unchanged; no blocked or masked lot was touched.

## Next action

M03 owns the missing Supervisor wiring from a real claim to the typed LeaseScope and its origin/version binding. M04 owns consumption of that callback; M06 remains the independent verifier. After those source changes and the required synthetic admission, R07 can repeat only the new Supervisor-to-controller composition. The cross-thread availability question stays PARKED until the actual runtime dispatch threading model is evidenced.

## Artifact hashes (SHA-256)

- `witness.py`: `c260fba2ef6fa9ce872f523c1a56186ed7edf1342e8214ddd8986302371f649f`
- `source-pins.json`: `224eb73cc8904d1b06497460025dc7fb63e6fc39c081f09c2029aac52b4fc8dd`
- `run.json`: `4e89631d305ef48f27c1d7b2a09f61b87e27a9bad93884448daff80c82330214`
- `terminal.log`: `28da9f9636de5d5d060160f1e28793d0c686e1d79ee70ad2b1b397d356fab667`