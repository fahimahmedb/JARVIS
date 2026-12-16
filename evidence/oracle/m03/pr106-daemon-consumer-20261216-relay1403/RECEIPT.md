# M03 — PR106 daemon in-flight project STOP: characterization and minimal DEV correction

2026-12-16. FINDING_PR106_DAEMON_INFLIGHT_PROJECT_STOP_ABORTS_INDEPENDENT_WORK / PASS_SCOPE_M03_LOCAL_DAEMON_QUARANTINE_CLASSIFICATION_10_OF_10 / PARK_CANDIDATE_ADOPTION / NO_PROMOTION.

## Identity and execution
PR106 OPEN/DRAFT, HEAD `146085b8dd14e7615c3d11513d5d74e46ef8b8a1`; main parent `ac0f098d81e931ec647296857dd318aac7a87965`, both rechecked after execution. Previous Worker lot `d6ce73e05af72388037e715122523e26ed9e7402`, Bridge+PR106 Core and Supervisor compositions #7771615128/#7771668642 are REUSE; this is a distinct default daemon consumer. Other relay was still publishing at 13:06:49 UTC; physical cessation UNKNOWN; no exclusive takeover or shared candidate edit.

Five complete files from exact PR106 fetched via authorized GitHub read connector, copied into unique private Mac TemporaryDirectory, Git blobs recomputed before each run (terminal pins). CPython 3.13.7, SQLite 3.50.4, Darwin x86_64. Python -I -S -B, explicit scratch module paths, clean child environment, private HOME/TMPDIR, 35s limit. The maintained test subset is singleton/global STOP, project STOP/other progress/signal, bounded empty queue, invalid database; child processes are fixture-only. Two maintained daemon tests (detached-client and kill/expiry) were not selected. No service installation or actual runtime access.

## Original subject — finding
PID 8262 finished; 4 maintained tests plus 1 characterization test, 5/5 PASS, 1.771s, exit 0. The PASS is **witness success, product continuity FAIL**: actual default serve -> Store.run_once -> finish; injected deterministic project STOP using a separate Store connection after claim and during local fixture observation. A becomes BLOCK/STOP_EFFECT_OUTCOME_UNKNOWN, attempts one; finish raises STALE_OR_STOPPED_LEASE; daemon publishes ERROR/Refusal, B remains PENDING, zero receipts, global_stop=false. A separate bounded fixture invocation (not automatic continuation) processes B while A remains blocked. No external effect or production action.

## Candidate — minimal correction and challenge
Patch changes only Store.run_once in private scratch: on exact stale refusal, read the already persisted quarantine row for exact task ID, reason, generation +1, cleared owner and lease; report BLOCK (or STOP if global stop currently active). No second claim, retry, finish or new state/event write. All other refusals remain errors. No change to Store.stop, finish, lease guard or admission.
Candidate core blob `2497a4861989de5a7b4559479fd63d028acb592b`, patch blob `1743b468295663196943b0d060c203e34d951845`.
PID 8310 finished; 4 maintained tests rerun on changed candidate + 6 new targeted tests: 10/10 PASS, 2.195s, exit 0. Project STOP in flight: same invocation reports blocked=1, verified=1, B sole receipt; global STOP: exits GLOBAL_STOP and no B observation/receipt; fixture-only project resume still no A replay; non-quarantined stale refusal, wrong quarantine generation, unrelated refusal all fail closed. Both runs reported zero fixture leftovers and scratch removal True.

## Evidence and limits
- inflight_stop_consumer.py blob `33e3988ef4bf6888ff02d9ee2b81deaa709257bc`
- inflight_stop_correction.py blob `1f1a32f00136ad88f73b6009070efe69dd0b37ff`
- candidate.patch blob `1743b468295663196943b0d060c203e34d951845`
- characterization.log blob `cd442f6487b903b8f7c5a6e60962bee1faffa9ed`
- correction.log blob `46e339bbb5f544d2f93925ba249745ad014985f6`
Witness/patch Git blobs match the execution pins; logs are captured output body, transcribed without tool wrapper metadata, not independently signed logs. Exact file subset only, not full checkout/package, no bridge/PR99 combination or independent review. This does not prove a global STOP OS barrier, protected remote effects, ambiguous expiry, authenticated grants, native cycle or M04 callsite. It reports an existing quarantine, not a successful task. No actual STOP, permission, service, runtime, Oracle, Quant, project, credential, external network call, installation, deployment, activation or cost changed. Main/ETAT/PR106 unchanged; evidence-only patch not applied remotely. C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK and previous PARK unchanged.
Next: distinct review of exact patch and persisted outcome classification; then consume only on authorized eventual exact M03 candidate with maintained tests and effect/expiry boundaries intact. Do not treat this proof as admission.
