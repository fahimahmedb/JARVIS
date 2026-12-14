# M03 DEV — preserve task history across native relocation

Base main 57ce607b7d945dd13282e8048ce04f82a6b47f41. Prior integrated PR32 (02111c4ce0315cb591476a25616014a28ca61bf2) remains exact base; S02 unchanged. Prior receipt #7710302243 is independent and not replayed for the RED baseline. Concurrent M03 deadline lot #7710299408 is distinct.

## Material defect and repair

Native task DDL c76b9e8ea1918f02019d02e7715610b46fcd7d5f (Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64), exact backup/scrub bd2556cfa42ddfe6f66011438f5d6a49beb146ed and exact relocation body 2a1d5a84abd6f6e374c80cd858a082a7e2deca9d (fetched by GitHub blob and rehashed) preserve five fields on the task row: created_by, created_at, started_at, completed_at, worker_started_at. The current comparator misses them, so historical creator/chronology substitutions and fabricated completion for a parked card can pass comparison. This is preservation only, not validation of authentic creator, causal history, or time.

REPAIR exactly one TASK_FIELDS addition; no other product logic changed. Comparator 02111c4ce0315cb591476a25616014a28ca61bf2 -> 0a60be1d44227b277716d1893cfb49438334e09c. Existing test fixture schema only extended by five fields (created_at DEFAULT 1 for synthetic insert compatibility, not product migration), 425ab130e127b4a2bd4d234048da439680fa54b1 -> 8ba44fe3d635e696dc8ade02211d21fc8c7164ce. Both local/distant blobs verified identical. No new threshold, dispatcher, API, authority or scheduler. Native DDL + explicit completion_contract fixture column covers 40 fields (29 preserved comparison, four claim fields, seven scrub/workspace), no claim about unknown schema variants.

## Executed evidence

- RED PID571 Python3.13.5 SQLite3.46.1 exit1, 3/15 passes; 11 false CLEAR (five mutations, four erasures, invented completion on triaged card, missing column), one interrupted task already BLOCK without changed-history diagnosis. 
- GREEN PID610 exit0 15/15, same assertions and exact actual SQLite backup, scrub and relocation bodies; synthetic transaction, attachment root, status/placeholder adapters and ancillary tables/additive completion_contract. Nominal/undo and interrupted reconciliation remain; every report resume_authorized=false, no mutation by comparator.
- Regression 21/21 exit0 (same existing assertions, fixture schema only extended).
- S02 composition regression PID708 6/6 exit0, candidate pin only changed in exact first-lot script (no new six distinct tests counted). No live reader or real project binding.
- Existing CLI pilot exact f7dd9d3a7bb809332fb41f13d3c6399309862247, 3/3 exit0 (clean 0, interrupted 2, tampered 2); all resume_authorized=false.
- Schema accounting check: 40/40 native+fixture fields categorized, disjoint sets; no authenticity or full import proof.

Archive task-history-proof.json.gz.b64 6314b43c572a27d8986e696f0916e2ee20dcdb93 exact after upload. JSON mapping filename -> exact text (base64, gzip). Test 13021838bd6b25cdeb9e0056451c7ac9b1e4caed; RED 92e7d1c5f0f1b7f0c7201850db9aad9d82dcab59; GREEN 22a4d3d1e7030cd832b047239f002a66ce505c66; regression 99d607da97ae4aca5f62346e34d93d10b2315065; handoff regression 6bded6fd61007d0c37258d77649d03464c151cc4; pilot 4b60ef6d597490b83aa64960c4ac7b4a2fb98159; schema log dd5a9787d29dfb7234e64a96380720fc830cc9fd. Local fixture directories removed by context managers.

Reproduce in private disposable directory: fetch exact old/new comparators as restore_preflight_original.py / restore_preflight.py, new test_restore_preflight.py, native_excerpt.py, native_tables.sql and pilot_demo.py at pins above. Decode archive into same scratch. Run python -B test_task_history.py restore_preflight_original.py 02111c4ce0315cb591476a25616014a28ca61bf2 (expected exit1) and python -B test_task_history.py restore_preflight.py 0a60be1d44227b277716d1893cfb49438334e09c (exit0); python -B test_restore_preflight.py; python -B pilot_demo.py. For S02 regression, decode #7710302243 archive (54d195b196f8d0c4723a1d5ce38b73b6ba30560d), replace only old comparator SHA by new in test_restore_projection_handoff.py, expected script 178e0bb2b17d6d59973c868041dda2b79990eedf; use other four pins unchanged. 
Schema accounting: PRAGMA table_info(tasks) from pinned native_tables.sql + ALTER TABLE tasks ADD COLUMN completion_contract TEXT; compare set of fields with TASK_FIELDS union CLAIMS minus id union {session_id,project_id,last_heartbeat_at,consecutive_failures,last_failure_error,workspace_path,branch_name}; check disjoint and counts.

PASS_SCOPE_M03_TASK_HISTORY_PRESERVATION_DEV_ONLY. Candidate requires distinct review prior to integration, no promotion or activation. R4 frozen, reader/controller admission still absent. No host, real project, data, secret, permissions, cost or ETAT mutation. No inference of authenticity, real restoration, or authorization. M02/M06 consumers must pin current candidate only when separately admitted; prior results remain tied to prior exact candidate.
