# R09 — complete local advisory composition with scratch loss reduction
**PASS_SCOPE_R09_S10_LOSS_REDUCTION_COMPOSITION_LOCAL_ONLY / ASTRA_REVIEW_REQUIRED.** Separate from frozen-state study and SQL candidate: keep the original graph projector in both arms. Same pinned S10 exact solver and handoff from prior receipts; scratch-only diff substitutes final two marginal cost dictionaries, nothing else. No source change in Astra or JARVIS product; archive only.
PID1457 exit0, Python 3.13.5 / SQLite 3.46.1: 14 complete composition cases (8 nominal +6 refusal/STOP), 128 additional direct constraint comparisons including required/infeasible, completed, unavailable, benefits, exclusions, signed rewards, deadlines, dependencies. 80 alternating AB/BA timing pairs over 8 profiles; every output matches exact reference including JSON order, identity, plan, cost, claims/reconcile and authority=false. STOP/unknown running before SQL, RO synthetic SQLite DB bytes unchanged, no sidecars. 8 original pins rehashed before/after. No independent proof of optimality, no native or model qualification.
| Profile | States | Original ms | Scratch keys ms | Gain % |
|---|---:|---:|---:|---:|
|small|8|0.214695|0.1980555|7.750|
|medium|64|1.6556825|1.6374605|1.101|
|dense|16384|53.308399|28.922549|45.745|
|history-dense|16384|55.800788|31.078986|44.304|
|history-two-claims|4096|16.7850795|10.8672155|35.257|
|history-seven-claims|128|3.595923|3.562389|0.933|
|all-claimed|1|2.9710665|2.867089|3.500|
|chain|24|1.52404|1.5292925|-0.345|
Medians per arm, not paired deltas. One separate tracemalloc invocation per arm on two profiles (not timed): history-dense original 4626184 B -> 4727808 B (+101624 B, +2.20%); all-claimed 21624 B both. Not RSS, single-sample full-chain peaks diagnostic only. Tiny negative chain profile kept. No composition with SQL change or joint seam, no additive gain assumption, no mission-level gain.
Archive full-study.gz.b64 blob ac23f4bfbeff8db210c1cb73038b4386c39c1a43, gzip SHA256 e531946299cabafe49e852230e4522e5b098cf647bb8f0ae68abb0d7b9c16d0d. Contains exact full_loss_compose.py, scratch diff, log, raw results. Reproduce in same residual/ staging as prior COMPOSITION.md (744b946ddd612de8d8acc1266775755700e0d21e), unpack two previous study archives and this one; cd residual; python -B full_loss_compose.py. No deployment, no budget spend, no additional dependencies. Independent Astra review and M03 choice of relevance; do not merge or alter solver on R09 authority. Park extra variants absent a material decision. Actual Oracle end-to-end mission gain UNKNOWN.
