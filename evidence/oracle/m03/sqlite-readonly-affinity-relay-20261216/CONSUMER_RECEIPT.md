# M03 producer contract — synthetic consumer RED/GREEN

Decision: PASS_SYNTHETIC_PRODUCER_CONTRACT, no promotion. M03 owner scope only; M04/M06/R07 consumer runtime remains independent.

Exact inputs:
- bridge 5265c8c3e520ba7b9d5639aeebe05503b97afee4
- prior combined Core c6aae2733e9ed87d83a8399b0289ae9362a8f5b2; corrected Core d15f2904097cacf778d1f7acc77739e145cb089e
- composed Supervisor 463a3c73d102f26c35d958deac1e64f4b396d72e
- consumer source ref 04d7a8be4997b21ea7089a701b9daa876bc66405: m04_controller.py 066ddd668232ce908fad63fd4a716c544bed9034, hermes_document.py c23e7d688a330862a7617a2e52765e6b1a83c19a, github_document.py 13b895e77c469aac565068a063cf4ee0d8c9cd27
- four patch blobs and all source blobs rehashed in terminal; reconstruction checked against Core and Supervisor candidate SHA.
- witness ddbf40d93cfe56c9cc89a59a81b10682e4604e7c, SHA256 66ac984c8e4bf4c034894d4191fe792068391aec2587acea65173df09b72c52d
- terminal 96c639f5c4bf62afe8681ab133f1d054a6b09860, byte-identical readback at 4bc8f6e6852f93a5e159b4daa17ae8ec6d67e3d2

Executed on admitted Mac scratch: Python 3.13.7, SQLite 3.50.4 threadsafety 3. PID 10959 completed exit 0, 6.65s. RED on previous composed Core: nominal cross-thread consumer returns DOCUMENT_READ_REFUSED instead of expected exact JSON page (1 test failure, exit 1, 0.974s). GREEN on corrected Core: 4/4, exit 0, 4.421s; temp remainders empty, scratch removed.

Verified:
1. Copied worker context produces exact verified Git page as JSON; absent scope refused without read; same lease object, no additional events during document retrieval; escaped handler refused after scope exit; one final receipt from separate local task observation.
2. Committed fixture STOP before retrieval and subsequent fixture resume do not reauthorize old callback; no read, BLOCK and zero receipts.
3. STOP committed after actual local Git read but before projection: no JSON document returned, zero receipts.
4. Contention returns refusal and M04 latch stays revoked after Core callback recovers; no read.

Actual code: strict M04 adapter, binder and projection, M03 Store/Supervisor/LeaseScope, local GitMemory.read_document on newly generated synthetic repository. Registry and transport are test doubles; copied ContextVar is explicit, not actual Hermes scheduling. No native registry, remote GET, credentials, actual project, Oracle, model, protected effects or operating-system STOP verified. Test 3 is not atomicity proof for arbitrary effect timing. Test 1 receipt verifies only existing local task result, not a document operation receipt. No new authority, runtime activation, installed software, production changes, or STOP lift. No change to other owners' source. No claim of independent reviewer approval.

Total new GREEN executions in this relay: 12 + 32 + 24 + 4 = 72 tests across scoped suites; not a native qualification count. C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; T7/T8 adoption PARK unchanged. Actual prior thread cessation UNKNOWN.

Next: M04/M06/R07 consume this producer contract at these exact pins; require independent reviewer and an explicitly admitted native runner with original scheduling and deadlines before integration or promotion. Do not duplicate RED/GREEN on identical inputs absent material change.
