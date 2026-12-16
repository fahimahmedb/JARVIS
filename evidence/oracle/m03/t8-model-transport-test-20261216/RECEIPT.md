# M03 — T8 model transport adapter test

## Identity and scope

- Main base observed before this evidence branch: `528c6ca1be91f5f0eca3da1a8bba093647d27aad`.
- Candidate PR #99 HEAD: `a1b8c0c180a0661059223985c967eef91091ef9b`, OPEN/DRAFT, not merged.
- Scratch only. No PR99 source, main source, runtime, service, permission, quota or STOP changed.
- Exact candidate source files used:
  - `jarvis/model.py` blob `2e63ce8b891702331a06efe917f0c867a26dc73c`.
  - `jarvis/model_transport.py` blob `5f983cca66650e0220566db8828c92eacc3e0a54`.
  - `tests/test_model.py` blob `2df872b7ab35d0fa73ab312622e9e7021d9310f2`.
- `jarvis/core.py` was a reduced scratch shim containing only the exact `Refusal` and `validate_escalation` definitions extracted from candidate core blob `287a1b9677028362e1f81f05ed6c474952ae3080`; shim Git blob `8639d09429ce86604978907705f947574a19a9c4`. It is not the complete core module.
- Empty `tests/__init__.py` added to the scratch tree only to make unittest discovery importable.

## Test actually executed

Environment: CPython 3.13.5.

Command:

```sh
python3 -I -B -S -m unittest discover -s tests -t . -v
```

Result: **12 tests, 12 PASS, 0 failures, 0 errors, 1.778 s, exit 0**.

Coverage includes loopback HTTP request contract, GPT-OSS structured SELECT/PARK/ESCALATE mapping, refusal of PARK/out-of-catalog escalation choices, empty-catalog PARK, duplicate JSON keys, extra fields, model identity and finish reason, tool-call refusal, redirect refusal, response-size limit, timeout, invalid configuration and candidate validation.

The first discovery attempt failed because the scratch `tests` directory lacked `__init__.py`; adding that empty scratch-only file corrected test discovery. No candidate source was changed. Full terminal, including the initial harness failure and corrected run, is stored in `terminal.log` (SHA-256 `0076034f0d3c765d97d2a71ccda735b830b8598f391946c2e7b9f57de5dd3e4e`, Git blob `a94a173b806a18974e0278ea8356e5abee95368a`).

## Bounded result

`PASS_SCOPE_M03_T8_MODEL_TRANSPORT_ADAPTER_12_OF_12` / `PARK_T8_GPTOSS_RUNTIME`.

This closes the previously unexecuted isolated model-transport adapter test only. The HTTP server is a synthetic loopback fixture; no GPT-OSS model was loaded or queried. No Oracle, Quant, production host, complete package suite, Supervisor suite, or end-to-end admission/runtime was exercised. `BLOCK_LOCAL_FULL_SUITE` and `BLOCK_RUNTIME_ACCESS` remain unchanged.

The T8 request-provenance finding remains open: the structured test fixture itself supplies `request="A: external deployment"` in the model response. Successful schema mapping does not prove that a trusted caller supplied A or that the event is bound to its source identity. This receipt does not supersede `FAIL_SCOPE_M03_T8_REQUEST_PROVENANCE_BINDING / PARK_T8_ADOPTION`.

No PR rebase, merge, review, code patch, model execution, activation, permission change, STOP change, or cost incurred. Next step remains trusted request-A binding, followed by full package and distinct review when the existing blockers are resolved.
