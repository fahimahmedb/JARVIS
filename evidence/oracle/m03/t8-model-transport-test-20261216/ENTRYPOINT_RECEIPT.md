# M03 — T8 subprocess transport entrypoint boundary addendum

## Identity

- Parent T8 transport receipt branch: `m03/t8-model-transport-test-20261216`.
- Candidate PR #99 HEAD remains `a1b8c0c180a0661059223985c967eef91091ef9b`.
- No candidate source, main code, PR, service, permission, quota or STOP changed.

## Exact source pins

- `jarvis/model.py` Git blob `2e63ce8b891702331a06efe917f0c867a26dc73c`.
- `jarvis/model_transport.py` Git blob `5f983cca66650e0220566db8828c92eacc3e0a54`.
- The harness invokes the exact subprocess command used by `LocalBackend.propose`: `[sys.executable, "-S", "-B", "-m", "jarvis.model_transport"]`, with the same bounded environment and scratch working directory.

## Test actually executed

A scratch-only six-case unittest file (Git blob `71f49620ae818788f61c8d4832ba2f05300d18e7`) exercised the subprocess entrypoint:

1. Empty candidate list returns PARK without attempting a model connection.
2. Invalid top-level envelope is refused.
3. An extra config field (including a host override) is refused before transport.
4. Invalid candidate identity is refused before transport.
5. Malformed JSON is refused.
6. Input larger than 65,536 bytes is refused.

Command: `python3 -I -B -S tests/test_transport_entrypoint.py -v`.

Result: **6/6 PASS, 0 failures, 0 errors, 0.494 s, exit 0**, CPython 3.13.5. Full output is in `entrypoint-terminal.log`, SHA-256 `58c6fe2104b831138ef87d45dd2ef945fe859ba1818d873dd20a52402a7b487c`, Git blob `8d078628c0487be84da3c82826a7b8a79141ee93`.

## Bounded conclusion

`PASS_SCOPE_M03_T8_TRANSPORT_ENTRYPOINT_BOUNDARY_6_OF_6` / `PARK_T8_GPTOSS_RUNTIME`.

This adds isolated evidence for the subprocess input boundary only. It does not exercise a real model or any non-empty successful remote request. No GPT-OSS weights/server, Oracle, Quant, host runtime, complete package suite or Supervisor tests were run. `BLOCK_LOCAL_FULL_SUITE` and `BLOCK_RUNTIME_ACCESS` remain unchanged.

The independent T8 request-provenance finding remains FAIL/PARK: the candidate has no trusted caller-supplied request A in the `admit_next`/backend input path. Neither this test nor the prior 12/12 adapter suite supplies that missing provenance. No code change, PR rebase/merge, activation, permission change, STOP change or cost incurred.
