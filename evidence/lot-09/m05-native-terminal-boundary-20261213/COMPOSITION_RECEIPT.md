# M05 — exact-pin patch text composition receipt (DEV only)
Parent 82decef2ce8f28c844127a158b9ff650b9f97ea8. Hermes pin 750c82d8c6ea29fe0d431cd71d4baef86692eb64. Actual JS execution using GitHub reads, in-memory only, 4 existing patch blobs in order:
1. candidate.patch 8ba7ae45006ec02bac296cd0317a5b6c0e82d394
2. admin_router.patch 9284c4f66528c8b9ba4f32fa56566f1c3b9013b5
3. ws_scope.patch 486d117e84c6312ca688003df1a43cb95c04ee21
4. legacy_sidecar.patch 277b001fca421b16011acec8e7c958d8ea5e4144

Algorithm: parse each unified hunk, assert declared old/new line counts, find exactly one full old context in current complete source, replace with new context. Record actual line. Reverse all substitutions in reverse order, require exact original text for all five files. Executed successfully 12/12 hunks; no source mutation on GitHub/upstream or actual host, no git apply, no syntax/build/import/runtime proof. FNV64 over UTF-8 of returned source text and candidate text, not Git blob SHA of candidate; source Git blob identity returned by pinned connector.

| Upstream path | exact source blob | before FNV64 | after FNV64 | chars before/after |
|---|---|---|---|---|
| hermes_cli/web_server_surface.py | 9d16817952d0e4e95a19bdcda94690bb17d2fabe | 13d20c528b6b243e | 36493b006ab48840 | 5427/5577 |
| hermes_cli/web_server.py | c9207e04e78150090a0724f39a026b362f276a49 | b473b41efdbe8bb8 | 6c3f3561267cf468 | 76979/77165 |
| hermes_cli/web_routers/chat_ws.py | 015d2d6816bd8b6c641e1add7d1075f6371f0702 | 595a5a956e34e21c | 29f75f5c9ba4ba9a | 35554/36446 |
| hermes_cli/web_routers/webapp.py | 6b48560c931271f14262d4fd0a8f18f053952634 | f6fd69f7e2d96fd3 | 3cf8a4b5bffdcf60 | 28115/28157 |
| hermes_cli/web_server_chat.py | 692afdbdc1231afc9fd6806f3ed30da836c85b90 | cdba0ce244640dfd | c79e375c05a8ae2c | 32852/33137 |

Actual hunk lines in order: candidate 70; admin 55,77,862,870; ws_scope 671,694,721,751,302; legacy 457,766. Last chat hunk offset +15 relative to its isolated patch header; full context unique. Reverse exact=true. PASS_SCOPE_M05_FOUR_PATCHES_TEXT_COMPOSITION_ONLY.

Next gate: independently reviewed combined delta, then actual isolated pin application/compile and negative route/RPC tests with admitted existing M03 guard/M04 controller, M06 restoration receipt, no external test before those conditions and fresh claim coordination. Explicitly ensure all alternative routes are denied or admitted and read paths cannot mutate/launch before gate; session:read alone insufficient. Real renderer/iPhone STOP receipts, identity/revocation/restart, unchanged Quant and zero additional cost remain unproven in this lot. Latest M03 R2b terminal RED 7678432097, R2c RUNNING 7678488529, no concurrent claim M05. BLOCK_M05_MOBILE_COMMAND_SURFACE. No owner recipe, Tailscale, service, rights, activation or change to PR27/main/ETAT.
