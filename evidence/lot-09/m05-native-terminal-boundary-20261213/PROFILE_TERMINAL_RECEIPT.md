# M05 DEV — alternate profile-terminal HTTP route
13 Dec 2026. Main `2ba2f9be47da8c557e71390984d9c3c3ffc5f2ab`, PR27 `8c308fb9a99702019d884c518232641af0e45fe1`, six-patch terminal #21 7679375066 / `9afc94071371b59a5e8cb75f4df635018fe0af09`, M03 R3c DEV #21 7679569017, M06 F24 local #21 7679375433, M04 deadline #21 7679595868 consumed, none replayed.

New discriminating counterexample: at Hermes `750c82d8c6ea29fe0d431cd71d4baef86692eb64`, `hermes_cli/web_routers/profiles.py` blob `4fcbdf4e40a99633927f8a7ad6306f7db41a2ab8` L1110–1130 registers POST profile open-terminal and invokes subprocess on Linux/Win/macOS. `web_server.py` blob `c9207e04e78150090a0724f39a026b362f276a49` L876 mounts this router without surface dependency; none of the six patches changes that mount or profiles.py. `web_server_surface.py` blob `9d16817952d0e4e95a19bdcda94690bb17d2fabe` L80–100 supplies native route_on. This is a separate HTTP path, not the previous WebSocket / host-terminal or actions.py status tests. Authenticated scope still needs effective admission; this test deliberately does not assert an auth bypass or actual shell launch.

Executed locally in fresh Linux Chat container Python3.13.5, FastAPI0.128.2, httpx0.28.1; scratch mktemp mode private, no ARM/Mac/AMD, no listener, no network, no project, no real subprocess. Exact complete endpoint and surface/policy/route_on excerpts transcribed, UTF8 byte length and FNV32 compared with connector, local SHA256 below. Doubles for _profile_errors, _profile_setup_command, _linux_terminal_commands, subprocess.call/Popen, sys.platform and policy table (host_maintenance False on webapp, True on other three, per existing patch). Real FastAPI dependency dispatch and ASGITransport. Intervention only route decorator uses Depends(route_on("host_maintenance")); same native policy gate, no new authority field. Two environments (fixture terminal found/not found) and other surfaces as positive controls. No module-complete import nor rehash of source bytes claimed.

Primary stdout (exit0):
```
PIN endpoint 1435 0xdd7bd3ad c730c528258af0c9794545daaaf918c1ca0fbd7e3089e7352c877dd19c6beef7
PIN gate 778 0xed961d7e 4b79fcdba3437af4a15ffcbe176fd4a8927ccce5111fa7de993d32bd135f2bb2
PRIMARY 403 3.13.5 PROBE_SHA256 7588678bf8581c689c65d022e9b6d152888996284a864915fc1f586a30224207
CASE webapp False True 200 ['setup', 'term', 'probe', 'spawn']
CASE webapp True True 404 []
CASE serve True True 200 ['setup', 'term', 'probe', 'spawn']
CASE gateway True True 200 ['setup', 'term', 'probe', 'spawn']
CASE dashboard True True 200 ['setup', 'term', 'probe', 'spawn']
CASE webapp False False 400 ['setup', 'term', 'probe']
CASE webapp True False 404 []
CASE serve True False 400 ['setup', 'term', 'probe']
CASE gateway True False 400 ['setup', 'term', 'probe']
CASE dashboard True False 400 ['setup', 'term', 'probe']
PASS_SCOPE_PROFILE_TERMINAL_ROUTE_EXCERPT_ASGI_DOUBLES_ONLY=10/10
SCRATCH_CLEANED
```

Candidate only: `profile_terminal_candidate.patch` blob `e3c781ef6278bd76b45db7d508b23ead3c72e7d1` commit `280047d367125893c43f12e75dda855a2429ac4a` read back exact. Both patch contexts compared against full fetched profiles.py at above pin, not git-apply/compile of seventh patch. Six previous patches remain immutable; no promotion. The probe was deleted with scratch, its hash is not a published file. This candidate may be superseded by a stricter shared ingress boundary for consultation; do not infer general read-only safety from one closed route. The same native profiles router also contains profile provisioning and mutable endpoints; GET is not a safety guarantee. Need positive admission and authenticated no-effect full native route/WS integration under actual M03/M04 guards, with M06 terminal consumed for subsequent F24 gateway only. Native Hermes module absent in Chat container (importlib find_spec hermes_cli/gateway/persistence false); integrated runtime not executed. No new iPhone result, open/serve/config, deployment, merge, costs, or change main/ETAT.