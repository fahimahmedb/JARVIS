# M04 — GH shebang-interpreter handoff guard

Date: 2026-12-15. Status: DEV_ONLY / isolated PR93 branch / not merged / not admitted.

## Exact subject and pins

- PR: https://github.com/fahimahmedb/JARVIS/pull/93
- Baseline candidate commit: `b87562a1c7fab42be435d81e6351748410c34f21`
- Baseline `jarvis/github_document.py` blob: `120d9aeaaeafde7edbf1b51ee57443c6e557bbbb`
- Baseline `tests/test_m04_executable_integrity.py` blob: `fcb5f06c34f3bf420fffb20f22f1c11e2cbe38e3`
- Corrected source commit: `75032ecd9aa145221de788760b03f1e803dcc832`
- Corrected source blob: `d264b858568b4c0dbaf33493d14448618c43ab6b`
- Corrected test commit: `bf8eb11aea99f9cc945cb4a504568a82e7ef810e`
- Corrected test blob: `7ff2570c07cb5ba64891ffac9360be40d9b47f8d`
- Branch HEAD at receipt creation: `41e538676352085dba293e6279a6751c2360e9be`
- Terminal log blob: `cf67a7babe3d282596645a741e00d8508a9d6f80`

## Finding and RED evidence

The path resolver validated the filesystem path of the executable receiving `GH_TOKEN`, but did not inspect a script's shebang. A trusted root-owned script in a private directory could therefore name a foreign-owned executable interpreter in sticky `/tmp`. The kernel executes that interpreter for the script; `GhReadOnlyGet.__call__` passes the synthetic `GH_TOKEN` to `Popen` unchanged.

The counterexample was reproduced in a local scratch container on Python 3.13.5 / UID 0. The exact candidate helper, constructor and `__call__` fragments were used with minimal `Refusal`, `strict_json` and repository-validation stubs. The foreign interpreter had UID 65534. The transport returned an empty JSON object and the foreign interpreter captured `SYNTHETIC-ONLY-M04-PR93-SHEBANG`. No real credential or network request was used.

The maintained tests previously generated their accepted executable fixtures as Python scripts with a shebang (`make_exe`, baseline test blob lines 29–32); they did not challenge the interpreter path.

## Minimal correction

- `_trusted_executable` now reads the first two bytes of the final checked executable and refuses `#!` scripts before returning a path to the transport.
- The transport's accepted GH executable is therefore required to be a native executable; this avoids passing the token environment to an unvalidated script interpreter.
- Test fixtures now copy a native executable (`/usr/bin/true`, falling back to `sys.executable` only if needed).
- Added `test_foreign_owned_shebang_interpreter_refused_before_spawn`, which uses a foreign-owned shebang interpreter in sticky `/tmp` and asserts refusal before `Popen`.

This intentionally rejects shell/Python wrapper scripts for this credential-bearing GH CLI path. It does not attest the binary's vendor, version, hash, signature, dynamic loader or supply chain.

## Executed verification

Targeted isolated scratch regression: 4/4 PASS on Python 3.13.5 / UID 0:
1. Native executable accepted.
2. Safe symlink to native executable accepted and canonicalized.
3. Foreign-owned shebang interpreter refused before spawn.
4. Existing nested foreign-owned symlink refusal preserved.

The exact output is in `terminal.log`. This is a fragment-level reproduction and targeted regression, not a full repository checkout, not the complete maintained test-file run, and not the full transport regression suite.

## Limits and decision

`PASS_SCOPE_M04_SHEBANG_INTERPRETER_GUARD_FRAGMENT_ONLY` / DEV_ONLY. PR93 remains OPEN/DRAFT and unmerged. Full-checkout execution, complete transport regressions and independent review remain due. The same project principal authored the challenge and correction; this receipt is not an independent review.

No real GH credential, network, GitHub request, project read, model, Hermes runtime, permission change, STOP change, activation or admission. T03 remains NON_EXECUTED; T04 remains BLOCK_REAL_M04_ADMISSION.
