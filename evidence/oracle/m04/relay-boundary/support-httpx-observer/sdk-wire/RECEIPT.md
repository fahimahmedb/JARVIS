# DEV — exact SDK request assembly and observed body

Independent continuation of #7706682507, no change to the observer or the native owner code. The previous witness took the non-SDK branch of Hermes's bypass; this witness executes its complete real SDK-branch transform on a declared fixture shape, followed by pinned SDK source excerpts.

## Exact inputs and limits

- Hermes commit 750c82d8c6ea29fe0d431cd71d4baef86692eb64, uv.lock blob 274f123cf618acc6ca87aaa55376dfb6f7abda34 pins openai 2.54.0, wheel sha256 89089789197ccdb87f173a03145ed1598d00795220c93e96cf712b1cbf5e5f2b. Local distribution NOT_INSTALLED, pip cache had no wheel. Ordinary download unavailable (tool required prior URL opening; public wheel URL not accessible via web); no wheel obtained, no installation or alternative download attempted.
- OpenAI Python v2.54.0 source read: src/openai/_base_client.py blob 10d7b9f7ca05dbe4a45088524ef15d759321cef7, L512–627 build, L998–1005 send, L2266–2275 merge; L933–955 supplied http_client retained or SDK subclass fallback, L1055–1082 retry/send. src/openai/resources/chat/completions/completions.py f2fda25efbbc039e53076b9b169c52bde54fe20c L1248–1352 create method. src/openai/_utils/_json.py 60584214af7a92e0f32e3fa713c9199f52ad6f72. Hermes agent/sdk_transform_bypass.py complete blob 10788195345500bcf32b3e47a41a3def4119226c.
- Six exact source inputs in source-excerpts.json, blob 9241e4c1809436b50e90c57a6e036e9624d713eb (local=remote). Codepoint FNV/length matched direct remote excerpts before execution, and SHA256 verified in executed test. Initial transcription mismatches in comments/type annotation repaired before execution, not a product RED.
- Existing observer 491a05758ebc4f19562c069e194e8dfe09f4b99d, bridge 2563f8e315e0c0a613b43b8647fee5a74453c88b, native dispatcher excerpt 8ced7ba83a657d057d3f40a364617d0640922d6d and header helper 7bf461aac85dafe9b743c96157568a451cd95cf9 unchanged; reused from previous checked scratch, rehash after test. SDK type marker, typed transform/omit removal, request options, auth/headers/URL, retry loop and response parser are doubles, not an installed SDK. Exact create/build/merge/serialization/send function bodies run with those scoped dependencies, real HTTPX 0.28.1 and MockTransport, no network/host/model. No actual F29 skill, held-out reference, inference or production budget evaluation.

## Executed proof

PID1481 Python3.13.5, 7/7 unittest, 0.012s, exit0. Executed test d63106545fb00288f127b93fb47b7cd53429a306, terminal 646a7d3039d33be9551338dce64cadc2a8b5079a, local/distant equal. Contrast using independently specified fixture schema order: full bypass on/off preserves exact final bytes for plain JSON, no tools, explicit empty tools, and three synthetic F29-shaped system preambles with tools/Unicode/medium. Placeholders actually reach typed-transform double; SDK merge restores payload. Explicit extra_body wins for messages/tools and can alter stream, so original kwargs pin is insufficient. The observer returns effective buffered request and digest, not a profile guard; mismatching frozen expected digest must be rejected by the existing evaluator. Extra query invalidates exact endpoint observation without changing the existing call. Nonfinite before send propagates error, sends zero and detaches; next independent call succeeds. No retry or transport created by observer.

## Consumption

NO_CHANGE_REQUIRED to observer in this finite plain JSON scope. Use the actual serialized body at the native checkout seam already identified in SLOT-RECEIPT; do not hash pre-transform kwargs, infer no tools from placeholders, or derive independent expected pin from capture. The actual SDK typed transform, admission, independent provenance, real client exclusivity, real model, B/E atomic consume and F29 gain remain UNKNOWN/BLOCK as applicable. Existing first_body/skill_preamble only on their declared first-preamble path; no decision to choose that path on behalf of M06. Actual SDK must still be exercised with the pinned installed distribution under an admitted scope. This witness cannot satisfy T03/T04/C2/R4/host or any other admission.

Reproduce from this directory after extracting the six exact inputs into the same scratch:
```sh
python - <<'PY'
import json
from pathlib import Path
for name, content in json.loads(Path("source-excerpts.json").read_text()).items():
    Path(name).write_text(content)
PY
python -B test_sdk_wire_excerpts.py
```
Only an isolated scratch with the parent support files is needed; no actual SDK installation or external call for this test. No main/ETAT, titular branch, merge, activation, new right or added paid dependency.
