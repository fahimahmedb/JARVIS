# M02 — addendum: malformed dynamic-schema shapes and built-in exception path

Date: 2026-12-16  
Status: `PASS_SCOPE_M02_HERMES_DYNAMIC_SCHEMA_EXTENDED_FRAGMENT_CHALLENGE` / `FINDING_BUILTIN_DYNAMIC_OVERRIDE_EXCEPTION_FAIL_OPEN` / `FINDING_MALFORMED_DYNAMIC_SCHEMA_ESCAPES_PRE_DISPATCH_GUARD` / `PASS_SCOPE_FAIL_CLOSED_SCRATCH_CANDIDATE` / `PARK_UPSTREAM_PATCH_AND_RUNTIME_QUALIFICATION`

## Relationship to the existing receipt

This is an addendum to the already-existing [RECEIPT.md](RECEIPT.md) and its original [run.log](run.log). Those files were preserved unchanged. The original 4-case MCP-shaped reproducer remains the completed prior lot; this addendum records additional, independently executed source-fragment cases. It does not claim the previous receipt was missing or incomplete.

## Exact source and branch identity

- Hermes: `NousResearch/hermes-agent@750c82d8c6ea29fe0d431cd71d4baef86692eb64`.
- `tools/arg_validation.py`: blob `d1084f91c1c7c5f24e129d0b8a407d164aa27288`.
- `tools/registry.py`: blob `cdb33762d9fdf370ddba65d7f7445e7403ab9d7f`.
- JARVIS base at branch creation: `main@e19111e5f3bd258a8cf0d0000b50e94711a7d01f`.
- Evidence branch: `m02/hermes-dynamic-schema-exception-fragment-repro-20261216`.

## Additional source facts challenged

1. `_served_parameters()` catches callback exceptions and returns `None` (`arg_validation.py:38–51)).
2. For built-in tools, `check_tool_args()` treats that `None` as no refusal and clears the unknown list (`arg_validation.py:117–121)).
3. For closed-schema non-built-in entries, `_closed_schema_refusal()` also treats `None` as no refusal (`arg_validation.py:87–93)).
4. `ToolRegistry.dispatch()` calls `check_tool_args()` before entering its handler `try` block (`registry.py:1023–1036)).
5. A truthy non-mapping `parameters.properties` reaches dictionary unpacking at `arg_validation.py:51`; a non-iterable `parameters.required` reaches iteration at `arg_validation.py:59–60`. Both can raise before the dispatch handler `try`.

## Executed extended cases

The new [probe.py](probe.py) is a source-derived extraction of the relevant predicates and dispatch order with a synthetic `ToolEntry`/registry/handler. It is not a full Hermes checkout or import.

CPython 3.13.5:
- Python `compile()`: PASS.
- `unittest.TextTestRunner`: 14/14 tests, 0 failures, 0 errors.

Original-fragment RED witnesses:
- Built-in closed-schema tool, missing required argument + raising override: handler invoked.
- Built-in closed-schema tool, unknown argument + raising override: handler invoked.
- MCP-shaped closed-schema tool, unknown argument + raising override: handler invoked.
- Malformed dynamic `properties=["token"]`: `TypeError` escapes argument validation.
- Malformed dynamic `required=7`: `TypeError` escapes argument validation.

Controls:
- Static closed schema without override refuses an unknown argument.
- A valid dynamic override is used when the static schema detects a mismatch.
- A statically valid call does not invoke the dynamic override; this is the current lazy behavior, not a candidate regression.

Scratch-only candidate:
- Both exception branches return a structured refusal before handler invocation.
- Malformed `properties` and `required` shapes return a structured refusal.
- Valid dynamic-schema refusal and a valid call are preserved.
- Seven candidate-specific tests passed inside the 14-test suite.

## Findings and limits

- The built-in exception case is an additional reproduction of the existing fail-open finding; it is still a generic argument-validation boundary result, not proof that a particular handler is exploitable.
- The malformed-shape cases prove a synthetic robustness failure in the pinned source-derived fragment. The seven stock callback modules inspected in the preceding static review did not show these malformed return shapes; current stock reachability is not demonstrated.
- No full Hermes package, real registry, plugin, MCP server, model, provider, network endpoint, or runtime was loaded.
- The candidate validates only the specific outer shapes exercised; it is not complete JSON Schema validation and is not an upstream patch.
- No source owner review, distinct human reviewer, or formal approval is claimed.

## Evidence integrity

| Artifact | Git blob | SHA-256 |
|---|---|---|
| `probe.py` | `acedc75af810ff7991e530b36f341c44804a603e` | `958b84c82aa412a842ecc76e1dfec69175188e460056ec2c578e02f5e4fa05f7` |
| `extended-run.log` | `eee5891e913c86a03df28f4b25e04a8a08538def` | `bfe1ae9d035a02a7f9aa9a81c83fcbad6f1dd6416211789e1eb8feb922aa3433` |

## Decision

`PASS_SCOPE_M02_HERMES_DYNAMIC_SCHEMA_EXTENDED_FRAGMENT_CHALLENGE` is limited to these source-derived synthetic cases. Preserve the findings for upstream review, but `PARK_UPSTREAM_PATCH_AND_RUNTIME_QUALIFICATION`. No Hermes source, PR95, PR98, JARVIS product adapter, main branch, ETAT.md, C2, model, runtime, permission, service, Oracle, Quant state, cost, or activation was changed. C2 remains `STOP / NON_EXECUTED`.

The pre-existing `SHA256SUMS` remains unchanged and covers only the original `repro.py` and `run.log`; this addendum records its own extended artifact hashes above.
