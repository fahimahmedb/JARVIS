# M05 DEV — maintenance status router correction
Main 2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab, AGENTS aea43a87b1bea4824327f5b6037697f4e41adb59. Parent five-patch receipt f8ce7aa309a131eb761dd7605eb1cd52487916f0; patch commit 268cccd307c26cd8a3eecc070b8f095258617522. PR27 remains 8c308fb9a99702019d884c518232641af0e45fe1. OWNER 7679168340 allows isolated DEV, not shared effects. M03 wire RED 7679214409, M04 fixture composition 7679207559 not admission.

## Provenance correction and observed terminal
The earlier PR27 7679203176 / #21 7679205959 claims PID434 and complete-function execution lack a primary tool trace available in this context; do not use them as execution evidence. Reproduced the narrower discriminating effect with actual container execution below. This is not a full native handler run.
Hermes 750c82d8c6ea29fe0d431cd71d4baef86692eb64, actions.py ff5a55c70fad803e47201619668aec658c04d08b. Exact blocks L757–774 (756 UTF8 bytes, FNV32 7620d572, SHA256 0fa4c72b7ee0325a4a313ddf40776763d8079eebee3601d91f2990e93e75ed6b) and L82–87 (337 bytes, FNV32 ddf29ee8, SHA256 f3b602a088d77b4a729708b85019ce2e710931cc6fe89834596c96e97c863288) transcribed from connector and rechecked locally. Adapter supplies tail read double and two receipt variables None; exact block and _finish_action compiled and executed. FastAPI actual router dependency with native route_on text, policy fixture (host_maintenance false on webapp, true elsewhere), httpx ASGITransport, no listener, no authentication, no real processes or logs. For each of exit None/0 and five surface/gate pairs assert HTTP code, log double count, poll/wait calls, all three registry memberships and _ACTION_RESULTS exact. Scratch probe hash 781aee9664b176ebdd9f50ca61cae40ee0a2fc7104b3f17d53af9160d9e9045b / git blob 054d5cd4f8058a25968e53fee800d30d3c33e052 (not uploaded). Actual terminal:
```
PID 488 PYTHON 3.13.5
CASE webapp False None 200 ['poll'] 1 True
CASE webapp True None 404 [] 0 True
CASE serve True None 200 ['poll'] 1 True
CASE gateway True None 200 ['poll'] 1 True
CASE dashboard True None 200 ['poll'] 1 True
CASE webapp False 0 200 ['poll', ('wait', 1)] 1 False
CASE webapp True 0 404 [] 0 True
CASE serve True 0 200 ['poll', ('wait', 1)] 1 False
CASE gateway True 0 200 ['poll', ('wait', 1)] 1 False
CASE dashboard True 0 200 ['poll', ('wait', 1)] 1 False
PASS_CASES 10 NATIVE_EXTRACT_ADAPTER_ASGI_ONLY
SCRATCH_CLEANED
```
Exit 0. No assertion about real GET leakage or auth. The update branch and other status handlers remain unexecuted.

## Corrected candidate
Connector-side JavaScript actually executed SHA1 with abc test vector, full web_server.py rehash c9207e04e78150090a0724f39a026b362f276a49, exact unique-context application of 3 server hunks from admin_router and host_maintenance patches, recovered historical composed server blob 7811457b616aa3ac0ba7e76b4bfddd2c3c52b123. Applied unique one-line status_router delta, result 77355 UTF8 bytes, Git blob 679796e40bb657b2d4ada153561c656af390f572. Reverse substitution restores exact prior blob. This was full-source text composition and rehash, not git apply or Python compile of the full corrected server. status_router.patch f01484c3f3e8bd04e6b969765f563a4efbbf261b pushed and read back. Other four composed output pins unchanged. REPAIR candidate, no active integration or promotion. Historical five-patch proof preserved. The new sixth patch must be applied after the original five in actual scratch and validated on the native router; renderer compatibility, no-autostart/STOP, scope and effective authorization remain required. Do not replay old five-patch-only test. F24 gateway after M06 proof and quiescence. No ARM/Mac/AMD, no Tailscale, no permissions, no activation, no project access, no cost. No ETAT or main change.