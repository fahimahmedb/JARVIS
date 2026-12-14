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
