# M03 DEV — restore run identity and chronology

Base main: 574b538bab5f6bdb86f7290b31a6a31b22d9223d.
REUSE: M06 comparator correction already in broad PR #20, blob 50af94689f5675b272ec9956b3685afa8dc482a2; test 6f36bd87e54e02aa687d60c33ab3e4b72cb5f704. Main still had comparator 2be496dd413c677ced6d882f6deb60034e359b8e and test 1d453292d29ad20686c5549e90893dccefef1a6c. Narrow PR avoids broad 73-file integration; no merge or promotion.

Native source: Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64, kanban_transfer.py blob cd1dca4c138865ab704b7c9f84437d7267caa6bb. Exact previously extracted native backup/scrub blob bd2556cfa42ddfe6f66011438f5d6a49beb146ed; native three-table DDL c76b9e8ea1918f02019d02e7715610b46fcd7d5f. Other tables/migration and imported event are synthetic adapters, not full native restoration.

Executed RED PID996 (3/15, exit 1), GREEN PID1030 (15/15, exit 0); eight completed-run mutations previously falsely CLEAR; four additional interrupted-run mutations missed as reasons although already BLOCK. Candidate compares historical profile, step_key, max_runtime_seconds, claim_expires, worker_started_at, started_at, ended_at, last_heartbeat_at. Preserves native scrub of interrupted runs; generated end must be integer >= source start and is not authenticated time. Interrupted runs remain BLOCK/reconcile. All cases retain resume_authorized=false. No mutation to source or restored fixture during inspection. No production, host or real-project access.

Regression PID1118: 20/20, exit 0 (18 existing + two new methods, expanded synthetic fixture schema, started_at default 1 fixture only). Pilot PID1166: 3/3 synthetic, clean compare only, interrupted BLOCK and tampered BLOCK. Python 3.13.5, SQLite 3.46.1. Pilot blob f7dd9d3a7bb809332fb41f13d3c6399309862247.

Exact tested/published candidate: 6093d085ddc60f7ed043eb411f95d9dced1f199e; tests f12ca99c4a8d64a1d9842e010dbfc3a7c515cb41. Proof archive blob f11a569160a7e771f9bc925f1d6e95962aa844d2, gzip/base64 JSON mapping filename -> exact text. Unpacked Git blobs:
- test_restore_run_lineage.py 1bbc7a8787667925de228a9b0fcc430af4bcb927
- red.log 84f590ec9682ec999966149a7c22e3d05825554c
- green.log 7a6035ec7a58bef2aaa353a39aea97e5c5c35a61
- regression.log 5bfd87e14bf9bbd2fc6100e528bd4c958525c359
- pilot.log 3f7fed8a8d1c2fc37e22b2542c9af481b55a1e0a

Reproduce in disposable directory only: decode JSON archive via Python gzip.decompress(base64.b64decode(...)), write fixed filenames, fetch exact pinned native excerpt as native_excerpt.py, DDL as native_tables.sql and old/new comparator blobs. Run python -B test_restore_run_lineage.py restore_preflight_original.py 50af94689f5675b272ec9956b3685afa8dc482a2 (expected nonzero), then python -B test_restore_run_lineage.py restore_preflight.py 6093d085ddc60f7ed043eb411f95d9dced1f199e. Run python -B test_restore_preflight.py and python -B pilot_demo.py beside candidate and exact native excerpt. No live restore.

Status: PASS scoped DEV; independent review required. R4 frozen, independent control/read admission not proven. Do not execute real restore or infer authorization from a clear comparison. Next: review narrow PR; after admission use qualified runtime separately. Strategic late-dependency lot independent: c068f767131b71be1b77c83540695bc877d0d24a (not included here).

## Review-driven workflow identity delta — 14 December, current candidate

Independent review #7708595922 on old PR32 HEAD 1b631de7831e81eb177fb91bcf0b288bffadf392: seven run-history cases favorable; two adjacent scope gaps actually reproduced on task workflow_template_id/current_step_key. REPAIR limited to those two fields. Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64, kanban_transfer.py cd1dca4c138865ab704b7c9f84437d7267caa6bb L62–105/139–145/230–284/343–349: backup, scrub, relocation preserve those fields; no remap in this path. kanban_db_connect.py 3da95d714ed5fd1323acb2fb54e711127f7722b5 L894–895/950–976 additive nullable migration only for missing columns; existing values not remapped. kanban_db.py a2d337774b868f194f93f445f844ecc9c4b8d814 L821–826/1918–1922/2113–2125: task fields carried into run step key; dispatcher does not yet consult task template fields for routing (source comment). Comparison is identity preservation only, not template existence or semantic workflow compatibility. Missing columns BLOCK, not invented migration.

Exact prior candidate 6093d085ddc60f7ed043eb411f95d9dced1f199e -> new 02111c4ce0315cb591476a25616014a28ca61bf2 (one TASK_FIELDS line). Existing tests f12ca99c4a8d64a1d9842e010dbfc3a7c515cb41 -> 425ab130e127b4a2bd4d234048da439680fa54b1 (fixture two nullable columns and one six-subcase test). No M02/M06 source changes.

Executed native relocation body exact 2a1d5a84abd6f6e374c80cd858a082a7e2deca9d (upstream L230–284, UTF-8), actual SQLite backup/scrub/relocation, fixture transaction and board attachment-root adapters, same synthetic remaining tables; not full native init/import. One attachment relocated, one dir task triaged, workflow values and NULL preserved. RED PID1888 1/9 exit1; GREEN PID1899 9/9 exit0, no mutations by comparator. Substitution, erasure, invented fields, parked current step, missing column all BLOCK. Regression PID1918 21/21 exit0 (20 previous plus new method); Python3.13.5 SQLite3.46.1. New actual F24 encrypted transfer + unchanged M02 selector PID1975 2/2 exit0: changed template/step now recommend A rather than B, PARK without authorized alternative, B selection actually re-executed after restoration. Five/eight pins locally rehashed in corresponding runs; GPG private agent cleanup 0; scratch empty. No model or real permissions.

New proof archive workflow-proof.json.gz.b64 blob c2782e139a0a98e9693f6ab28d0a704172e44cea, deterministic gzip/base64 JSON mapping filename -> exact text. Unpacked blobs:
- native_relocate_excerpt.py 2a1d5a84abd6f6e374c80cd858a082a7e2deca9d
- test_native_workflow_restore.py 1cca771bf2a914fad4ab0d2a50f55d3fa1e2ce56
- workflow-native.log ba3a2475a3400b69428f3d9018fbad59b76d00b7
- workflow-regression.log bbf43b770f6e160f1b6792f2d494def3b4b31055
- test_workflow_consumption.py 2252af6e56b95ccc0c5b4da260502b7a374ace58
- workflow-consumption.log c97c1a65580dca23d8ae30e620309a661d6908a4
Reproduce in private disposable directory by decoding the archive and collecting exact PINS named in scripts (old PR32 reviewed comparator as restore_preflight_pr32_reviewed.py, new comparator and updated tests, exact existing native excerpt and M02/M06 consumer files); TMPDIR private empty scratch. Run python -B test_native_workflow_restore.py restore_preflight_pr32_reviewed.py 6093d085ddc60f7ed043eb411f95d9dced1f199e (expected exit1) and python -B test_native_workflow_restore.py restore_preflight.py 02111c4ce0315cb591476a25616014a28ca61bf2 (exit0); python -B test_restore_preflight.py and python -B test_workflow_consumption.py. No host or actual restore.

Prior downstream consumption evidence for old exact PR32 candidate: ddd0f9094efddd1769debcd06a49ccfab5942237, 4/4 M06 and 8/8 decision delta; do not sum as same candidate qualification. Current new candidate needs distinct review of minimal delta (old review does not cover new SHA). S02 review #7708641116 favorable separately; no current admitted reader. R4 frozen, no live restore, no promotion, no permission/cost/activation change.
