# M05 DEV — align consultation projection bounds with M04 (15 December 2026)

## Decision

'PASS_SCOPE_M05_PROJECTION_LIMITS_DEV_ONLY' / 'NO_PRODUCT_INTEGRATION'.

A bounded correction was made to the isolated M05 consultation candidate. The existing summary parser accepted projection arrays larger than the M04 producer contract. The correction rejects an over-limit projection before summary or raw-detail disclosure. It does not change M04, the reader transport, authentication, runtime, renderer, or product authority.

## Exact source identities

- Base candidate branch: 'dev/m05-native-terminal-boundary-20261213', HEAD 'cd93b92726967176acaf8b21e164db1eb5bcfa2e'.
- Original M05 summary parser: 'm05-consultation-summary.ts', blob '409373b6d4938ac0d14f2ffa12786fe729c10807'.
- Patched candidate parser: blob '6f2a988e5aab8f3195819ace43e84535202971d0'.
- Existing Node summary suite: 'summary.test.mjs', blob 'f501c84d89e9aa65830dae0df94b4e00501a4f80'.
- Exact synthetic M04 fixture reused without modification: 'fixture.json', blob '979100eaf07db4b9183ea510e83e01c0e26cbf1e'.
- New bound tests: 'bounds.test.mjs', blob '8d752d628a3d4a4d46bc3142ea23bca5ab11405d'.
- M04 producer source on current main: 'jarvis/hermes_document.py', blob 'e77afaed5b0722eb708af82a577d1851cda19d8b'.

## Contract evidence and minimal correction

The M04 bridge at the pinned source declares 'find_many' with 'maxItems: 4' and 'uniqueItems: true' (schema lines 335–345). The producer invokes 'document_matches(verified, q, 3)' for each requested literal (lines 79–82), and its tool description states up to three last matching lines per search (lines 335–338).

Before the correction, M05 checked shape, uniqueness, ordering, counts, byte ranges and page indices, but did not enforce either producer bound. A five-query projection and a four-hit search were therefore accepted as 'reported', and 'canDiscloseProjection' allowed raw-detail disclosure.

The only candidate logic change is:
- 'M04_MAX_SEARCHES = 4' and reject 'd.searches.length > 4';
- 'M04_MAX_MATCHES_PER_SEARCH = 3' and reject 'q.matches.length > 3'.

Because 'canDiscloseProjection' calls 'summarizeProjection', the same fail-closed result prevents raw-detail disclosure. No new source of authority or independent gate was added.

## Executed tests

Environment: Node.js 'v22.16.0', local isolated scratch, existing Node built-ins only; no package installation, download, network request, service, or real project access.

RED against the exact original parser blob '409373b6...':
- Command: 'node --experimental-strip-types --test bounds.red.test.mjs'.
- Result: 3 passed / 2 failed, exit 1.
- The only failures were the intended counterexamples: five searches and four matches were accepted instead of rejected.
- Full local stdout SHA-256: '1ece8bafdfb00e19f9e5e0b2a5c8bf2aff7f0f58eddbb8d6b3999663de8fc7f6'; concise durable summary: 'bounds-red-summary.txt'.

GREEN against patched parser blob '6f2a988e...', exact existing suite and exact fixture:
- Command: 'node --experimental-strip-types --test summary.test.mjs bounds.test.mjs'.
- Result: 13/13 passed, exit 0 (8 existing summary tests + 5 new boundary tests).
- Positive controls: three matches and four searches remain accepted.
- Negative controls: five searches and four matches return 'unknown'; raw detail is denied.
- Full local stdout SHA-256: '68dfe2fb3c72e930e43ff6caf808c80cd7f6860753284a6fbb93bc2d4a8784a3'; concise durable summary: 'bounds-green-summary.txt'.

## Limits and status

- This is a DEV candidate correction in an isolated support branch, not a merge or product integration.
- The full React/Vitest/Testing-Library DOM suite remains 'NON_EXECUTED'; no React DOM, browser, Safari, simulator or physical iPhone test was run.
- No HTTP endpoint, auth/session, runtime, renderer, M03 STOP, M04 producer, M06 restore, Oracle, Quant-Trade, permissions, workflow, deployment, or cost was touched.
- 'C01/C10' remain 'PARTIAL'; live mobile environment admission and renderer/fixture handoff remain BLOCK; F21/F22 remain PARK.
- Independent review is required before integration. No self-review or promotion is claimed.

Next useful action: independent review of the two bounds against the current M04 contract, then decide whether to carry this exact candidate into the next admitted native UI integration. Safari qualification remains a separate blocked lot.
