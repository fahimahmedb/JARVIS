# R07 — Hermes dispatch / M04 request-boundary composition

**Verdict:** PASS_SCOPE_R07_HERMES_DISPATCH_M04_REQUEST_BOUNDARY_FUNCTION_COMPOSITION
**Finding:** FINDING_HERMES_REGISTRY_NAME_CHECK_M04_HANDLER_GUARD_ENFORCES_REQUEST
**Disposition:** PASS_SCOPE / PARK_FULL_HERMES_IMPORT_AND_CONTROLLER_RUNTIME

## Base and ownership

- Evidence-only support branch created from current main HEAD 1bd73702ba8a622f3626773f309a7bc0490bb520.
- Current ETAT.md blob at that base: b18f737d436a9249d0d9ef293cb5747251a6fde2. No ETAT or product source was changed by this lot.
- R07 remains an assembler only. M02 owns model/provider validation, M04 owns the document binder, M06 owns the verifier. No source owner was displaced.
- Prior R07 receipts reused without replay: issue #21 comments 7755404459 and 7755618198.

## Source finding

- Hermes upstream pin: NousResearch/hermes-agent @ 750c82d8c6ea29fe0d431cd71d4baef86692eb64.
- The pinned ToolRegistry dispatch calls check_tool_args before the handler.
- The pinned registry argument helper does not perform general JSON Schema type, enum, minimum, maximum, minLength, maxLength, array item, or uniqueness validation. For a non-Hermes built-in handler such as jarvis.hermes_document, its closed-schema branch rejects undeclared names when additionalProperties is false; it does not validate the declared values.
- The JARVIS M04 binder handler calls _request(grant, args) before invoking result_reader. _request enforces the exact accepted key sets, allowed path and commit, exact integer type and range for index, valid 1–128 character search strings, and find_many list size 1–4 with unique valid items.
- Therefore the source-derived composition has a local handler-side boundary: registry-level type/range validation is not demonstrated, but malformed values are rejected before the result-reader callback. This is not provider-side schema enforcement.

## Executed witness

- Fresh subprocess, CPython 3.13.5, Linux x86_64, command /opt/pyvenv/bin/python -I -B -S witness.py.
- 26/26 assertions passed: five nominal calls reached the result-reader counter exactly once; 21 invalid calls were refused before any result-reader callback.
- One extra field was refused by the Hermes closed-schema name check before the handler. Twenty malformed/missing/wrong-scope values reached the M04 handler and were refused by _request before the reader callback.
- Counterexample included index=true: Python bool is an int subclass, but the M04 exact type check rejects it.
- Witness source is a bounded transcription of the pinned dispatch/argument-check and M04 handler/request function slices. It is not a full package import or full registry runtime test.

## Limits and safety

- Full Hermes ToolRegistry module and full JARVIS package were not imported.
- The result-reader is a counter double; no GitHub GET, network, credentials, real project, model, Oracle, Quant service, or iPhone route was used.
- No provider-side JSON Schema enforcement, live session-scope lookup, controller construction, or end-to-end user journey is claimed.
- This does not clear M03 trusted-request-origin blockers, M04 source-reader/admission blockers, T03/T04, any STOP, or any production admission.
- No source patch was required for this bounded boundary. No ETAT.md, MANDAT.md, product code, consumer branch, PR, permission, service, or resource was changed.

## Next action

PARK full Hermes package import and actual controller/reader composition until an exact checkout and an authorized DEV environment are available. Reuse this witness; do not replay it. Continue only on a separate R07 composition slice that does not overlap active M02/M04/M05/M06 work.