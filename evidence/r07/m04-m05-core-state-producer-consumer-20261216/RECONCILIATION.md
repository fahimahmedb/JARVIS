# R07 — M04 projection → M05 core-state bundle identity reconciliation

Date: 2026-12-16

**Verdict:** `PASS_SOURCE_PIN_IDENTITY` / `NO_REPLAY`.

The initial source-pins copy contained a stale, pre-final reproduction-bundle hash. This was caught before treating the archive as final. To avoid a self-referential hash, `source-pins.json` no longer embeds the archive's own hash; the archive identity is recorded here, outside the archive.

Final `reproduction-bundle.tar.gz`:
- Git blob: `8d282d13aa836ca8ab0e00c2bc02856328d67144`
- Size: `14074` bytes
- SHA-256: `37703f745831a58f3a8f7c8ddfd325a3857a760d22ce369bcf7c015ed08198f7`

The bundle contains the exact M04 projection input (`projection.json`, Git blob `129280f50dea478622aa4d48d20126680db85eaa`, 960 bytes, SHA-256 `ff2bae91e892486e5370ac20c61494ba3603823fc55ee9b180fea0bdafc53c93`) and exact M05 source files:
- core: `3199bb1029367c2a2d446aaf3c827e304f358c06`
- summary: `52728b0d74aa43760636970346a125f04741cfd2`

`SHA256SUMS` covers the files inside the archive except the archive itself and this reconciliation file. The reconciliation file is outside the archive and is verified by its GitHub blob on publication.

No M04 producer or M05 consumer test was replayed. No source, PR, main, ETAT, permission, STOP, service or activation changed.
