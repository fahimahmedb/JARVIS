# M06 — native find pagination identity (DEV only), 2026-12-14

PASS_SCOPE_M06_NATIVE_FIND_CANONICAL_PAGE_PROJECTION_DEV. Source main 56d606d43499183b251c5bf94bc0cd2ab14ac115; relevant five source blobs and AGENTS rechecked unchanged at main 57ce607b7d945dd13282e8048ce04f82a6b47f41. Original PR28 head e137ea743a769abaefa7f785c179adf85f128505. No overlap with reserved T03 oracle or M04 reader changes.

## Counterexample and minimal repair

M04 verify_document_pages verifies complete ordered bytes, source size, hashes and Git blob but does not require the transported page boundaries to equal the canonical UTF-8 segmentation used by pinned_document_from_bytes. Both layouts can legitimately cover the exact same bytes. M06 verify_find_receipt 903c058d9e318985a559b3bbb3883a0b9fae7250 incorrectly used the transported layout to recompute the native search projection. Synthetic counterexamples: same page count yet native excerpt points to page [0] and alternate layout to [1]; shorter source native count 1 versus alternate count 2. Original rejects correct canonical result and accepts alternate coordinates matched to alternate transport pages. This is projection identity drift, not a bypass of byte integrity, a permission gain, or observed live corruption.

REPAIR candidate 43539df98694422ba3a5495123ca91d144716f20: after verified coverage, join verified bytes and reuse pinned_document_from_bytes to regenerate canonical pagination, then compare the same canonical JSON. Preserve transported pages for existing contextual receipt guard. Do not prohibit a valid alternate transport segmentation. No change to memory.py, native tool, skill, grant, authority, thresholds, or active code. Candidate is evidence only; separate review and admissible integration required.

## Executed

Python 3.13.5 Linux isolated local scratch, -I -B. Original PID545 RED exit1: 5/9 passed, two false refusals (tests 02/04) and two missing refusals (03/05). Candidate PID555 GREEN exit0: 9/9, including native layout, alternate layouts with same and different counts, UTF-8 boundary, tampered bytes, last guard revocation and empty source. Native projection synthesized using exact document_matches, not actual Hermes dispatch. Three complete M06 files rehashed, two core/memory extracts checked by length/FNV before execution; GitMemory type and citation leaf are explicit doubles, real M06 receipt and transfer bodies executed. No model, native registry, real project, transport, permission or production claims. Output claim UNKNOWN and authority_granted=false on accepted synthetic cases.

- candidate.py: blob 43539df98694422ba3a5495123ca91d144716f20, SHA256 c7e5a8455b83a5023e238eebc2d9d53d61f040bc305cb0ec2a2b0f3c045f4a97.
- probe.py: blob bbbdc7baa49e59a7c6f0385a5746c20c287fdac2, SHA256 73a9bd0328aca0db48a1475e1064b15e4261014800855c77e447d9740ea0f4d8.
- logs.json.gz.b64: blob 0724f3227d93b4fb68dd0f4e3b551abb3fa3a169; deterministic gzip/base64 JSON, keys red.log (blob bec28f1ebb5849c62fa29b1c004c763d30d0b5b1, SHA256 9fad6e7d2efc7d36b2f8b3810b67e177174efdfa63f9aa1aa52ba62dcc06314d) and green.log (blob 96bdb6b1caa15fe440adefb444750d885a20745b, SHA256 1b2657b8712c2a40cb1b246a401a1042f3798b6baf686397675980ede129ff41). Remote candidate/probe/log blobs match local exact hashes.

## Reproduction in a disposable local scratch

From the exact source main above copy tools/m06_l10_native_find_dev.py to original.py (903c058d9e318985a559b3bbb3883a0b9fae7250), tools/m06_l10_receipt_dev.py to receipt.py (457b1c8c70240cc6608a1c1221e63dd31f8b8165), tools/m06_l10_transferred_receipt_dev.py to transfer.py (e494599e204e6dbd5f1a30ae8210a467f2412a6a). Extract raw UTF-8 source substrings:
- jarvis/core.py c5c97ad8b188e0f4f1a0fd88078d7aa537e2d601, from literal "OPS =" inclusive to "def read_fixture" exclusive, core_excerpt.py 419 bytes/FNV32 b4a88d7c, Git blob 4aa437b78c0e96714e17b1f65ae4fcfcf0298a39, SHA256 95255e13ec00deed2fd05eebb5c55427bb614a8d65a17f8916f96c2faab7528b.
- jarvis/memory.py 74fe8113f3512d58450d3342d33ed8cdaebd8d56, from "HEX40=" inclusive to "@dataclass(frozen=True)\nclass SourceTask" exclusive, memory_excerpt.py 8679 bytes/FNV32 4f411e7c, Git blob b2f8ac4f2da7d297b07aebc174ffc0316bc27292, SHA256 1a778b12318a4ef6715b08dbf8ae7929590fb779cc257042a46e763528f2d714.
Copy exact candidate and probe beside them. Run python -I -B probe.py original.py (expected exit1) and python -I -B probe.py candidate.py (expected exit0). The existing historical native test 7/7 is not recounted or rerun here. Do not use any held-out oracle. Inspect logs by gzip.decompress(base64.b64decode(...)), JSON decode; do not execute archive content.

Next: distinct DEV review of this narrow projection fix (and full native regression in admitted local fixture if needed), then select evaluator only on actual admissible F29 path. No new gate to beta. R8/real learning gain, T03/T04, C2/R4 and real restoration remain unqualified. Existing F16/F24/skill-render proofs retained. No cost, permissions or host/active state mutation.
