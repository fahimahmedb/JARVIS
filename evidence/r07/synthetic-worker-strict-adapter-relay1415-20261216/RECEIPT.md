# R07 — synthetic M03 read-only SQLite worker → strict M04 controller

**PASS_SCOPE_R07_SYNTHETIC_STRICT_ADAPTER_WORKER_4_OF_4 / NO_CHANGE_REQUIRED_TO_TESTED_CALLBACK_CONTRACT / PARK_NATIVE_THREAD_AND_EFFECT_BOUNDARY_ADOPTION.**

16 December 2026. Main base ac0f098d81e931ec647296857dd318aac7a87965; main at receipt ac0f098d81e931ec647296857dd318aac7a87965. Role blob 0cf06cb40f7456ce5ca2d4ba09b0d61eb9e7addd. Reuse M03 thread contract f42e3324d5f221e9c919449440cc4877e7639d22 and maintained regression c7320fdb6bedbb88e833820dcdcc0703af9f7334 without rerunning their 12/12 or 32+24 tests. Reuse prior R07 worker-affinity failure ed155b497e9867f054d9b68c3120a762167b1392 as rationale, not a replay. Separate from R07 cache/quote fb2753041cc407006a48a6a76c80bfa484c7f217 (already finished on distinct branch). Old chat physical cessation UNKNOWN; no exclusive takeover.

## Inputs and exact execution

Witness prepublished c66c43538aaa75a86278b44eed08e23e13dc1523, blob 3d73a32dd25ae31d7cb70248162fa5d629e035b9. Exact input Git blobs rehashed inside the Python process:
- bridge Core 8d94f837c7c40f39e9478fda6715012883c5c6fe and Supervisor 1abc6f00e0433c47b7ce999c20a2a374989b14cb at 5265c8c3e520ba7b9d5639aeebe05503b97afee4;
- PR106 Core 4d34003bc6218bf993a6ebe2a93743733f6a1cf5 at 146085b8dd14e7615c3d11513d5d74e46ef8b8a1;
- scope-reader.patch a389aeecdaad23733a5ddaa9943ddff1d6a85b2b at f42e3324d5f221e9c919449440cc4877e7639d22;
- M04 controller b0c5134c6f6ba021173e894953e874b3056a29ab and memory 74fe8113f3512d58450d3342d33ed8cdaebd8d56 at aa9efd3e03d226e6ff78ee88270ecd0d8b41492b.

Actual reconstruction of combined Core by replacing Store.stop with exact PR106 method -> c6aae2733e9ed87d83a8399b0289ae9362a8f5b2; apply all eight patch hunks with unique exact text matches -> d15f2904097cacf778d1f7acc77739e145cb089e. Exact AST-derived source slices: memory DocumentGrant and path validation a3551fa969eef28187b1aae4788b7a9c30449645; bridge Supervisor.claim_document_scope 94c88452eee98f7b9df4b6f855d718de4d69680a; M04 guarded_document_controller plus guarded_native_document_controller_from_claim d71de74f51fb81e73264436751bac4c02e8d7ec8. Full Core source executed in memory, no full JARVIS package. Real typed DocumentGrant, actual M03 claim method, exact M04 strict adapter and latch. Fixture GitMemory metadata, transport, reader, document_result and registry boundary; no native binder function, no Hermes registry/executor, no gh/network/token.

MacBook-Air.lan CPython 3.13.7 / SQLite 3.50.4 threadsafety 3. Command: python3 -I -S -B -c 'import json,sys; payload=json.load(sys.stdin); exec(compile(payload["runner"],"<pinned-witness>","exec"))' with JSON stdin containing exact witness bytes, its SHA, and the six pinned source texts. Each test allocated a mode-0700 TemporaryDirectory for synthetic fixtures and SQLite DB; no shared state used. PID 11184; 4/4 unittest methods PASS, 0.147s, tool-confirmed exit 0 (0.37s). Terminal capture blob 4a2df5b5adf78c5c41b04b013a56c195e212d2a1 at 77bab4d3cfa9c91d488fac2a9cff58deb0031485, readback text equality verified. Cleanup registered via unittest, no cleanup error reported; no separate post-run directory enumeration.

## Results and challenge

- Worker nominal: different thread, actual readonly SQLite scope poll succeeds through strict M04 adapter; fixture reader called exactly once; one LEASED event and unchanged Store.status; escaped handler refused after context cleanup.
- Mismatched grant project rejected before registry fixture entry; no read and no second claim.
- Busy writer transaction: worker refusal before read. After release raw lease callback returns true; M04 latch remains false and escaped context cannot resume reading. Exactly one reader entry and one claim.
- Committed synthetic project STOP: alpha refused and remains BLOCK with STOP_EFFECT_OUTCOME_UNKNOWN, beta still reads through its independently bound context. Two claims total, no extra alpha reads. No STOP resume or real STOP change.

This is a new cross-component fixture composition, not a rerun of M03 standalone tests. It supports the callback contract only in this exact environment. No claim of native tool dispatch, actual package/cycle callsite, real read, CAS registry, authenticated origin/objective_version, target ARM SQLite mode, effect atomicity or production. The M06 post-claim scope failure finding #7772077530 is separate, not fixed or replayed; M03 retains ownership of existing lease disposition. No native admission, promotion, review approval or release. Historical non-admissible scratch remains NO_REPLAY.

Next consumer: M03/M04/M06 can reuse this witness instead of retesting the same slice; M03 must resolve existing lease disposition after scope factory failure and actual trusted single-claim cycle callsite; then exact admitted native package/runtime composition remains due. Preserve C2 STOP/NON_EXECUTED, T03 NON_EXECUTED, T04 BLOCK_REAL_M04_ADMISSION, N4/N5 BLOCK and T7/T8 PARK. No main/ETAT, candidate source, PR, service, rights, Oracle, Quant, project, credential, cost, activation or real STOP modified.
