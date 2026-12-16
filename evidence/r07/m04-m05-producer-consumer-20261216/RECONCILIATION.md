# R07 — post-publication provenance reconciliation

Date: 2026-12-16

**Verdict:** `PASS_SOURCE_PIN_IDENTITY` / `NO_REBASE_REQUIRED`  
**Scope:** read-only verification only; no test replay.

## Exact artifact identities

The branch's `reproduction-bundle.tar.gz` was read back from its exported publication payload and decoded. Its Git blob is `655c06f6a334b9b3a310d428658a707ae78eff34`, size 17,903 bytes, SHA-256 `151157d0ce6422046805c8f2012188ae761923d280dd7dc702eb0e5814500191`. The local archive used to create the branch has the same Git blob identity.

The archive contains `projection.json`. Its exact identity is:

- Git blob: `129280f50dea478622aa4d48d20126680db85eaa`
- Size: 960 bytes
- SHA-256: `ff2bae91e892486e5370ac20c61494ba3603823fc55ee9b180fea0bdafc53c93`

The projection's `source_blob` field is a different identity: it is the Git blob of the synthetic 80-byte source document read by M04, `14682c1b47258b9bd004297917a6e40ca4c759e3`, with source SHA-256 `1f5ba814476d682503ba225d2ac4754b8f24cb61a72aaac87a4645ba2ae70b79`. The projection JSON's own blob identity is not interchangeable with that source-document blob.

A standalone `projection.json` is added beside the bundle so future consumers can read the exact input directly. `source-pins.json` now records both identities and the bundle identity. `SHA256SUMS` covers the updated evidence files.

## Current-main reconciliation

Current main observed: `ff0c245efc52ba186ef590180c3d8ddd8d38bea1`; current `ETAT.md` blob: `568b31ee2e0a3c9aac78de2378b07b3bd6ddc49d`.

Since the original publication base `145d75fae0bf186dba8513878f3a77cf1e903da2`, main advanced by three commits, each limited to `ETAT.md` (`f3f1c496`, `f0c27834`, `ff0c245e`). The pinned M04 source blobs remain unchanged:

- `jarvis/hermes_document.py`: `e77afaed5b0722eb708af82a577d1851cda19d8b`
- `jarvis/memory.py`: `74fe8113f3512d58450d3342d33ed8cdaebd8d56`
- `jarvis/core.py`: `c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601`

Therefore `NO_REBASE_REQUIRED`. This branch remains evidence-only; no main, ETAT, PR, product source, permission, STOP or service was changed.

## Verification boundary

The archive and projection identities were reconciled without rerunning the Python producer or Node consumer tests. This closes the artifact-identity question for this published bundle; it does not upgrade the scope of the original PASS or prove a real-project/runtime/E2E result.