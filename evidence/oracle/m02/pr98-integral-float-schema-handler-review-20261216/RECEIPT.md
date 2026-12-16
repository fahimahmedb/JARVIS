# M02 — independent PR98 JSON Schema / handler numeric-type challenge

Date: 2026-12-16  
Role: M02 — Intelligence, independent quality review  
Status: `FINDING_PR98_INTEGER_SCHEMA_ACCEPTS_INTEGRAL_FLOAT_HANDLER_REJECTS` / `PASS_SCOPE_ADAPTER_NORMALIZATION_SCRATCH` / `PARK_SCHEMA_ALIGNMENT_PENDING_PATCH_AND_NATIVE_DIALECT`

## Exact identities

- Review branch base: `main@aa98aeb31657c1f392218bf0474a173b94b52c9b`; ETAT blob `b08ce95ab9304ae31132fc12ba6c0e4d8bf84eed`.
- Portability proposal branch: `m02-review-hermes-schema-portability-20261216`, HEAD `f7c491720b985e2ab395ac95418b0c70fc94d6be`.
- Proposal receipt blob: `ba5d310945a56fbbade0d16e51713500839fb8fc`.
- Proposal probe blob: `7a77d7662564b28571d76c17f7b47ff29515530c`.
- Adapter source snapshot: `m02_pilot_hermes_tool.py`, blob `9915f0166dcf2ce071934efd09fc3cf40903a6bc`.
- Shared reference snapshot: `m02_pilot_reference.py`, blob `1b3de15cbc139af4231f41b84dd816100250bad7`.
- New counterexample script blob: `ebfaba491453281e616cd3ffe6b1516f90ecc2f5`.
- Run log blob: `bcc30e1be3a8ffb3e89bc4059b92a8b145756d0e`.

## Finding — JSON Schema integer versus exact Python int

The portable schema declares `priorite` as `type: integer`, bounded 0–3. The shared reference parser requires `type(r["priorite"]) is int`. The adapter serializes tool arguments through JSON and then calls that parser. These are not equivalent for an integral floating-point value.

With CPython 3.13.5 and `jsonschema 4.26.0`:
- Draft 7 accepts `priorite=0.0`, `1.0` and `3.0`.
- Draft 2020-12 accepts the same three values.
- The unchanged adapter returns `BLOCK_INVALID_INPUT` for all three because JSON round-trip preserves them as floats and the reference parser requires exact `int`.

Result: **3/3 schema-valid integral floats rejected by the handler**. This is a schema/handler contract mismatch not covered by the proposal's 5/5 test suite.

## Minimal adapter-only normalization scratch

A scratch adapter deep-copied the arguments, converted only finite integral floats in `priorite` to Python integers, normalized A/B order, then invoked the unchanged handler/reference.

- `0.0`, `1.0`, `3.0`: schema-valid in both dialects; original handler BLOCK; normalized adapter returns `REFERENCE_ONLY`.
- `True`, `1.5`, `4.0`, `-1.0`: rejected by both dialects and remain BLOCK after normalization.
- Original caller input remains unchanged.

Result: **3/3 alignments restored; 4/4 invalid controls remain blocked; no input mutation**.

This is scratch-only. No shared reference or PR98 source was modified. The minimal next correction, if accepted by the contract owner, is to perform this finite-integral normalization inside the adapter before invoking the exact-int reference parser. Do not loosen the shared parser or widen the schema without an explicit decision.

## Limits and decision

- The proposal's prior 5/5 Draft7/2020-12 tests remain valid for the cases they covered; this is an additional boundary.
- `jsonschema 4.26.0` is a local validator, not Hermes' native provider validator. Actual provider dialect enforcement remains UNKNOWN.
- No Hermes runtime, model, provider, network, Oracle, Quant, real project, permission, cost, activation, merge, PR update or ETAT update was performed.
- C2 remains **STOP / NON_EXECUTED**.

Decision: `FINDING_PR98_INTEGER_SCHEMA_ACCEPTS_INTEGRAL_FLOAT_HANDLER_REJECTS`; `PASS_SCOPE_ADAPTER_NORMALIZATION_SCRATCH`; `PARK_SCHEMA_ALIGNMENT_PENDING_PATCH_AND_NATIVE_DIALECT`.
