# M04 — real candidate M03 lease × candidate document cache (DEV_SYNTHETIC)

Date: 16 December 2026, relay 14:03 CET. PASS_SCOPE_M04_REAL_M03_LEASE_CACHE_POST_READ_REVOCATION_5_OF_5 / NO_CHANGE_REQUIRED_FOR_THIS_DELTA / PARK_NATIVE_AND_SHARED_INTEGRATION.

## Subject and discriminating delta

Main ac0f098d81e931ec647296857dd318aac7a87965, exact M04 subject 6660ed4630c2c41d192d300ce190b7d3904b62b7 (product candidate aa9efd3e03d226e6ff78ee88270ecd0d8b41492b), exact M03 producer candidate 5265c8c3e520ba7b9d5639aeebe05503b97afee4. Reuse earlier M04 actual Store/LeaseScope witness c4028816077d52cb057ee5037b13fe13e1c113e8: 5/5 but reader and transport mocked. Reuse maintained cache/controller tests, including 63 distinct passing methods from predecessor and c7a15b1c19285cbc0277cb1aa70b2e3011537bd7. No replay. This new witness combines real candidate Store, Supervisor, LeaseScope, GitHubDocumentReader with document cache enabled, controller adapter and document_result, using local Git fixture GET and a mocked native binder only. It tests a STOP during a warm cache read, rather than only before read. No new claim architecture, no cycle integration.

Nine full exact blobs materialized from pinned GitHub base64 and verified 9/9 (five pin records reused from previous private scratch): core 8d94f837c7c40f39e9478fda6715012883c5c6fe and supervisor 1abc6f00e0433c47b7ce999c20a2a374989b14cb from M03; controller b0c5134c6f6ba021173e894953e874b3056a29ab, reader 2f217d42895268b0c5db85541fe0c1342349d387, binder/projection c23e7d688a330862a7617a2e52765e6b1a83c19a, memory 74fe8113f3512d58450d3342d33ed8cdaebd8d56, model 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4, __init__ 0b54c7c21bbc4b4e3d0f979a4aa6a9142ce2be51, fixture tests 2ef949d8ada1b226f8c357cbaad5feada4faac18. See pin.log.

## Actual execution

Mac authorized optional resource, separate private scratch, Darwin 21.6.0 x86_64 / CPython 3.13.7. Command env -i PATH=/usr/local/bin:/usr/bin:/bin HOME=<scratch>/home TMPDIR=<scratch>/tmp LANG=C GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0 /usr/local/bin/python3 -I -S -B witness.py. PID 8420 completed, WRAPPER_EXIT=0. Audit hook allowed 28 fixture Git operations and 10 GitMemory read operations limited to private scratch and local verbs, protocol.allow=never and hooks disabled; zero blocked, no gh, socket events or external process. Not a general OS sandbox.

Five markers PASS:
1. Cold PAGE exact bytes and blob, 7 fixture GET.
2. Warm FIND literal late evidence, exactly two HEAD GET, model_coverage EXCERPTS_ONLY.
3. Challenge: after second warm HEAD response is obtained, fixture GET calls Store.stop on the private synthetic SQLite project, deliberately returns that last valid GET result anyway. Controller refuses DOCUMENT_REVOKED, no projection published. 11 cumulative GET.
4. Synthetic RESUME leaves old LeaseScope false and M04 latch closed; next page refused, still 11 GET.
5. One adapter binding, scope mode 0700 then cleaned, escaped reader refused, one synthetic task remains PENDING with generation advanced by 1, Git fixture clean. Script calls claim_document_scope exactly once and never claims again.

These are five witness checkpoints, not five additional maintained unittest methods. No actual M03 production STOP/RESUME, no real credential, no transport/native binder/registry, no model, no network/real project. No actual Supervisor.cycle call or M03 wiring, no authenticated grant origin/objective version or cross-thread safety proven. M04 post-read check is shown for this particular synthetic timing, not atomic revocation with remote effects.

## Primary artifacts

- materialize.py blob 4787fa80b740d0f7f6a37c6579299d7a150bb994, SHA-256 43a9891af05f2daef64d0332835854518a0782bb910dbbcdbbdae67b088bf3ff.
- witness.py blob 52b3870fe9aae8dca55516ff4ac042bb56565640, SHA-256 1916c29baa20d79fa2047207b350eb1636fe49d4e38e80d65706cb15f4a22970.
- pin.log blob 76dc8be33b68ca2b27989d78497a30aad4f42213, SHA-256 52dcc932e0d2718ff3d7053c6ef289db0c1f50c06c728d102107673d2abae20f.
- terminal.log blob f52f688af2d720c7c20812e3db4ebd1a56921011, SHA-256 5644211552b3bc07dca4258ed75f5f0fea5ffd2e8144c2b9813a891db733b3ad.
All four remote blobs and UTF-8 bytes matched the local artifacts.

## Disposition and next action

No product/test source, main/ETAT, candidate branch, PR, rebase/merge, real permissions, STOP, cost, credentials, service, runtime, Oracle/Quant, project or activation changed. Previous chat physical cessation UNKNOWN. Evidence only. GuardTests not replayed: exact text GhReadOnlyGet class identical between historical PR34 1ab8cba7e8a3d305541f5e90230c9931c1dfe13a, main and candidate (6333 characters), fixture GhGetTests class identical historical PR34 vs candidate, test_m04_transport_boundaries.py, core.py and memory.py blobs identical historical PR34 vs candidate; historical #7708824779 already contains guard regression. This is reuse of unchanged scope, not a new transport qualification.

C2 STOP/NON_EXECUTED; T03 NON_EXECUTED; T04 BLOCK_REAL_M04_ADMISSION; N4/N5 BLOCK; BLOCK_M04_SOURCE_READER_COMPATIBILITY and BLOCK_CREDENTIAL_HANDOFF_WITHOUT_DEPENDENCY_CLOSURE preserved. Native registry tests remain explicitly opt-in and not executed; actual M03 cycle/wiring and origin/version remain M03 responsibility. Next material step: independently review these two exact evidence deltas, then reconcile M04 candidate with the actual single-lease M03 cycle once published and run admitted synthetic native/package tests. No promotion.
