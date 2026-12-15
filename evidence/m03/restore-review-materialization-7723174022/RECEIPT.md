# M03 - evidence-only exact restore candidate sources (claim #7723174022)

Base main `03549909144c30fbf7551e6e5c5078b7496fa24f`. These files are exact previously tested local DEV source objects, reconstructed from the published archives and base blobs. This directory is a review materialization, **not an integration, promotion, admission or repin**. No product file or existing caller has been modified. No source was executed in this materialization lot.

| File | Git blob |
|---|---|
| restore_preflight.py | `9bb575f8fec870d6a37fedc8903fc273e66b54e2` |
| test_restore_preflight.py | `82233c737fa445dc4ceec063296640ad896d870f` |
| pilot_demo.py | `b00de5ad8490626e3d9dfcbada856aa53cb71033` |
| native_excerpt.py | `bd2556cfa42ddfe6f66011438f5d6a49beb146ed` |
| test_m02_m03_pilot.py | `7f8d831cea66508d9e362f68b2fd56a9392b53d1` |
| m02_pilot_hermes_tool.py | `9915f0166dcf2ce071934efd09fc3cf40903a6bc` |
| m02_pilot_reference.py | `1b3de15cbc139af4231f41b84dd816100250bad7` |

Reconstruction provenance: #7720683158 (attachment identity), #7721607177 (metadata and native DDL), #7721751189 (fixture DDL and explicit INSERT), #7721963867 (structural gate), #7722294046 (imported payload and caller), #7722540187 (TEXT guard), #7722658404 (operator CLI), #7722702723 (exact final guard consumers), #7722781502 (distinct limited static pilot review). The candidate and its fixture match the exact final pins before publication; unchanged supporting source objects retain their original pins. Historical tested results are reported by their authors, not replayed here. The guard proposal still requires distinct review before any product promotion. Caller board identity, R4, protected admission, live restore and authority remain unproved. `resume_authorized=false` is part of the DEV comparison contract, not production admission. M06/R07 pins remain unchanged.

Transfer notes: initial archive reader rejected wrapped base64 before decoding the second archive, corrected by stripping whitespace; all six decoded archive CRC32/ISIZE checks then matched. First publication attempt created the source blobs but stopped before tree/commit creation on a non-ASCII receipt hash helper. The receipt is ASCII here. All seven source objects were retrieved directly and rehashed before creating the tree. No duplicate test execution or source modification.
