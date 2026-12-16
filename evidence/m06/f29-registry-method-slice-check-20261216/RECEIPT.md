# M06 — F29 pinned registry method-slice check

Date: 2026-12-16

**Disposition:** `PASS_SCOPE_SOURCE_EXTRACTED_REGISTRY_METHOD_SLICE` / `FINDING_PRE_FIRST_SNAPSHOT_REPLACEMENT_REQUIRES_EXCLUSIVE_SCOPE` / `PARK_NATIVE_IMPORT_AND_SCOPE_EXCLUSIVITY` / `NO_PROMOTION`.

## Canonical identities

- JARVIS main at evidence-branch creation: `2f38bd8fae5df72f72762cd2aba13ad2afb2514e`.
- Candidate branch: `m06/f29-owned-entry-cas-fix-20261216`.
- Candidate `jarvis/hermes_document.py` blob: `c23e7d688a330862a7617a2e52765e6b1a83c19a`.
- Exact candidate `bind_document_tool` AST source-fragment SHA-256: `e7426c5d3c97bda5af41eeae7e74866390971ad46831926fb89896d5dcea8f80` (matched before execution).
- Candidate receipt blob: `e83c00bf331d6d45978d60a8155d7594b480f09a`.
- Hermes upstream commit: `750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- Hermes `tools/registry.py` blob: `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.
- Hermes `hermes_constants.py` blob: `6440f9a8d3b7b474a4adb17c48a1272b184ee1ac`.

## Test actually executed

- Command: `/opt/pyvenv/bin/python -I -B -S m06_f29_registry_method_slice_verified.py`.
- Environment: CPython 3.13.5, Linux.
- Executed local script SHA-256: `3397df448358479e1cae0575a2292c14757e882b8c89ed570dad11ecd5754641`.
- Run log SHA-256: `bf1f42e354281bd54eade1c533ab3b28635ae9bccfcbd21df54a2c566e2cb645`.
- Result: exit 0; 6 tests; 0 failures; 0 errors.

The exact local execution script is delivered with the ChatGPT handoff as `m06_f29_registry_method_slice_verified.py`; it is not stored in this branch. A separate attempted GitHub copy was removed because it was not byte-identical to the executed script. The run log and source pins are committed here.

The harness exercises the exact pinned candidate binder function after its SHA check, against a source-extracted slice of the pinned Hermes registry API: `ToolEntry`, session `ContextVar`, slot/lookup/snapshot, `register`, and identity-CAS `restore_registration`. The synthetic profile/scope helpers and unrelated plugin-policy paths are stubbed or narrowed to the non-plugin path.

### Observed cases

1. Normal context exit removes the owned entry; the escaped handler fails closed.
2. Exceptional exit removes the owned entry.
3. Replacement after the binder's initial ownership snapshot is preserved and reported.
4. Replacement between cleanup snapshot and CAS is preserved and reported.
5. Replacement after CAS is preserved and cleanup reports failure.
6. **Residual reproduced:** a same-handler/same-toolset/same-schema re-registration before the first ownership snapshot is indistinguishable from the binder's own registration. The candidate then treats the replacement as owned and removes it.

The sixth case is an expected counterexample, not a successful safety property. All six test assertions pass because the harness asserts the observed residual explicitly.

## Challenge and limits

This is **not** a full Hermes native-module import or native runtime test. It does not exercise the complete `tools.registry` module, plugin policy, real concurrent threads, native alias/session-overlay integration, full JARVIS package, M03 supervisor, M04 controller, real project, network, credentials, Oracle or Quant.

The residual is conditional on another actor being able to reuse the same session scope during the register→first-snapshot window. A trusted controller must guarantee exclusive ownership of that scope for the entire context lifetime, or the upstream registry must expose an atomic register-if-absent ownership receipt. Neither guarantee is established by this test.

## Decision

- Keep `PARK_NATIVE_BRIDGE_EXECUTION`.
- Keep `UNKNOWN_NATIVE_REGISTRY_SCOPE_EXCLUSIVITY`.
- M03 remains the owner of trusted scope generation/exclusivity; M06 does not claim that guarantee.
- No product source, active skill, main, `ETAT.md`, PR, permission, STOP/C2, cost, service, runtime, activation, Oracle, Quant or real project was changed.
- C2 remains `STOP/NON_EXECUTED`; N4/N5 remain `BLOCK`.
- Prior M06 chat activity remains `UNKNOWN`; this evidence branch makes no global-quiescence claim.

**Next admissible step:** only after an admitted synthetic DEV environment and trusted scope-exclusivity proof exist, test the candidate through the complete pinned Hermes registry. Do not merge or activate it before that evidence and a distinct review.
