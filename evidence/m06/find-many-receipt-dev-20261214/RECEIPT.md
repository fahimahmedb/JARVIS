# M06 — ordered find_many receipt DEV (2026-12-14)

Decision: CONNECT the existing M04 ordered batch producer to M06 receipt verification; no new native tool or authority. The old single-result API does not accept a batch. Preserve its signature/output; verify the entire batch against reconstructed authenticated bytes, bind the quotation to the controller-selected query, refuse revocation. This is DEV, not an admission or proof of model attention.

- Original main observed 5ce9ef1b84fc98c15bbd3f807246178f12c63fed. Branch base 8450cfbca995dc4a82e7405efdba697bb9476f6d; producer changed only outside the exact executed 3151-byte excerpt (length/FNV c81b6dc1 rechecked at base).
- Original consumer 43539df98694422ba3a5495123ca91d144716f20; tested candidate 52d2332263ca4b0aac3a0cb09a127d54f164f6f2; code commit ed6a0bcaf057ba9141af289fbae866000405e965.
- RED exit 1: one old compatibility method passes; 4 failures and 4 errors caused by absent batch API/fallback to single. These are not eight security defects. GREEN exit 0: Python 3.13.5 PID 635, 9 methods / 0.019 s; 147 ordered/selected cases within one method, 11 whole-batch tamper cases refused, 10 revocation boundaries refused. Includes noncanonical transfer cuts, full context, cross-query quotation refusal, exact old output, malformed batch, duplicate/ambiguous quote, wrong pages. Claim remains UNKNOWN; authority false.
- Exact probe and RED/GREEN logs: evidence.json.gz.b64 blob e4338ba590cb6453d5b6a5fb35affe97d5cfa93f, decoded gzip SHA256 5e747724cff74e1fa1282493581f361992b6f03db3c5d75f2c33b7743531328a. JSON mapping filename to UTF-8 content. Probe blob 3903293a3df84e0e2299210400e4ca9dc4495e06; RED 77669900149bbff7a045d4068a8ab732c76b2728; GREEN 43a862219e12889c0bc4786c1d408fbd2618d2df.

## Reproduction
In an isolated scratch: decode archive (base64, gzip, JSON) into probe.py, red.log and green.log. Stage original.py from original consumer blob, candidate.py from tested candidate blob. Stage full tools/m06_l10_transferred_receipt_dev.py (e494599e204e6dbd5f1a30ae8210a467f2412a6a) and tools/m06_l10_receipt_dev.py (c6dad37397d7aa2853b3b05822baff6bb5d619f8). For the five excerpts below use exact UTF-8 slices from the pinned blobs, keeping trailing newlines; byte lengths and resulting Git blob SHA identify the exact slices.
- core_excerpt.py: jarvis/core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601, starts OPS =, 419 bytes, 4aa437b78c0e96714e17b1f65ae4fcfcf0298a39.
- memory_excerpt.py: jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56, starts at byte zero, 9007 bytes, 9ab100019d32f19aef97d78bdc0605429102614b.
- producer_excerpt.py: jarvis/hermes_document.py acda064b6605b041d9e4a1fa725f0f9749a147d6 (same excerpt at branch base a5dd34b7de4a97eb8915ce704fa5c48c66a226af), starts def _request(, 3151 bytes, 166bf18b454663a6e9220102af964be295808e52.
- guard_excerpt.py: guard blob 33bf7ffaeac5e7147f5584022d64919c3bed4c21, starts @dataclass(frozen=True) immediately before class SourceEvidence, 1376 bytes, 1a5e41917a6a503ed4fc959f29d2e36ef6af327a.
- citations_excerpt.py: leaf blob e824ef56bb7b4092e82c80af9cac0c957abd2caf, starts def _normalize_ws(, 1532 bytes, f0c52f6ea01d8d765b775b6c26e8122333139d2a.

Run python -I -B probe.py STAGED_DIR original.py (expected RED) then python -I -B probe.py STAGED_DIR candidate.py (expected GREEN). Excerpts were checked against remote length/FNV before execution; full consumer blobs SHA1 checked. Adapters only for imports, unused GitMemory/strict_json and citation loader/manifest. Real byte/hash reconstruction and transferred receipt code; not full M04 shape validator, native registry, M03 grant acquisition, runtime model visibility, or real project. No host access, deployment or cost.

Next: distinct reviewer checks exact candidate and evidence, then authorized integration if accepted. Native end-to-end remains gated on M02/M03/M04. No new F29 gain, R8 qualification or real F24 restoration claim.
