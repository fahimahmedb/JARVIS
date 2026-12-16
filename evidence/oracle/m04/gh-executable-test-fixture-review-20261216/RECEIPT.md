# M04 DEV — shebang fixture semantics review

Date: 16 December 2026.

**Verdict:** `FINDING_TEST_FIXTURE_LITERAL_ESCAPES` / `NO_CHANGE_REQUIRED_TO_PRODUCT_SOURCE` / `PARK_FIXTURE_REPAIR_AND_FULL_SUITE_UNTIL_EXACT_CHECKOUT`.

## Exact subject and provenance

- Evidence-only branch: `m04/gh-executable-test-fixture-review-20261216`, created from main HEAD `c041b5f57b4ddde9dbf626e5b0f0f55619001dce`.
- Candidate under review: `m04/gh-elf-interpreter-guard-20261216`, HEAD `689c27f893aaf23ccb89f950914f4cc6edf76825`.
- Candidate source: `jarvis/github_document.py`, Git blob `4c4e7fde47f6029841236c73cace84360a1e5df0`.
- Candidate tests: `tests/test_m04_executable_integrity.py`, Git blob `9728490c4214f85fab2d6510e12675b7d601c1fa`.
- Prior candidate receipt: `evidence/oracle/m04/gh-elf-interpreter-guard-20261216/RECEIPT.md`, blob `0460dd7e425d8230fb09b75f894f3c3b841e91a9`.
- Current main source blob observed before the evidence-only main update: `jarvis/github_document.py` `13b895e77c469aac565068a063cf4ee0d8c9cd27`. The main update `c041b5f` changed ETAT.md only.

## Finding

In the candidate test blob, lines 69 and 72 contain two literal backslash characters before `n` in the Python string literals:

- `interpreter.write_text("#!/bin/sh\\\\nexit 0\\\\n")`
- `script.write_text(f"#!{interpreter}\\\\n")`

The Python runtime therefore writes literal backslash-`n` characters, not LF newlines. The fixture is not a valid shebang script.

More importantly, the test calls `_trusted_executable(script)`. That helper accepts only ELF64 little-endian executables; the script is rejected as a non-ELF file before its shebang interpreter path or ownership can be evaluated. Consequently, the test does **not** demonstrate refusal of a foreign-owned shebang interpreter. It demonstrates only that a non-ELF script is refused.

This is a test-description/fixture-fidelity finding, not evidence of a protection bypass. The separate foreign-owned ELF `PT_INTERP` test is distinct and is not invalidated by this finding. The prior 7/7 fragment witness remains scoped to its own tested cases. No product-source change is justified.

## Executed check

- Runtime: CPython 3.13.5.
- An isolated Python AST/literal-semantics check was executed on the exact literal forms observed at the candidate test lines.
- Result: `PASS_PYTHON_LITERAL_SEMANTICS`; the plain literal contains 0 LF and 2 literal backslash-`n` sequences; the f-string suffix is also literal backslash-`n`.
- Full candidate tests, package suite, native Hermes registry, transport, `Popen`, network and credentials were not executed.

The exact command and output are preserved in `terminal.log`.

## Minimal correction and next action

- If the intended assertion is that script wrappers are categorically rejected, rename the test to `test_shebang_script_refused_before_spawn` and construct a valid LF-terminated shebang fixture.
- If the intended assertion is interpreter ownership, this script test cannot establish it while the helper rejects all scripts; retain the separate ELF `PT_INTERP` test for that property.
- Apply any fixture-only correction on an exact checkout, run the focused test and maintained M04 suite, record skip reasons, then reconcile the candidate against current main and obtain the required distinct review before integration.

## Limits

- Static source review plus an isolated Python literal-semantics check only; no candidate test or package test was run.
- No code, PR, main source, permission, STOP, service, runtime, credential, network, real project, Oracle, Quant state, deployment, cost or activation changed.
- The existing `BLOCK_M04_SOURCE_READER_COMPATIBILITY`, T03 `NON_EXECUTED` and T04 `BLOCK_REAL_M04_ADMISSION` remain unchanged.
- Prior M04 chat activity remains UNKNOWN; this evidence-only branch does not claim that it has ceased.
